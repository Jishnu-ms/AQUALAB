"""Only station operators can provision a key. Devices see one assignment."""

from secrets import token_urlsafe

from fastapi import APIRouter, Depends, Form, Header, HTTPException, UploadFile
from pydantic import BaseModel, Field
from app.services import assignments as store
from app.services.assignments import DeviceId
from app.routers import boat, capture, telemetry
from app.schemas.telemetry import BoatStatus

station_router = APIRouter(prefix="/api/station/devices", tags=["Station devices"])
device_router = APIRouter(prefix="/api/devices/{device_id}", tags=["Assigned device"])


class Pair(BaseModel):
    rotate: bool = False


class Heartbeat(BaseModel):
    battery_percentage: float | None = Field(default=None, ge=0, le=100)
    gps_status: str | None = Field(default=None, max_length=32)


class Ack(BaseModel):
    run_id: str = Field(min_length=1, max_length=64)
    command_id: str = Field(min_length=1, max_length=128)


@station_router.get("/{device_id}")
async def device_status(device_id: DeviceId):
    return store.view(device_id, store.lookup(device_id).to_dict() or {})


@station_router.post("/{device_id}/pair")
async def pair(device_id: DeviceId, request: Pair):
    key = token_urlsafe(32)
    store.pair(device_id, key, request.rotate)
    return {"device_id": device_id, "device_key": key}


async def identity(device_id: DeviceId, x_device_key: str = Header("")):
    return store.authenticate(device_id, x_device_key)


async def current(
    device_id: DeviceId, record=Depends(identity), x_run_id: str = Header("")
):
    if (
        not x_run_id
        or record.get("run_id") != x_run_id
        or record.get("status") not in ("running", "paused")
        or not record.get("accepted_at")
    ):
        raise HTTPException(
            409, "No accepted assignment for this run. Check assignment."
        )
    return store.view(device_id, record)


async def moving(state=Depends(current)):
    if state["status"] != "running" or not state["acknowledged"]:
        raise HTTPException(409, "Mission paused or awaiting acknowledgement")
    return state


@device_router.post("/heartbeat")
async def heartbeat(device_id: DeviceId, request: Heartbeat, record=Depends(identity)):
    return store.heartbeat(device_id, record, request.model_dump(exclude_none=True))


@device_router.get("/assignment")
async def assignment(device_id: DeviceId, record=Depends(identity)):
    return store.view(device_id, record)


@device_router.post("/accept")
async def accept(device_id: DeviceId, request: Ack, x_device_key: str = Header("")):
    store.authenticate(device_id, x_device_key)
    return store.accept(device_id, request.run_id, request.command_id, x_device_key)


@device_router.get("/route")
async def route(state=Depends(current)):
    return await boat.get_assigned_route(state["survey_id"])


@device_router.post("/status")
async def status(request: BoatStatus, state=Depends(current)):
    if request.survey_id != state["survey_id"]:
        raise HTTPException(409, "Status for a different survey")
    return telemetry.update_boat_status(request)


@device_router.post("/progress")
async def progress(request: boat.ProgressUpdate, state=Depends(moving)):
    return await boat.progress_run(state["survey_id"], request, state["run_id"])


@device_router.post("/capture")
async def upload(
    reading: str = Form(...), image: UploadFile = ..., state=Depends(moving)
):
    return await capture.submit(reading, image, state)


@device_router.post("/complete")
async def complete(state=Depends(moving)):
    return await boat.complete_run(state["survey_id"], state["run_id"])
