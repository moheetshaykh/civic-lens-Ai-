"""
schemas.py — Pydantic v2 request/response models for CivicLens AI API.
All schemas use strict typing with field-level validation.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator


# ---------------------------------------------------------------------------
# Shared / Base
# ---------------------------------------------------------------------------

class OKResponse(BaseModel):
    ok: bool = True
    message: str = "Success"


# ---------------------------------------------------------------------------
# Citizen Schemas
# ---------------------------------------------------------------------------

class CitizenCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120, examples=["Jane Doe"])
    email: Optional[str] = Field(None, examples=["jane@example.com"])
    phone: Optional[str] = Field(None, examples=["+1-555-0100"])


class CitizenResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: int
    name: str
    email: Optional[str]
    phone: Optional[str]
    created_at: datetime


class CitizenRegister(BaseModel):
    name: str = Field(..., min_length=2, max_length=120, examples=["Jane Doe"])
    email: str = Field(..., examples=["jane@example.com"])
    password: str = Field(..., min_length=6, max_length=100)
    phone: Optional[str] = Field(None, examples=["+1-555-0100"])


class UserLoginRequest(BaseModel):
    username_or_email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=6, max_length=100)



# ---------------------------------------------------------------------------
# Complaint Schemas
# ---------------------------------------------------------------------------

class ComplaintCreate(BaseModel):
    """Payload sent by the citizen complaint form."""
    title: str = Field(..., min_length=2, max_length=200, examples=["Water leak on Main St."])
    description: str = Field(
        ..., min_length=3, max_length=4000,
        examples=["Large water leak erupting from the street at Elm & 4th Ave."]
    )
    location_text: Optional[str] = Field(None, max_length=300, examples=["Elm St & 4th Ave"])
    latitude: Optional[float] = Field(None, ge=-90.0, le=90.0)
    longitude: Optional[float] = Field(None, ge=-180.0, le=180.0)
    citizen_name: str = Field(..., min_length=2, max_length=120)
    citizen_email: Optional[str] = Field(None)
    citizen_phone: Optional[str] = None


class ComplaintListItem(BaseModel):
    """Compact representation used in queue/list views."""
    model_config = {"from_attributes": True}

    id: int
    ticket_number: str
    title: str
    category: Optional[str]
    priority: Optional[str]
    status: str
    location_text: Optional[str]
    ai_summary: Optional[str]
    is_duplicate_flag: bool
    duplicate_of_id: Optional[int]
    duplicate_similarity_score: Optional[float]
    vision_label: Optional[str]
    vision_confidence: Optional[float]
    created_at: datetime
    updated_at: datetime
    citizen_name: Optional[str] = None
    department_name: Optional[str] = None

    @model_validator(mode="after")
    def populate_related_names(self) -> "ComplaintListItem":
        return self


class ComplaintResponse(BaseModel):
    """Full complaint detail used by admin detail panel and citizen tracking."""
    model_config = {"from_attributes": True}

    id: int
    ticket_number: str
    title: str
    description: str
    category: Optional[str]
    priority: Optional[str]
    status: str
    location_text: Optional[str]
    latitude: Optional[float]
    longitude: Optional[float]
    image_path: Optional[str]
    ai_summary: Optional[str]
    ai_category_confidence: Optional[float]
    ai_priority_confidence: Optional[float]
    vision_label: Optional[str]
    vision_confidence: Optional[float]
    is_duplicate_flag: bool
    duplicate_of_id: Optional[int]
    duplicate_similarity_score: Optional[float]
    resolution_time_hours: Optional[float]
    created_at: datetime
    updated_at: datetime
    resolved_at: Optional[datetime]
    citizen_id: Optional[int]
    department_id: Optional[int]
    citizen: Optional[CitizenResponse] = None
    department_name: Optional[str] = None
    admin_notes: Optional[str] = None


class ComplaintSubmitResponse(BaseModel):
    """Response returned after a successful complaint submission."""
    ticket_number: str
    id: int
    ai_preview: "AIPreviewResponse"
    message: str = "Complaint submitted successfully. AI analysis complete."


# ---------------------------------------------------------------------------
# AI Preview / Pre-Analysis Schemas
# ---------------------------------------------------------------------------

class AIPreviewRequest(BaseModel):
    """Sent by the citizen portal textarea (live debounce) and on submit."""
    text: str = Field(..., min_length=5, max_length=4000)
    image_path: Optional[str] = None


class AIPreviewResponse(BaseModel):
    """Live AI analysis returned by /api/ai/preview."""
    predicted_category: str
    category_confidence: float
    predicted_priority: str
    priority_confidence: float
    routing_department: str
    ai_summary: str
    vision_label: Optional[str] = None
    vision_confidence: Optional[float] = None
    is_potential_duplicate: bool = False
    duplicate_ticket_number: Optional[str] = None
    duplicate_similarity: Optional[float] = None


# ---------------------------------------------------------------------------
# Admin Schemas
# ---------------------------------------------------------------------------

class AdminAssignRequest(BaseModel):
    complaint_id: int
    department_id: int
    priority_override: Optional[str] = Field(
        None,
        description="Override AI priority. Must be one of: Low, Medium, High, Critical"
    )

    @field_validator("priority_override")
    @classmethod
    def validate_priority(cls, v: Optional[str]) -> Optional[str]:
        valid = {"Low", "Medium", "High", "Critical"}
        if v is not None and v not in valid:
            raise ValueError(f"priority_override must be one of {valid}")
        return v


class AdminStatusUpdateRequest(BaseModel):
    new_status: str = Field(..., description="One of: Open, Assigned, In_Progress, Resolved")
    admin_notes: Optional[str] = Field(None, description="Optional note or remark for the citizen explaining the status update")

    @field_validator("new_status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        valid = {"Open", "Assigned", "In_Progress", "Resolved"}
        if v not in valid:
            raise ValueError(f"new_status must be one of {valid}")
        return v


class MergeDuplicateRequest(BaseModel):
    primary_id: int = Field(..., description="The ticket to keep")
    duplicate_id: int = Field(..., description="The ticket to mark as duplicate")


class DepartmentResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: int
    name: str
    contact_email: Optional[str]
    specialization: Optional[str]


class AdminQueueFilters(BaseModel):
    """Query parameters for the admin queue endpoint."""
    status: Optional[str] = None
    priority: Optional[str] = None
    category: Optional[str] = None
    limit: int = Field(50, ge=1, le=200)
    offset: int = Field(0, ge=0)


# ---------------------------------------------------------------------------
# Analytics Schemas
# ---------------------------------------------------------------------------

class ResolutionStats(BaseModel):
    mean_hours: float
    median_hours: float
    mode_hours: Optional[float]
    std_dev_hours: float
    variance_hours: float
    min_hours: float
    max_hours: float
    q1_hours: float
    q3_hours: float
    iqr_hours: float
    upper_fence_hours: float
    sample_size: int


class CategoryFrequencyItem(BaseModel):
    category: str
    count: int
    percentage: float


class OutlierTicket(BaseModel):
    id: int
    ticket_number: str
    title: str
    status: str
    priority: Optional[str]
    resolution_time_hours: float
    category: Optional[str]


class OutlierReport(BaseModel):
    upper_fence_hours: float
    q1_hours: float
    q3_hours: float
    iqr_hours: float
    outlier_count: int
    outliers: list[OutlierTicket]


class VolumeTrendPoint(BaseModel):
    date: str
    count: int
    moving_avg: float


class KPISummary(BaseModel):
    total_complaints: int
    unassigned_count: int
    critical_count: int
    mean_resolution_hours: Optional[float]
    duplicates_flagged: int
    resolved_count: int
    open_count: int
    in_progress_count: int


class AnalyticsSummary(BaseModel):
    kpi: KPISummary
    resolution_stats: Optional[ResolutionStats]
    category_frequency: list[CategoryFrequencyItem]
    outlier_report: OutlierReport
    volume_trend: list[VolumeTrendPoint]
    priority_distribution: dict[str, int]
