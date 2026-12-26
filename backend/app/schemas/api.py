"""HTTP request/response contracts."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class VehicleCreate(BaseModel):
    vehicle_uid: str = Field(min_length=1, max_length=80)
    make: str | None = Field(default=None, max_length=80)
    model: str | None = Field(default=None, max_length=80)
    registration: str | None = Field(default=None, max_length=32)


class VehicleRead(ORMModel):
    id: int
    vehicle_uid: str
    make: str | None
    model: str | None
    registration: str | None
    created_at: datetime


class InspectionCreate(BaseModel):
    vehicle_id: int
    inspection_type: Literal["check-in", "check-out"]
    inspected_at: datetime | None = None
    notes: str | None = None


class DamageRead(ORMModel):
    id: int
    predicted_class: str
    predicted_severity: str
    confidence: float
    corrected_class: str | None
    corrected_severity: str | None
    area_ratio: float | None
    component: str | None
    zone: str | None
    bbox_json: str | None
    mask_json: str | None


class MediaRead(ORMModel):
    id: int
    stored_name: str
    media_type: str
    angle: str | None
    analysis_status: str
    annotated_name: str | None
    damages: list[DamageRead] = []


class InspectionRead(ORMModel):
    id: int
    reference: str
    vehicle_id: int
    inspection_type: str
    inspected_at: datetime
    status: str
    human_validation_status: str
    notes: str | None
    media: list[MediaRead] = []


class DamageCorrection(BaseModel):
    corrected_class: str | None = Field(default=None, max_length=80)
    corrected_severity: Literal["light", "moderate", "important", "critical"] | None = None
    component: str | None = Field(default=None, max_length=100)
    zone: str | None = Field(default=None, max_length=100)
    corrected_by: str = Field(default="expert", max_length=100)


class CompareRequest(BaseModel):
    checkin_inspection_id: int
    checkout_inspection_id: int
    images_aligned: bool = False
    alignment_human_confirmed: bool = False


class VideoAnalysisResponse(BaseModel):
    job_id: str
    status: str
    message: str


class EstimateRequest(BaseModel):
    inspection_id: int
    currency: str = Field(default="MAD", min_length=3, max_length=8)


class ReportGenerateRequest(BaseModel):
    inspection_id: int


class RedactionRegion(BaseModel):
    kind: Literal["face", "license_plate", "other"]
    x: float = Field(ge=0, lt=1)
    y: float = Field(ge=0, lt=1)
    width: float = Field(gt=0, le=1)
    height: float = Field(gt=0, le=1)

    @model_validator(mode="after")
    def stays_within_image(self) -> "RedactionRegion":
        if self.x + self.width > 1 or self.y + self.height > 1:
            raise ValueError("La zone de masquage doit rester dans l’image normalisée.")
        return self


class VlmSummaryRequest(BaseModel):
    allow_external_transfer: bool = False
    media_id: int | None = None
    redaction_confirmed: bool = False
    redaction_regions: list[RedactionRegion] = Field(default_factory=list, max_length=30)


class AnalysisResponse(BaseModel):
    status: str
    message: str
    media_id: int | None = None
    inspection_id: int | None = None
    annotated_url: str | None = None
    damages: list[dict] = []


class HealthResponse(BaseModel):
    status: str
    model_status: str
    model_weights: str | None = None
