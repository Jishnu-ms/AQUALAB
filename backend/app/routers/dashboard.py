from app.services import photos
from fastapi import APIRouter, HTTPException

from app.core.firebase import db, decode, encode

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/{survey_id}")
def get_dashboard(survey_id: str):
    survey_doc = db.collection("surveys").document(survey_id).get()

    if not survey_doc.exists or survey_doc.to_dict().get("trash_id"):
        raise HTTPException(status_code=404, detail="Survey not found")

    survey = decode(survey_doc.to_dict())

    # Latest boat status
    status_doc = db.collection("boat_status").document(survey_id).get()
    boat_status = decode(status_doc.to_dict()) if status_doc.exists else None

    # Survey execution progress
    execution_doc = db.collection("survey_execution").document(survey_id).get()
    execution = decode(execution_doc.to_dict()) if execution_doc.exists else None

    # Sensor readings and detection results
    readings = []

    for doc in db.collection("readings").where("survey_id", "==", survey_id).stream():
        reading = decode(doc.to_dict())
        reading["sample_id"] = doc.id
        readings.append(reading)

    readings.sort(
        key=lambda item: item.get("received_at"),
        reverse=True,
    )

    # Map markers and sensor history
    map_samples = [
        {
            "sample_id": item["sample_id"],
            **photos.index(item),
            "planned_sample_point_id": item.get("planned_sample_point_id"),
            "run_id": item.get("run_id"),
            "frame_source": item.get("frame_source", "unknown"),
            "capture_verified": item.get("capture_verified", False),
            "source": item.get("source", "unspecified"),
            "latitude": item["latitude"],
            "longitude": item["longitude"],
            "ph": item["ph"],
            "tds": item["tds"],
            "turbidity": item["turbidity"],
            "temperature": item["temperature"],
            "detection_results": item.get("detection_results"),
            "timestamp": item.get("timestamp"),
        }
        for item in readings
    ]

    detection_count = sum(
        (item.get("detection_results") or {}).get("detection_count", 0)
        for item in readings
    )

    return {
        "survey": {
            "survey_id": survey_id,
            **survey,
        },
        "boat_status": boat_status,
        "execution": execution,
        "summary": {
            "total_samples": len(readings),
            "total_detections": detection_count,
            "survey_status": survey.get("status"),
        },
        "latest_readings": readings[:20],
        "map_samples": map_samples,
        "route": survey.get("route"),
    }
