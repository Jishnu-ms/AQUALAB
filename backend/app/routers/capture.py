from fastapi import HTTPException, Form, UploadFile, APIRouter
from pydantic import ValidationError, Field
from typing import Literal
from datetime import datetime, timezone
from uuid import uuid5, uuid4, NAMESPACE_URL
from app.services.previews import remember
from app.services import photos
from hashlib import sha256
from google.api_core.exceptions import AlreadyExists
import asyncio, json
from app.schemas.telemetry import TelemetryCreate
from app.core.firebase import db, encode, decode
from app.services.state import invalidate, routes, writing_sample
from .telemetry import readings_collection, recent
from .detections import predict, read_frame

router = APIRouter(prefix="/api/telemetry", tags=["Paired captures"])
slots = asyncio.Semaphore(2)


class Capture(TelemetryCreate):
    run_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    survey_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,128}$")
    planned_sample_point_id: str = Field(min_length=1, max_length=80)
    device_id: str = Field(min_length=1, max_length=80)
    source: Literal["hardware", "simulator"]
    frame_source: Literal["camera", "fixture", "synthetic"]


def verify_run(p, device_id, hosted=False):
    current = (
        db.collection("survey_execution").document(p.survey_id).get().to_dict() or {}
    )
    allowed = ("running", "paused") if hosted else ("running",)
    if bool(current.get("hosted")) != hosted:
        raise HTTPException(409, "This run uses a different controller")
    if current.get("run_id") != p.run_id or current.get("status") not in allowed:
        raise HTTPException(409, "This run is not active")
    if current.get("device_id") != device_id:
        raise HTTPException(409, "Use the assigned device for this mission")
    return current.get("detection_mode", "local")


def replay(doc, digest):
    r = decode(doc.to_dict())
    if r.get("packet_digest") != digest:
        raise HTTPException(409, "Point already recorded with a different packet")
    return {
        "sample_id": doc.id,
        "replayed": True,
        "image_uploaded": bool(r.get("image_path")),
        "detection_results": r["detection_results"],
    }


@router.post("/capture")
async def capture(reading: str = Form(...), image: UploadFile = ...):
    return await submit(reading, image)


async def submit(reading, image, assignment=None, *, hosted=False):
    try:
        p = Capture.model_validate_json(reading)
    except ValidationError as e:
        raise HTTPException(422, e.errors(include_input=False, include_context=False))
    if p.timestamp.tzinfo is None or (
        p.source == "hardware" and p.frame_source != "camera"
    ):
        raise HTTPException(
            422, "Use timezone-aware timestamps and camera frames for hardware"
        )
    device_id = None
    if assignment:
        device_id = assignment["device_id"]
        source = "hardware" if device_id == "boat-01" else "simulator"
        if (p.survey_id, p.run_id, p.device_id, p.source) != (
            assignment["survey_id"],
            assignment["run_id"],
            device_id,
            source,
        ):
            raise HTTPException(
                409, "Packet does not match the assigned device and run"
            )
    sid = p.survey_id
    sample_id = str(
        uuid5(
            NAMESPACE_URL,
            "capture/" + sid + "/" + p.run_id + "/" + p.planned_sample_point_id,
        )
    )
    ref = readings_collection.document(sample_id)
    with writing_sample(sid):
        return await persist(p, image, device_id, hosted, sid, sample_id, ref)


async def persist(p, image, device_id, hosted, sid, sample_id, ref):
    async with slots:
        raw = await read_frame(image)
        digest = sha256(p.model_dump_json().encode() + raw).hexdigest()
        previous = ref.get()
        if previous.exists:
            return replay(previous, digest)
        mode = verify_run(p, device_id, hosted)
        if sid not in routes:
            routes[sid] = decode(
                (db.collection("surveys").document(sid).get().to_dict() or {}).get(
                    "route", {}
                )
            )
        if not any(
            pt["sample_point_id"] == p.planned_sample_point_id
            for pt in routes[sid].get("sampling_points", [])
        ):
            raise HTTPException(422, "Unknown sampling point")
        if not photos.settings.DEMO:
            await photos.check_bucket()
        result = await predict(raw, image.content_type, mode)
        result["analysis_id"] = uuid4().hex
        if hosted:
            verify_run(p, device_id, hosted)
        path = await photos.store(sid, sample_id, raw, image.content_type)
        # A hosted upload that began before Stop finishes saving its matching record.
        # New runs and trash are blocked until this task finishes.
        if not hosted:
            verify_run(p, device_id, hosted)
        record = dict(
            p.model_dump(),
            packet_digest=digest,
            sample_id=sample_id,
            received_at=datetime.now(timezone.utc),
            capture_verified=True,
            image_uploaded=True,
            image_path=path,
            original_image_path=path,
            photo_versions=[path],
            image_url=None,
            detection_results=result,
        )
        try:
            if hasattr(ref, "create"):
                ref.create(encode(record))
            elif ref.get().exists:
                return replay(ref.get(), digest)
            else:
                ref.set(encode(record))
        except AlreadyExists:
            return replay(ref.get(), digest)
        remember(sid, sample_id, result["analysis_id"], raw, image.content_type)
        photos.index(record)
        recent.append(record)
        invalidate(sid)
        return dict(
            sample_id=sample_id,
            image_uploaded=True,
            replayed=False,
            detection_results=result,
        )
