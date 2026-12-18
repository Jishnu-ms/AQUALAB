from fastapi import APIRouter, HTTPException, UploadFile, File

from uuid import uuid4
from fastapi import Form, Response
from pydantic import BaseModel
from app.services.vision import predict, Mode, Provider
from app.services.previews import remember, lookup
from app.services import photos
from app.services.state import invalidate, writing_sample
from .telemetry import recent
from app.core.firebase import db, decode, encode

router = APIRouter(prefix="/api/detections", tags=["YOLO11 Detection"])

readings = db.collection("readings")


async def read_frame(image):
    allowed_types = [
        "image/jpeg",
        "image/png",
        "image/webp",
    ]

    if image.content_type not in allowed_types:
        raise HTTPException(
            status_code=400,
            detail="Only JPEG, PNG and WEBP images are supported",
        )

    image_data = await image.read(8388609)
    if len(image_data) > 8388608:
        raise HTTPException(413, "Maximum image size is 8 MiB")

    if not image_data:
        raise HTTPException(
            status_code=400,
            detail="Uploaded image is empty",
        )

    return image_data


def update_result(ref, sid, result, changes=None):
    fields = {"detection_results": result, **(changes or {})}
    ref.update(encode(fields))
    for item in recent.copy():
        if item.get("sample_id") == ref.id:
            item.update(fields)
    invalidate(sid)


@router.get("/preview/{survey_id}/{sample_id}/{revision}")
async def preview(
    survey_id: str, sample_id: str, revision: str, original: bool = False
):
    headers = {
        "Cache-Control": "private, no-store, max-age=0",
        "X-Content-Type-Options": "nosniff",
    }
    path = photos.resolve(survey_id, sample_id, revision, original)
    if not path:
        return Response(status_code=204, headers=headers)
    frame = None if original else lookup(survey_id, sample_id, revision)
    data, mime = frame[:2] if frame else await photos.load(survey_id, sample_id, path)
    return Response(data, media_type=mime, headers=headers)


class Decision(BaseModel):
    provider: Provider
    analysis_id: str


@router.post("/{sample_id}/selection")
async def choose(sample_id: str, choice: Decision):
    ref = readings.document(sample_id)
    record = decode(ref.get().to_dict() or {})
    d = record.get("detection_results") or {}
    if d.get("analysis_id") != choice.analysis_id or not d.get("alternate"):
        raise HTTPException(409, "Comparison changed. Refresh history.")
    if d["provider"] != choice.provider:
        other = d.pop("alternate")
        if other.get("provider") != choice.provider:
            raise HTTPException(409, "Requested result is unavailable.")
        props = {
            k: d.pop(k) for k in ("analysis_id", "manual_reanalysis", "mode") if k in d
        }
        d = {**other, **props, "alternate": d}
        update_result(ref, record["survey_id"], d)
    return {"sample_id": sample_id, "detection_results": d}


@router.post("/analyze/{sample_id}")
async def analyze_sample(
    sample_id: str,
    image: UploadFile = File(...),
    mode: Mode | None = Form(None),
):
    sample_ref = readings.document(sample_id)
    sample_doc = sample_ref.get()

    if not sample_doc.exists:
        raise HTTPException(
            status_code=404,
            detail="Sampling record not found",
        )

    sample = decode(sample_doc.to_dict())
    sid = sample["survey_id"]
    survey = db.collection("surveys").document(sid).get().to_dict()
    if not survey or survey.get("trash_id"):
        raise HTTPException(409, "Restore the survey before uploading.")
    with writing_sample(sid):
        return await replace_photo(
            sample_ref, sample, image, mode or survey.get("detection_mode", "local")
        )


async def replace_photo(sample_ref, sample, image, mode):
    sid, sample_id = sample["survey_id"], sample_ref.id
    raw = await read_frame(image)
    if not photos.settings.DEMO:
        await photos.check_bucket()
    detection_data = await predict(raw, image.content_type, mode)
    path = await photos.store(sid, sample_id, raw, image.content_type)
    return finish(
        sample_ref, sample, detection_data, path, raw, image.content_type, True
    )


def finish(ref, sample, result, path, raw, mime, manual):
    sid = sample["survey_id"]
    result.update(manual_reanalysis=manual, analysis_id=uuid4().hex)
    changes = dict(
        image_path=path,
        image_uploaded=True,
        image_url=None,
        original_image_path=sample.get("original_image_path")
        or sample.get("image_path")
        or path,
    )
    versions = sample.get("photo_versions", [])
    changes["photo_versions"] = list(
        dict.fromkeys([*versions, changes["original_image_path"], path])
    )
    update_result(ref, sid, result, changes)
    flags = photos.index(
        dict(sample, **changes, sample_id=ref.id, detection_results=result)
    )
    remember(sid, ref.id, result["analysis_id"], raw, mime)
    return {
        "message": "Image analyzed successfully",
        "sample_id": ref.id,
        "location": {"latitude": sample["latitude"], "longitude": sample["longitude"]},
        "detection_results": result,
        **flags,
    }


class Rerun(BaseModel):
    analysis_id: str
    mode: Mode
    original: bool = False


@router.post("/reanalyze/{sample_id}")
async def reanalyze(sample_id: str, request: Rerun):
    ref = readings.document(sample_id)
    rec = decode(ref.get().to_dict() or {})
    d = rec.get("detection_results") or {}
    if d.get("analysis_id") != request.analysis_id:
        raise HTTPException(409, "Image changed. Refresh history first.")
    path = rec.get("original_image_path" if request.original else "image_path")
    if not path:
        raise HTTPException(404, "No saved photograph for this sample.")
    sid = rec["survey_id"]
    survey = db.collection("surveys").document(sid).get().to_dict() or {}
    if not survey or survey.get("trash_id"):
        raise HTTPException(409, "Restore the survey before reanalysis.")
    with writing_sample(sid):
        return await rerun_photo(ref, rec, sample_id, path, request)


async def rerun_photo(ref, rec, sample_id, path, request):
    raw, mime = await photos.load(rec["survey_id"], sample_id, path)
    result = await predict(raw, mime, request.mode)
    if ((ref.get().to_dict() or {}).get("detection_results") or {}).get(
        "analysis_id"
    ) != request.analysis_id:
        raise HTTPException(409, "Another analysis finished. Refresh history.")
    manual = not rec.get("capture_verified") or path != rec.get("original_image_path")
    return finish(ref, rec, result, path, raw, mime, manual)


@router.get("/{sample_id}")
async def get_detections(sample_id: str):
    doc = readings.document(sample_id).get()

    if not doc.exists:
        raise HTTPException(
            status_code=404,
            detail="Sampling record not found",
        )

    sample = decode(doc.to_dict())

    return {
        "sample_id": sample_id,
        "location": {
            "latitude": sample["latitude"],
            "longitude": sample["longitude"],
        },
        "detection_results": sample.get("detection_results"),
    }
