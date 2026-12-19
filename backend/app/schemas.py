import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ObstructionOut(BaseModel):
    osm_id: int
    building_type: str
    height_m: float
    height_source: str
    clearance_m: float


class LinkBudgetOut(BaseModel):
    model_version: str
    power_kind: str
    status: str
    baseline_dbm: float
    distance_loss_db: float
    obstruction_penalty_db: float | None
    terrain_penalty_db: float | None
    predicted_dbm: float | None
    sensitivity_low_dbm: float | None
    sensitivity_high_dbm: float | None
    sensitivity_note: str
    frequency_mhz: float
    path_loss_exponent: float
    assumed_eirp_dbm: float
    reference_distance_m: float
    loss_per_building_db: float
    building_loss_cap_db: float


class PredictionOut(BaseModel):
    lat: float
    lon: float
    tower_id: str | None
    tower_lat: float | None
    tower_lon: float | None
    tower_distance_m: float | None
    baseline_dbm: float | None
    obstruction_count: int
    obstruction_penalty_db: float
    terrain_penalty_db: float
    terrain_max_intrusion_m: float
    predicted_dbm: float | None
    obstructions: list[ObstructionOut]
    explanation: str
    status: str
    model_version: str
    terrain_samples_available: int
    terrain_samples_required: int
    buildings_checked: int | None
    link_budget: LinkBudgetOut | None
    evidence: list[str]


class TowerOut(BaseModel):
    id: str
    radio: str
    mcc: int
    mnc: int
    lat: float
    lon: float
    range_m: float
    samples: int

    model_config = {"from_attributes": True}


MeasurementSource = Literal["walk_test", "calibration", "passive"]


class MeasurementIn(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    device_height_estimate: float = Field(default=1.5, ge=0, le=500)
    actual_proxy_signal: float | None = Field(default=None, ge=0, le=100)   # throughput/latency-derived score
    actual_field_test_dbm: float | None = Field(default=None, ge=-200, le=-1)  # manual Field Test Mode entry
    source: MeasurementSource


class MeasurementOut(BaseModel):
    id: uuid.UUID
    timestamp: datetime
    lat: float
    lon: float
    tower_id: str | None
    tower_distance_m: float | None
    obstruction_count: int | None
    terrain_penalty: float | None
    predicted_dbm: float | None
    actual_proxy_signal: float | None
    actual_field_test_dbm: float | None
    source: str

    model_config = {"from_attributes": True}


class IngestRequest(BaseModel):
    lat_min: float
    lon_min: float
    lat_max: float
    lon_max: float
