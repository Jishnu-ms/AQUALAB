from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException

from app.core.firebase import db, decode, encode
from app.services.vision import Mode, check_mode
from pydantic import BaseModel
from app.schemas.surveys import SurveyCreate, SurveyStatusUpdate

router = APIRouter(prefix="/api/surveys", tags=["Surveys"])

collection = db.collection("surveys")


@router.post("/")
def create_survey(survey: SurveyCreate):
    now = datetime.now(timezone.utc)

    data = survey.model_dump()
    data["detection_mode"] = check_mode(data.get("detection_mode", "local"))
    data["boundary"] = [point.model_dump() for point in survey.boundary]
    data["status"] = "planned"
    data["created_at"] = now
    data["updated_at"] = now

    doc_ref = collection.document()
    doc_ref.set(data)

    return {
        "message": "Survey created successfully",
        "survey_id": doc_ref.id,
        "survey": data,
    }


@router.get("/")
def get_surveys():
    surveys, trash = [], []

    for doc in collection.stream():
        survey = decode(doc.to_dict())
        survey["survey_id"] = doc.id
        if survey.get("trash_id"):
            trash.append(
                {
                    k: survey.get(k)
                    for k in ("name", "survey_id", "trash_id", "trashed_at", "deleting")
                }
            )
        else:
            surveys.append(survey)

    return {"surveys": surveys, "trash": trash}


@router.get("/{survey_id}")
def get_survey(survey_id: str):
    doc = collection.document(survey_id).get()

    if not doc.exists or doc.to_dict().get("trash_id"):
        raise HTTPException(status_code=404, detail="Survey not found")

    return {
        "survey_id": doc.id,
        **decode(doc.to_dict()),
    }


@router.patch("/{survey_id}/status")
def update_survey_status(
    survey_id: str,
    update: SurveyStatusUpdate,
):
    doc_ref = collection.document(survey_id)

    snap = doc_ref.get()
    if not snap.exists or snap.to_dict().get("trash_id"):
        raise HTTPException(status_code=404, detail="Survey not found")
    if snap.to_dict().get("status") in ("running", "paused"):
        raise HTTPException(409, "Use mission commands for an active survey")
    from app.services.assignments import commit

    commit(
        [
            (
                doc_ref,
                snap,
                {"status": update.status, "updated_at": datetime.now(timezone.utc)},
            )
        ]
    )

    return {
        "message": "Survey status updated",
        "survey_id": survey_id,
        "status": update.status,
    }


class DetectorSetting(BaseModel):
    mode: Mode


@router.post("/{survey_id}/detector")
def set_detector(survey_id: str, request: DetectorSetting):
    ref = collection.document(survey_id)
    snap = ref.get()
    if not snap.exists or snap.to_dict().get("trash_id"):
        raise HTTPException(404, "Survey not found")
    if snap.to_dict().get("status") in ("running", "paused"):
        raise HTTPException(409, "Stop or finish this run to change its detector.")
    ref.update(
        {
            "detection_mode": check_mode(request.mode),
            "updated_at": datetime.now(timezone.utc),
        }
    )
    return {"detection_mode": request.mode}
