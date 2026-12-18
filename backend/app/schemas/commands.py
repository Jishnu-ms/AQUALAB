from typing import Literal

from pydantic import BaseModel


class BoatCommand(BaseModel):
    command: Literal["start", "pause", "resume", "stop"]
