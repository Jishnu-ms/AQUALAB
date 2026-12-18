from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services import assignments
from app.services.state import routes, empty_commands, invalidate
from app.core.firebase import db, decode, encode

router = APIRouter(prefix="/api/boat", tags=["Boat Communication"])


class ProgressUpdate(BaseModel):
    current_segment: int = Field(ge=0)
    current_waypoint: int = Field(ge=0)


class CommandAcknowledgement(BaseModel):
    status: str


@router.get("/{survey_id}/commands/pending")
async def get_pending_commands(survey_id: str):
    if survey_id in empty_commands:
        return {"commands": []}
    survey = db.collection("surveys").document(survey_id).get()

    if not survey.exists or survey.to_dict().get("trash_id"):
        raise HTTPException(status_code=404, detail="Survey not found")

    docs = (
        db.collection("boat_commands")
        .where("survey_id", "==", survey_id)
        .where("status", "==", "pending")
        .stream()
    )

    pending = []

    for doc in docs:
        data = decode(doc.to_dict())

        if data.get("status") == "pending" and not data.get("device_id"):
            pending.append(
                {
                    "command_id": doc.id,
                    **data,
                }
            )

    if not pending:
        empty_commands[survey_id] = True
    return {"commands": sorted(pending, key=lambda c: c["created_at"])}


@router.patch("/commands/{command_id}/ack")
async def acknowledge_command(
    command_id: str,
    request: CommandAcknowledgement,
):
    if request.status not in ["received", "completed", "failed"]:
        raise HTTPException(status_code=400, detail="Invalid acknowledgement status")

    ref = db.collection("boat_commands").document(command_id)

    if not ref.get().exists:
        raise HTTPException(status_code=404, detail="Command not found")

    ref.update(
        {
            "status": request.status,
            "acknowledged_at": datetime.now(timezone.utc),
        }
    )

    return {
        "message": "Command acknowledgement updated",
        "command_id": command_id,
        "status": request.status,
    }


@router.post("/{survey_id}/progress")
async def update_progress(survey_id: str, request: ProgressUpdate):
    return await progress_run(survey_id, request, None)


async def progress_run(survey_id, request, run_id):
    survey_ref = db.collection("surveys").document(survey_id)

    survey_snapshot = survey_ref.get()
    if not survey_snapshot.exists:
        raise HTTPException(status_code=404, detail="Survey not found")

    execution_ref = db.collection("survey_execution").document(survey_id)
    execution_doc = execution_ref.get()

    if not execution_doc.exists:
        raise HTTPException(status_code=404, detail="Survey execution not found")

    execution = decode(execution_doc.to_dict())

    check_run(execution, run_id)

    route = decode(survey_snapshot.to_dict()).get("route", {})
    segments = route.get("segments", [])

    if request.current_segment >= len(segments):
        raise HTTPException(status_code=400, detail="Invalid segment index")

    if request.current_waypoint >= len(segments[request.current_segment]):
        raise HTTPException(status_code=400, detail="Invalid waypoint index")

    assignments.commit(
        [
            (
                execution_ref,
                execution_doc,
                {
                    "current_segment": request.current_segment,
                    "current_waypoint": request.current_waypoint,
                    "updated_at": datetime.now(timezone.utc),
                },
            )
        ]
    )

    return {
        "message": "Survey progress updated",
        "current_segment": request.current_segment,
        "current_waypoint": request.current_waypoint,
    }


def check_run(execution, run_id):
    if execution.get("status") != "running":
        raise HTTPException(409, "Survey is not running")
    if (execution.get("device_id") or execution.get("hosted")) and execution.get(
        "run_id"
    ) != run_id:
        raise HTTPException(409, "Use the assigned device for this mission")
    if run_id and execution.get("run_id") != run_id:
        raise HTTPException(409, "Run changed")


@router.post("/{survey_id}/complete")
async def complete_survey(survey_id: str):
    return await complete_run(survey_id, None)


async def complete_run(survey_id, run_id):
    survey_ref = db.collection("surveys").document(survey_id)
    survey_doc = survey_ref.get()

    if not survey_doc.exists:
        raise HTTPException(status_code=404, detail="Survey not found")

    execution_ref = db.collection("survey_execution").document(survey_id)
    execution_doc = execution_ref.get()

    if not execution_doc.exists:
        raise HTTPException(status_code=404, detail="Survey execution not found")

    execution = decode(execution_doc.to_dict())

    check_run(execution, run_id)

    if execution.get("run_id"):
        route = decode(survey_doc.to_dict())["route"]
        expected = {p["sample_point_id"] for p in route["sampling_points"]}
        received = set()
        for doc in (
            db.collection("readings")
            .where("run_id", "==", execution["run_id"])
            .stream()
        ):
            r = doc.to_dict()
            if (
                r.get("survey_id") == survey_id
                and r.get("capture_verified")
                and (r.get("detection_results") or {}).get("analyzed")
            ):
                received.add(r.get("planned_sample_point_id"))
        if expected - received:
            raise HTTPException(
                409,
                f"{len(expected - received)} points still need sensors and YOLO analysis",
            )
    invalidate(survey_id)
    now = datetime.now(timezone.utc)

    update = {"status": "completed", "completed_at": now, "updated_at": now}
    state = {"status": "completed", "updated_at": now}
    assignments.release(
        [(execution_ref, execution_doc, update), (survey_ref, survey_doc, state)],
        survey_id,
        execution,
    )

    return {
        "message": "Survey completed successfully",
        "survey_id": survey_id,
    }


@router.get("/{survey_id}/route")
async def get_assigned_route(survey_id: str):
    doc = db.collection("surveys").document(survey_id).get()

    if not doc.exists or doc.to_dict().get("trash_id"):
        raise HTTPException(status_code=404, detail="Survey not found")

    route = decode(doc.to_dict()).get("route")

    if not route:
        raise HTTPException(status_code=404, detail="Route not generated")

    return route
