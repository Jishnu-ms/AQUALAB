from datetime import datetime
from pydantic import BaseModel, Field


class TelemetryCreate(BaseModel):
    model_config = {"allow_inf_nan": False}
    survey_id: str

    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    heading: float = Field(ge=0, lt=360)

    ph: float = Field(ge=0, le=14)
    tds: float = Field(ge=0)
    turbidity: float = Field(ge=0)
    temperature: float

    timestamp: datetime
    planned_sample_point_id: str | None = None
    source: str = Field(default="unspecified", max_length=40)
    device_id: str | None = Field(default=None, max_length=80)
    event_id: str | None = Field(default=None, max_length=100, min_length=1)


class BoatStatus(BaseModel):
    survey_id: str
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    heading: float = Field(ge=0, lt=360)

    battery_percentage: float = Field(ge=0, le=100)
    gps_status: str
    sensor_status: str
    camera_status: str
    communication_status: str
