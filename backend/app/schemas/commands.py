from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from app.services.assignments import DeviceId


class BoatCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")
    device_id: DeviceId | None = None
    run_id: str | None = None
    hosted: bool = False
    speed_mps: float = Field(default=2, ge=0.5, le=10)
    command: Literal["start", "pause", "resume", "stop"]
