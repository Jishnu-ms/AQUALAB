from pydantic import BaseModel, Field


class RouteGenerateRequest(BaseModel):
    spacing_m: float = Field(default=10.0, gt=0, le=100)
    sampling_interval_m: float = Field(default=10.0, gt=0, le=100)
    safety_margin_m: float = Field(default=0.5, ge=0, le=5)
