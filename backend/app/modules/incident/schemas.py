"""
AegisAI Incident Module â€” Pydantic v2 Schemas.

Strictly typed request and response schemas for incident management.
All geographic coordinates are validated at the schema level.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.incident.enums import DisasterType, IncidentStatus, SeverityLevel


# ---------------------------------------------------------------------------
# Request schemas
# ---------------------------------------------------------------------------
class IncidentCreate(BaseModel):
    """Schema for reporting a new incident."""

    title: str = Field(..., min_length=5, max_length=200, description="Incident title")
    description: str | None = Field(default=None, max_length=2000, description="Detailed description")
    disaster_type: DisasterType = Field(..., description="Classification of the disaster")
    severity: SeverityLevel = Field(default=SeverityLevel.MEDIUM, description="Severity level")
    latitude: float = Field(..., ge=-90.0, le=90.0, description="Incident latitude (WGS84)")
    longitude: float = Field(..., ge=-180.0, le=180.0, description="Incident longitude (WGS84)")
    affected_radius_meters: float | None = Field(
        default=None, gt=0, le=500_000, description="Estimated affected radius in meters"
    )
    estimated_affected_people: int | None = Field(
        default=None, ge=0, description="Estimated number of affected people"
    )

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, v: str) -> str:
        """Title must not be whitespace only."""
        stripped = v.strip()
        if not stripped:
            raise ValueError("Incident title must not be blank.")
        return stripped


class IncidentUpdate(BaseModel):
    """Schema for updating an existing incident. All fields optional (PATCH semantics)."""

    title: str | None = Field(default=None, min_length=5, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    severity: SeverityLevel | None = Field(default=None)
    status: IncidentStatus | None = Field(default=None)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    affected_radius_meters: float | None = Field(default=None, gt=0, le=500_000)
    estimated_affected_people: int | None = Field(default=None, ge=0)


# ---------------------------------------------------------------------------
# Response schemas
# ---------------------------------------------------------------------------
class ReporterSummary(BaseModel):
    """Minimal reporter info embedded in incident responses."""

    id: int
    name: str
    role: str

    model_config = ConfigDict(from_attributes=True)


class IncidentResponse(BaseModel):
    """Full incident entity response."""

    id: int
    title: str
    description: str | None
    disaster_type: str
    severity: str
    status: str
    latitude: float
    longitude: float
    affected_radius_meters: float | None
    estimated_affected_people: int | None
    reported_by: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class IncidentSummary(BaseModel):
    """Compact incident representation for list endpoints."""

    id: int
    title: str
    disaster_type: str
    severity: str
    status: str
    latitude: float
    longitude: float
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class NearbyResourceResult(BaseModel):
    """Result item for nearby-resource proximity queries."""

    id: int
    name: str
    distance_meters: float
    latitude: float
    longitude: float
    extra_fields: dict = Field(default_factory=dict)


IncidentFeedbackType = Literal[
    "SITUATION_UPDATE",
    "ESCALATION",
    "HELP_NEEDED",
    "ROAD_BLOCKED",
    "MEDICAL_NEEDED",
    "ALL_CLEAR",
]


class IncidentFeedbackCreate(BaseModel):
    """Live field update / citizen ground feedback submitted for an incident."""

    message: str = Field(..., min_length=3, max_length=1500, description="Ground situation update")
    update_type: IncidentFeedbackType = Field(
        default="SITUATION_UPDATE",
        description="Category of citizen/field update",
    )
    severity_report: SeverityLevel | None = Field(
        default=None,
        description="Optional observed severity on the ground",
    )
    people_affected_estimate: int | None = Field(
        default=None,
        ge=0,
        description="Optional updated count of affected/trapped people",
    )

    @field_validator("message")
    @classmethod
    def message_not_blank(cls, v: str) -> str:
        from app.core.config.settings import settings

        stripped = v.strip()
        if len(stripped) < 3:
            raise ValueError("Update message must be at least 3 characters.")
        if len(stripped) > settings.INCIDENT_UPDATE_MAX_MESSAGE_LENGTH:
            raise ValueError(
                f"Update message exceeds max length of {settings.INCIDENT_UPDATE_MAX_MESSAGE_LENGTH} characters."
            )
        return stripped


class IncidentFeedbackResponse(BaseModel):
    """Serialized ground update / citizen feedback item."""

    id: int
    incident_id: int
    user_id: int
    author_name: str
    author_role: str
    update_type: str
    severity_report: str | None
    message: str
    people_affected_estimate: int | None
    verification_status: str = "UNVERIFIED"
    verified_by: int | None = None
    verified_at: datetime | None = None
    verification_notes: str | None = None
    nlp_extraction: dict | None = None
    extraction_confidence: float | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class UpdateVerificationRequest(BaseModel):
    """Commander verification or rejection of a ground report update."""

    status: Literal["VERIFIED", "REJECTED"] = Field(..., description="Target verification status")
    notes: str | None = Field(default=None, max_length=500, description="Optional verification notes")


class FieldIntelligenceResponse(BaseModel):
    """Derived per-incident FieldIntelligence snapshot."""

    incident_id: int
    total_updates_count: int = 0
    verified_updates_count: int = 0
    unverified_updates_count: int = 0
    weighted_signal_score: float = 0.0
    confidence: float = 0.0
    escalation_recommended: bool = False
    advisory_severity: str | None = None
    advisory_people_affected: int | None = None
    advisory_casualties: int | None = None
    advisory_trapped_count: int = 0
    hazards: list[str] = Field(default_factory=list)
    blocked_roads: list[str] = Field(default_factory=list)
    requested_vehicles: list[str] = Field(default_factory=list)
    source_update_ids: list[int] = Field(default_factory=list)
    last_update_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class EscalationProposalResponse(BaseModel):
    """Serialized Human-in-the-Loop EscalationProposal."""

    id: int
    incident_id: int
    status: str
    proposed_severity: str | None
    proposed_estimated_affected_people: int | None
    proposed_estimated_casualties: int | None
    trigger_reason: str
    supporting_update_ids: list[int] = Field(default_factory=list)
    reviewed_by: int | None = None
    reviewed_at: datetime | None = None
    review_notes: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class EscalationResolveRequest(BaseModel):
    """Commander decision to approve or reject an escalation proposal."""

    action: Literal["APPROVED", "REJECTED"] = Field(..., description="Approval decision")
    notes: str | None = Field(default=None, max_length=500, description="Optional commander notes")
