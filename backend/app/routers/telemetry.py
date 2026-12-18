from datetime import datetime, timezone
from uuid import uuid4, uuid5, NAMESPACE_URL
from google.api_core.exceptions import AlreadyExists
from collections import deque
from time import monotonic
from app.services.state import known_surveys, last_status, last_write, locks

recent = deque(maxlen=300)

from fastapi import APIRouter, HTTPException

from app.core.firebase import db, decode, encode
from app.schemas.telemetry import TelemetryCreate, BoatStatus

router = APIRouter(prefix="/api", tags=["Boat Telemetry"])

readings_collection = db.collection("readings")
status_collection = db.collection("boat_status")


@router.post("/telemetry/readings")
async def create_reading(reading: TelemetryCreate):
    survey_ref = db.collection("surveys").document(reading.survey_id)

    snap = survey_ref.get()
    if not snap.exists or snap.to_dict().get("trash_id"):
        raise HTTPException(status_code=404, detail="Survey not found")

    sample_id = str(
        uuid5(
            NAMESPACE_URL,
            repr((reading.survey_id, reading.device_id, reading.event_id)),
        )
        if reading.event_id
        else uuid4()
    )
    data = reading.model_dump()
    data["received_at"] = datetime.now(timezone.utc)
    data["sample_id"] = sample_id
    data["image_url"] = None
    data["image_uploaded"] = False

    ref = readings_collection.document(sample_id)
    try:
        if hasattr(ref, "create"):
            ref.create(data)
        elif ref.get().exists:
            raise AlreadyExists("duplicate")
        else:
            ref.set(data)
        recent.append(data)
        from app.services.state import invalidate

        invalidate(reading.survey_id)
    except AlreadyExists:
        old = decode(ref.get().to_dict())
        if any(old.get(k) != v for k, v in reading.model_dump().items()):
            raise HTTPException(409, "Event ID already used with different data")

    return {
        "message": "Reading received successfully",
        "sample_id": sample_id,
        "image_uploaded": False,
    }


@router.post("/telemetry/status")
async def post_status(status: BoatStatus):
    return update_boat_status(status)


def update_boat_status(status: BoatStatus):
    sid = status.survey_id
    with locks:
        known = sid in known_surveys
    if not known:
        snap = db.collection("surveys").document(sid).get()
        if not snap.exists or snap.to_dict().get("trash_id"):
            raise HTTPException(404, "Survey not found")
        with locks:
            known_surveys[sid] = True
    data = status.model_dump()
    data["received_at"] = datetime.now(timezone.utc)
    now = monotonic()
    with locks:
        previous = last_status.get(sid, {})
        changed = any(
            previous.get(k) != v for k, v in data.items() if k.endswith("_status")
        )
        persist = changed or now - last_write.get(sid, -100) >= 8
        last_status[sid] = data
        if persist:
            last_write[sid] = now
    if persist:
        try:
            status_collection.document(sid).set(data)
        except Exception:
            with locks:
                last_write.pop(sid, None)
            raise

    return {
        "message": "Boat status updated successfully",
        "survey_id": status.survey_id,
    }


@router.get("/telemetry/status/{survey_id}")
def get_boat_status(survey_id: str):
    with locks:
        if survey_id in last_status:
            return last_status[survey_id]
    doc = status_collection.document(survey_id).get()

    if not doc.exists:
        raise HTTPException(status_code=404, detail="Boat status not found")

    return decode(doc.to_dict())


@router.get("/telemetry/readings/{survey_id}")
def get_survey_readings(survey_id: str):
    survey_ref = db.collection("surveys").document(survey_id)

    snap = survey_ref.get()
    if not snap.exists or snap.to_dict().get("trash_id"):
        raise HTTPException(status_code=404, detail="Survey not found")

    docs = readings_collection.where("survey_id", "==", survey_id).stream()

    readings = []

    for doc in docs:
        readings.append(decode(doc.to_dict()))

    return {"survey_id": survey_id, "readings": readings}


@router.get("/telemetry/recent/{survey_id}")
def recent_samples(survey_id: str):
    return {"readings": [r for r in recent.copy() if r["survey_id"] == survey_id]}
