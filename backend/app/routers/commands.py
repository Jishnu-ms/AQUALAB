from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException

from app.core.firebase import db, decode, encode
from uuid import uuid4
from app.services.state import routes, empty_commands, invalidate
from app.schemas.commands import BoatCommand
from app.services.vision import check_mode
from app.services import photos, assignments, hosted_simulator as simulator

router = APIRouter(prefix="/api/surveys", tags=["Boat Control"])

surveys = db.collection("surveys")
commands = db.collection("boat_commands")


@router.post("/{survey_id}/commands")
async def send_command(survey_id: str, request: BoatCommand):
    survey_ref = surveys.document(survey_id)
    survey_doc = survey_ref.get()

    if not survey_doc.exists:
        raise HTTPException(status_code=404, detail="Survey not found")

    survey = decode(survey_doc.to_dict())
    if survey.get("trash_id"):
        raise HTTPException(409, "Restore this survey first.")
    command = request.command
    if request.hosted and request.device_id:
        raise HTTPException(400, "Select only one controller")

    execution_ref = db.collection("survey_execution").document(survey_id)
    execution_doc = execution_ref.get()
    execution = decode(execution_doc.to_dict()) if execution_doc.exists else {}

    current_status = execution.get("status", "not_started")

    if command != "start" and (
        execution.get("device_id") or execution.get("hosted") or request.run_id
    ):
        if request.run_id != execution.get("run_id"):
            raise HTTPException(
                409, "Run changed. Reload the survey before commanding it."
            )

    if command == "start":
        if simulator.busy(survey_id):
            raise HTTPException(
                409, "Wait for this simulation to finish before restarting."
            )
        previous_device = execution.get("device_id")
        if previous_device and current_status == "stopped":
            prior = assignments.lookup(previous_device, True).to_dict() or {}
            if prior.get("run_id") == execution.get("run_id"):
                raise HTTPException(
                    409, "Wait for the previous device to confirm stop."
                )
        if not survey.get("route"):
            raise HTTPException(
                status_code=400,
                detail="Generate a survey route before starting",
            )

        if current_status not in ["not_started", "stopped", "completed"]:
            raise HTTPException(
                status_code=400,
                detail="Survey is already active",
            )

        if not survey["route"].get("sampling_points"):
            raise HTTPException(400, "Regenerate route with sampling points")
        if not photos.settings.DEMO:
            await photos.check_bucket()
        route = survey["route"]["segments"]

        execution = {
            "survey_id": survey_id,
            "run_id": uuid4().hex,
            "device_id": request.device_id,
            "hosted": request.hosted,
            "speed_mps": request.speed_mps if request.hosted else None,
            "simulation_error": None,
            "completed_at": None,
            "detection_mode": check_mode(survey.get("detection_mode", "local")),
            "status": "running",
            "current_segment": 0,
            "current_waypoint": 0,
            "total_segments": len(route),
            "total_waypoints": sum(len(s) for s in route),
            "started_at": datetime.now(timezone.utc),
        }

    elif command == "pause":
        if current_status != "running":
            raise HTTPException(
                status_code=400,
                detail="Only a running survey can be paused",
            )
        execution["status"] = "paused"

    elif command == "resume":
        if current_status != "paused":
            raise HTTPException(
                status_code=400,
                detail="Only a paused survey can be resumed",
            )
        execution["status"] = "running"

    elif command == "stop":
        if current_status not in ["running", "paused"]:
            raise HTTPException(
                status_code=400,
                detail="Survey is not active",
            )
        execution["status"] = "stopped"

    now = datetime.now(timezone.utc)
    execution["updated_at"] = now

    device_id = execution.get("device_id")
    command_data = {
        "device_id": device_id,
        "survey_id": survey_id,
        "run_id": execution.get("run_id"),
        "command": command,
        "created_at": now,
        "status": "pending",
    }

    if execution.get("hosted"):
        simulator.prepare(survey_id, execution, survey["route"], command)
        command_data.update(device_id="hosted", status="received", acknowledged_at=now)
    command_ref = commands.document()
    status = "cancelled" if command == "stop" else execution["status"]
    update = {"status": status, "updated_at": now}
    changes = [
        (execution_ref, execution_doc, execution),
        (survey_ref, survey_doc, update),
    ]
    if device_id:
        pending = assignments.change_device(
            changes,
            device_id,
            survey_id,
            execution,
            command,
            command_ref.id,
            survey.get("mode", "guided"),
        )
        if not pending:
            command_data["status"] = "cancelled"
    changes.append((command_ref, None, command_data))
    assignments.commit(changes, device_id)

    empty_commands.pop(survey_id, None)
    if command == "start":
        routes[survey_id] = survey["route"]
    invalidate(survey_id)
    if execution.get("hosted"):
        simulator.dispatch(survey_id, execution, survey["route"], command)
    return {
        "message": f"{command.capitalize()} command recorded",
        "command_id": command_ref.id,
        "execution": execution,
    }


@router.get("/{survey_id}/execution")
async def get_execution_status(survey_id: str):
    doc = db.collection("survey_execution").document(survey_id).get()

    if not doc.exists:
        raise HTTPException(
            status_code=404,
            detail="Survey execution not found",
        )

    data = decode(doc.to_dict())
    if data.get("hosted") and data.get("status") in ("running", "paused"):
        data["interrupted"] = not simulator.busy(survey_id, data.get("run_id"))
    return data
