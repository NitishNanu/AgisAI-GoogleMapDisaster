"""
AegisAI Incident Module â€” ORM Model.

Defines the `incidents` table (replaces the legacy `disasters` table)
with full production-grade constraints, geospatial indexing, and proper
foreign key relationships.
"""

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database.base import Base, TimestampMixin
from app.modules.incident.enums import DisasterType, IncidentStatus, SeverityLevel

# Build check constraint values from enum members
_DISASTER_TYPES = "(" + ",".join(f"'{t.value}'" for t in DisasterType) + ")"
_SEVERITIES = "(" + ",".join(f"'{s.value}'" for s in SeverityLevel) + ")"
_STATUSES = "(" + ",".join(f"'{s.value}'" for s in IncidentStatus) + ")"


class Incident(Base, TimestampMixin):
    """
    Emergency incident entity â€” the core domain object of AegisAI.

    Each incident represents a real or simulated disaster event with:
    - Geospatial coordinates for mapping and proximity queries
    - Classification (type + severity) for resource matching
    - Operational status tracking through the incident lifecycle
    - Reporter attribution for audit trail
    """

    __tablename__ = "incidents"

    __table_args__ = (
        # DB-level enum enforcement â€” defense in depth beyond Pydantic validation
        CheckConstraint(f"disaster_type IN {_DISASTER_TYPES}", name="ck_incidents_type"),
        CheckConstraint(f"severity IN {_SEVERITIES}", name="ck_incidents_severity"),
        CheckConstraint(f"status IN {_STATUSES}", name="ck_incidents_status"),
        CheckConstraint("latitude >= -90 AND latitude <= 90", name="ck_incidents_lat"),
        CheckConstraint("longitude >= -180 AND longitude <= 180", name="ck_incidents_lon"),
        # Partial index for active incidents â€” most common query pattern
        Index("ix_incidents_status", "status"),
        Index("ix_incidents_type", "disaster_type"),
        Index("ix_incidents_severity", "severity"),
        Index("ix_incidents_reported_by", "reported_by"),
        Index("ix_incidents_lat_lon", "latitude", "longitude"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)

    title: Mapped[str] = mapped_column(String(200), nullable=False)

    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    disaster_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    severity: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default=SeverityLevel.LOW.value,
        server_default=SeverityLevel.LOW.value,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default=IncidentStatus.ACTIVE.value,
        server_default=IncidentStatus.ACTIVE.value,
    )

    latitude: Mapped[float] = mapped_column(Float, nullable=False)

    longitude: Mapped[float] = mapped_column(Float, nullable=False)

    # PostGIS geography column for accurate distance calculations
    # Nullable during migration from legacy schema; populated on create
    location = mapped_column(
        # geoalchemy2 Geography type for PostGIS
        # Defined as raw string to avoid import errors if geoalchemy2 unavailable
        __import__("geoalchemy2", fromlist=["Geography"]).Geography(
            geometry_type="POINT",
            srid=4326,
            spatial_index=True,
        ),
        nullable=True,  # nullable for test environments without PostGIS
    )

    # Affected radius in meters — updated as the incident spreads
    affected_radius_meters: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Estimated number of people affected (broad population count)
    estimated_affected_people: Mapped[int | None] = mapped_column(
        Integer, nullable=True, default=0, server_default="0"
    )

    # ------------------------------------------------------------------
    # Casualty tracking fields — read by TimeHorizonForecaster and
    # AI Decision Engine StateAggregator. Missing these = always 0.
    # ------------------------------------------------------------------
    estimated_casualties: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0",
        comment="Total casualties (dead + seriously injured)",
    )

    critical_patients: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0",
        comment="Patients requiring immediate ICU-level care",
    )

    # Operational dispatch priority (may differ from severity)
    priority: Mapped[str] = mapped_column(
        String(20), nullable=False, default="MEDIUM", server_default="MEDIUM",
        comment="Dispatch priority: LOW|MEDIUM|HIGH|CRITICAL",
    )

    reported_by: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    # SQLAlchemy relationship â€” lazy loaded to avoid N+1
    reporter = relationship(
        "User",
        foreign_keys=[reported_by],
        lazy="select",
    )


class IncidentUpdateLog(Base, TimestampMixin):
    """
    Crowdsourced / field situation update & citizen feedback log for an incident.
    Allows citizens and responders on the ground to submit repeated updates
    as conditions evolve, with Human-in-the-Loop verification state.
    """

    __tablename__ = "incident_updates"

    __table_args__ = (
        CheckConstraint(
            "verification_status IN ('UNVERIFIED','VERIFIED','REJECTED')",
            name="ck_incident_updates_verification_status",
        ),
        Index("ix_incident_updates_incident_id", "incident_id"),
        Index("ix_incident_updates_user_id", "user_id"),
        Index("ix_incident_updates_verification_status", "verification_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    incident_id: Mapped[int] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    author_name: Mapped[str] = mapped_column(String(120), nullable=False)
    author_role: Mapped[str] = mapped_column(String(30), nullable=False, default="CITIZEN")
    update_type: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="SITUATION_UPDATE",
        server_default="SITUATION_UPDATE",
    )
    severity_report: Mapped[str | None] = mapped_column(String(20), nullable=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    people_affected_estimate: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Human-in-the-loop verification metadata
    verification_status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="UNVERIFIED",
        server_default="UNVERIFIED",
    )
    verified_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_notes: Mapped[str | None] = mapped_column(String(500), nullable=True)

    # NLP extraction payload & confidence (Phase 2)
    nlp_extraction: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    extraction_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)


class FieldIntelligence(Base, TimestampMixin):
    """
    Derived per-incident FieldIntelligence snapshot aggregated from incident_updates.
    Keeps base Incident columns authoritative while giving AI engines advisory ground context.
    """

    __tablename__ = "field_intelligence"

    __table_args__ = (
        Index("ix_field_intelligence_incident_id", "incident_id", unique=True),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    incident_id: Mapped[int] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    total_updates_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    verified_updates_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    unverified_updates_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    weighted_signal_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, server_default="0")
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, server_default="0")
    escalation_recommended: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")

    advisory_severity: Mapped[str | None] = mapped_column(String(20), nullable=True)
    advisory_people_affected: Mapped[int | None] = mapped_column(Integer, nullable=True)
    advisory_casualties: Mapped[int | None] = mapped_column(Integer, nullable=True)
    advisory_trapped_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")

    hazards: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    blocked_roads: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    requested_vehicles: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    source_update_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    last_update_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EscalationProposal(Base, TimestampMixin):
    """
    Human-in-the-loop escalation proposal generated when field intelligence crosses thresholds.
    Only COMMANDER/ADMIN approval applies proposed updates to Incident.
    """

    __tablename__ = "escalation_proposals"

    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING','APPROVED','REJECTED')",
            name="ck_escalation_proposals_status",
        ),
        Index("ix_escalation_proposals_incident_id", "incident_id"),
        Index("ix_escalation_proposals_status", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    incident_id: Mapped[int] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="PENDING",
        server_default="PENDING",
    )
    proposed_severity: Mapped[str | None] = mapped_column(String(20), nullable=True)
    proposed_estimated_affected_people: Mapped[int | None] = mapped_column(Integer, nullable=True)
    proposed_estimated_casualties: Mapped[int | None] = mapped_column(Integer, nullable=True)
    trigger_reason: Mapped[str] = mapped_column(String(500), nullable=False)
    supporting_update_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)

    reviewed_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_notes: Mapped[str | None] = mapped_column(String(500), nullable=True)


IncidentUpdate = IncidentUpdateLog
