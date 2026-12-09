from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


class LatLon(BaseModel):
    model_config = ConfigDict(extra="forbid")
    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)
    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)


class BoundarySpec(BaseModel):
    """circle: center+radius_m; rectangle: center+width_m (east-west)+height_m
    (north-south), axis-aligned; polygon: vertices (3-100)."""
    model_config = ConfigDict(extra="forbid")
    type: Literal["circle", "rectangle", "polygon"]
    center: Optional[LatLon] = None
    radius_m: Optional[float] = Field(default=None, allow_inf_nan=False)
    width_m: Optional[float] = Field(default=None, allow_inf_nan=False)
    height_m: Optional[float] = Field(default=None, allow_inf_nan=False)
    vertices: Optional[List[LatLon]] = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def _shape(self):
        if self.type == "circle" and (self.center is None or self.radius_m is None):
            raise ValueError("circle requires center and radius_m")
        if self.type == "rectangle" and (self.center is None or self.width_m is None or self.height_m is None):
            raise ValueError("rectangle requires center, width_m and height_m")
        if self.type == "polygon" and (not self.vertices or len(self.vertices) < 3):
            raise ValueError("polygon requires at least 3 vertices")
        return self


class DeploymentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    origin: Optional[LatLon] = None  # optional only for HYBRID (fixed reference)
    mode: Literal["LIGHTWEIGHT", "HYBRID", "DEMO"] = "LIGHTWEIGHT"
    boundary: Optional[BoundarySpec] = None
    fleet_size: int = Field(default=10, ge=1, le=10)
    confirmed: bool = False
    terrain_available: Optional[bool] = None   # client-reported, not verified
    weather_available: Optional[bool] = None   # client-reported, not verified


class LocationCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")
    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)
    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)
    mode: Literal["LIGHTWEIGHT", "HYBRID", "DEMO"] = "LIGHTWEIGHT"


class MissionRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mission_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_\-]+$")
