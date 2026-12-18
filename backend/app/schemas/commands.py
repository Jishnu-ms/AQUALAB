from typing import Literal

from pydantic import BaseModel, ConfigDict
from app.services.assignments import DeviceId


class BoatCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")
    device_id: DeviceId | None = None
    run_id: str | None = None
    command: Literal["start", "pause", "resume", "stop"]
