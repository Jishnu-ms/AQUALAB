from typing import Literal

from pydantic import BaseModel, Field


class GeoPoint(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class SurveyCreate(BaseModel):
    detection_mode: Literal["local", "cloud", "compare"] = "local"
    name: str
    description: str = ""
    mode: Literal["autonomous", "guided"]
    boundary: list[GeoPoint] = Field(min_length=3)


class SurveyStatusUpdate(BaseModel):
    status: Literal[
        "planned",
        "running",
        "paused",
        "completed",
        "cancelled",
    ]
