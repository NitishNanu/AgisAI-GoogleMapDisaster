"""
AegisAI Incident Module â€” API Router.

Endpoints:
  POST   /api/v1/incidents                              â€” Report incident
  GET    /api/v1/incidents                              â€” List incidents (filtered)
  GET    /api/v1/incidents/{id}                         â€” Get incident by ID
  PUT    /api/v1/incidents/{id}                         â€” Update incident
  DELETE /api/v1/incidents/{id}                         â€” Delete incident (ADMIN/COMMANDER)
  GET    /api/v1/incidents/{id}/nearest-rescue-team     â€” PostGIS nearest team
  GET    /api/v1/incidents/{id}/nearby-hospitals        â€” Hospitals within radius
  GET    /api/v1/incidents/{id}/nearby-shelters         â€” Shelters within radius
  GET    /api/v1/incidents/{id}/recommended-teams       â€” AI-ranked team recommendations
"""

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.cache.idempotency import idempotency_manager
from app.core.common.response import ApiResponse
from app.core.config.settings import settings
from app.core.database.session import get_db
from app.core.middleware.rate_limiter import limiter, user_incident_rate_key
from app.core.security.jwt import RequireRole, get_current_active_user
from app.core.websocket.manager import ws_manager
from app.modules.auth.models import User
from app.modules.incident.field_intelligence import (
    FieldIntelligenceService,
    run_field_intelligence_pipeline,
)
from app.modules.incident.schemas import (
    EscalationProposalResponse,
    EscalationResolveRequest,
    FieldIntelligenceResponse,
    IncidentCreate,
    IncidentFeedbackCreate,
    IncidentFeedbackResponse,
    IncidentResponse,
    IncidentSummary,
    IncidentUpdate,
    UpdateVerificationRequest,
)
from app.modules.incident.service import IncidentService

router = APIRouter(prefix="/incidents", tags=["Incident Management"])


@router.post(
    "",
    response_model=ApiResponse[IncidentResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Report a new emergency incident",
)
async def report_incident(
    payload: IncidentCreate,
    response: Response,
    x_idempotency_key: str | None = Header(None, alias="X-Idempotency-Key"),
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> ApiResponse[IncidentResponse]:
    """
    Report a new emergency incident at the specified coordinates.
    Any authenticated user may report an incident. Supports idempotent retries.
    """
    effective_key = x_idempotency_key or idempotency_key
    if effective_key:
        cached_data = idempotency_manager.check_and_get(
            key=effective_key,
            user_id=current_user.id,
            method="POST",
            path="/api/v1/incidents",
            body=payload.model_dump(),
        )
        if cached_data:
            response.status_code = status.HTTP_200_OK
            return ApiResponse.ok(
                data=IncidentResponse(**cached_data),
                message="Returning previously reported incident (idempotent duplicate).",
            )

    incident = IncidentService.report_incident(db, payload, reporter_id=current_user.id)
    response_data = IncidentResponse.model_validate(incident)

    if effective_key:
        idempotency_manager.store_scoped(
            key=effective_key,
            user_id=current_user.id,
            method="POST",
            path="/api/v1/incidents",
            response_data=response_data.model_dump(mode="json"),
            body=payload.model_dump(),
            ttl_seconds=86400,
        )

    # Broadcast to connected WebSocket clients
    try:
        await ws_manager.broadcast_to_channel(
            channel="incidents",
            event_type="INCIDENT_CREATED",
            data={
                "id": incident.id,
                "title": incident.title,
                "description": incident.description,
                "disaster_type": incident.disaster_type,
                "severity": incident.severity,
                "status": incident.status,
                "latitude": incident.latitude,
                "longitude": incident.longitude,
                "affected_radius_meters": incident.affected_radius_meters,
                "estimated_affected_people": incident.estimated_affected_people,
                "created_at": incident.created_at.isoformat() if incident.created_at else None,
            }
        )
    except Exception:
        pass

    return ApiResponse.created(
        data=response_data,
        message="Incident reported successfully.",
    )


@router.get(
    "",
    response_model=ApiResponse[dict],
    summary="List incidents with optional filters",
)
def list_incidents(
    page: int = Query(default=1, ge=1, description="Page number"),
    page_size: int = Query(default=50, ge=1, le=200, description="Items per page"),
    status_filter: str | None = Query(default=None, alias="status", description="Filter by status"),
    type_filter: str | None = Query(default=None, alias="type", description="Filter by disaster type"),
    severity_filter: str | None = Query(default=None, alias="severity", description="Filter by severity"),
    db: Session = Depends(get_db),
) -> ApiResponse[dict]:
    """Return a paginated, filterable list of incidents."""
    incidents, total = IncidentService.list_incidents(
        db,
        page=page,
        page_size=page_size,
        status_filter=status_filter,
        type_filter=type_filter,
        severity_filter=severity_filter,
    )
    items = [IncidentSummary.model_validate(i) for i in incidents]
    return ApiResponse.paginated(
        data=[item.model_dump() for item in items],
        total=total,
        page=page,
        page_size=page_size,
        message=f"Retrieved {len(items)} incidents.",
    )


@router.get(
    "/{incident_id}",
    response_model=ApiResponse[IncidentResponse],
    summary="Get incident by ID",
)
def get_incident(
    incident_id: int,
    db: Session = Depends(get_db),
) -> ApiResponse[IncidentResponse]:
    """Retrieve full details of a single incident."""
    incident = IncidentService.get_incident(db, incident_id)
    return ApiResponse.ok(
        data=IncidentResponse.model_validate(incident),
        message="Incident retrieved successfully.",
    )


@router.put(
    "/{incident_id}",
    response_model=ApiResponse[IncidentResponse],
    summary="Update an incident",
)
async def update_incident(
    incident_id: int,
    payload: IncidentUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(RequireRole(["ADMIN", "COMMANDER", "DISPATCHER"])),
) -> ApiResponse[IncidentResponse]:
    """
    Update incident details (status, severity, coordinates, etc.).
    Requires DISPATCHER, COMMANDER, or ADMIN role.
    """
    incident = IncidentService.update_incident(
        db,
        incident_id,
        payload,
        current_user_id=current_user.id,
        current_user_role=current_user.role,
    )
    response_data = IncidentResponse.model_validate(incident)

    try:
        await ws_manager.broadcast_to_channel(
            channel="incidents",
            event_type="INCIDENT_UPDATED",
            data={
                "id": incident.id,
                "title": incident.title,
                "description": incident.description,
                "disaster_type": incident.disaster_type,
                "severity": incident.severity,
                "status": incident.status,
                "latitude": incident.latitude,
                "longitude": incident.longitude,
                "affected_radius_meters": incident.affected_radius_meters,
                "estimated_affected_people": incident.estimated_affected_people,
                "updated_at": incident.updated_at.isoformat() if incident.updated_at else None,
            }
        )
    except Exception:
        pass

    return ApiResponse.ok(
        data=response_data,
        message="Incident updated successfully.",
    )


@router.delete(
    "/{incident_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an incident (ADMIN/COMMANDER only)",
)
def delete_incident(
    incident_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(RequireRole(["ADMIN", "COMMANDER"])),
) -> None:
    """Hard-delete an incident. Use status updates instead for audit trails."""
    IncidentService.delete_incident(
        db, incident_id, current_user_role=current_user.role
    )
    return None


@router.get(
    "/{incident_id}/nearest-rescue-team",
    response_model=ApiResponse[dict | None],
    summary="Find the nearest available rescue team",
)
def nearest_rescue_team(
    incident_id: int,
    db: Session = Depends(get_db),
) -> ApiResponse[dict | None]:
    """
    Return the single nearest available rescue team using PostGIS ST_Distance.
    Returns null data if no teams are available.
    """
    result = IncidentService.get_nearest_rescue_team(db, incident_id)
    if result is None:
        return ApiResponse.ok(data=None, message="No available rescue teams found.")
    return ApiResponse.ok(data=result, message="Nearest rescue team found.")


@router.get(
    "/{incident_id}/nearby-hospitals",
    response_model=ApiResponse[dict],
    summary="Find hospitals within radius",
)
def nearby_hospitals(
    incident_id: int,
    radius_km: float = Query(default=10.0, gt=0, le=100, description="Search radius in km"),
    db: Session = Depends(get_db),
) -> ApiResponse[dict]:
    """Return all hospitals within the specified radius of the incident."""
    hospitals = IncidentService.get_nearby_hospitals(db, incident_id, radius_km)
    return ApiResponse.ok(
        data={"count": len(hospitals), "radius_km": radius_km, "hospitals": hospitals},
        message=f"Found {len(hospitals)} hospitals within {radius_km} km.",
    )


@router.get(
    "/{incident_id}/nearby-shelters",
    response_model=ApiResponse[dict],
    summary="Find shelters within radius",
)
def nearby_shelters(
    incident_id: int,
    radius_km: float = Query(default=10.0, gt=0, le=100, description="Search radius in km"),
    db: Session = Depends(get_db),
) -> ApiResponse[dict]:
    """Return all shelters with available space within the specified radius."""
    shelters = IncidentService.get_nearby_shelters(db, incident_id, radius_km)
    return ApiResponse.ok(
        data={"count": len(shelters), "radius_km": radius_km, "shelters": shelters},
        message=f"Found {len(shelters)} shelters within {radius_km} km.",
    )


@router.get(
    "/{incident_id}/recommended-teams",
    response_model=ApiResponse[dict],
    summary="Get AI-ranked rescue team recommendations",
)
async def recommended_teams(
    incident_id: int,
    limit: int = Query(default=5, ge=1, le=20, description="Number of teams to rank"),
    db: Session = Depends(get_db),
) -> ApiResponse[dict]:
    """
    Return ranked rescue team recommendations using OSRM routing and scoring.
    Teams are scored by ETA, vehicle type suitability, and team size.
    """
    teams = await IncidentService.get_recommended_teams(db, incident_id, limit=limit)
    return ApiResponse.ok(
        data={
            "incident_id": incident_id,
            "count": len(teams),
            "recommended": teams[0] if teams else None,
            "all_teams": teams,
        },
        message=f"Ranked {len(teams)} rescue teams.",
    )


@router.post(
    "/auto-discover",
    response_model=ApiResponse[dict],
    summary="Auto-detect disaster and discover nearby shelters & rescue teams",
    description="Takes raw unstructured text, automatically extracts disaster type, geocodes coordinates, and auto-discovers optimal rescue teams, shelters, and hospitals.",
)
@limiter.limit("10/minute")
async def auto_discover_incident(
    request: Request,
    payload: dict,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> ApiResponse[dict]:
    text = payload.get("text", "")
    persist = bool(payload.get("persist", False))

    result = await IncidentService.auto_discover_from_text(
        db=db,
        text=text,
        reporter_id=current_user.id,
        persist=persist,
    )

    # Broadcast to WebSocket if persisted
    if persist and result.get("detected_disaster", {}).get("incident_id"):
        try:
            inc_info = result["detected_disaster"]
            await ws_manager.broadcast_to_channel(
                channel="incidents",
                event_type="INCIDENT_CREATED",
                data={
                    "id": inc_info["incident_id"],
                    "title": f"Auto-Detected: {inc_info['disaster_type']}",
                    "disaster_type": inc_info["disaster_type"],
                    "severity": inc_info["severity"],
                    "latitude": inc_info["latitude"],
                    "longitude": inc_info["longitude"],
                    "status": "REPORTED",
                }
            )
        except Exception:
            pass

    return ApiResponse.ok(
        data=result,
        message="Disaster, shelters, and rescue teams auto-discovered successfully.",
    )


@router.get(
    "/{incident_id}/report.pdf",
    summary="Export ICS-201 / ICS-204 Incident Action Plan (PDF)",
)
def export_incident_pdf(
    incident_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(RequireRole(["ADMIN", "COMMANDER", "DISPATCHER"])),
):
    """
    Generate and stream a formal ICS-201 / ICS-204 Incident Action Plan PDF.
    Restricted to authorized emergency roles: ADMIN, COMMANDER, DISPATCHER.
    """
    from fastapi.responses import Response

    from app.core.common.exceptions import EntityNotFoundException
    from app.modules.audit.models import AuditLog
    from app.modules.audit.service import AuditService
    from app.modules.incident.models import Incident
    from app.modules.incident.pdf_report import generate_incident_ics_pdf
    from app.modules.resource.models import ResourceAssignment

    incident = db.query(Incident).filter(Incident.id == incident_id).first()
    if not incident:
        raise EntityNotFoundException("Incident", incident_id)

    assignments = (
        db.query(ResourceAssignment)
        .filter(ResourceAssignment.incident_id == incident_id)
        .all()
    )

    audit_entry = (
        db.query(AuditLog)
        .filter(AuditLog.entity_id == str(incident_id))
        .order_by(AuditLog.id.desc())
        .first()
    )
    if not audit_entry:
        audit_entry = db.query(AuditLog).order_by(AuditLog.id.desc()).first()

    pdf_bytes = generate_incident_ics_pdf(
        incident=incident,
        assignments=assignments,
        audit_entry=audit_entry,
        chain_valid=True,
    )

    # Log PDF export in audit trail
    AuditService.log(
        db=db,
        action="INCIDENT_REPORT_EXPORTED",
        entity_type="incidents",
        entity_id=incident_id,
        user_id=current_user.id,
        details={"report_type": "ICS-201-204-PDF", "size_bytes": len(pdf_bytes)},
    )

    filename = f"incident_{incident_id}_ics_report.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(len(pdf_bytes)),
        },
    )


@router.get(
    "/{incident_id}/updates",
    response_model=ApiResponse[list[IncidentFeedbackResponse]],
    summary="List live ground updates & citizen feedback for an incident",
)
def list_incident_updates(
    incident_id: int,
    db: Session = Depends(get_db),
) -> ApiResponse[list[IncidentFeedbackResponse]]:
    """Return chronological (newest-first) field/citizen updates for an incident."""
    entries = IncidentService.list_incident_updates(db, incident_id)
    serialized = [IncidentFeedbackResponse.model_validate(e) for e in entries]
    return ApiResponse.ok(
        data=serialized,
        message=f"Retrieved {len(serialized)} situation updates.",
    )


def _resolve_bg_session(request: Request):
    """Resolve background DB session factory respecting pytest dependency overrides."""
    override = request.app.dependency_overrides.get(get_db)
    if override is not None:
        def _factory():
            res = override()
            return next(res) if hasattr(res, "__next__") else res
        return _factory, False
    return None, True


@router.post(
    "/{incident_id}/updates",
    response_model=ApiResponse[IncidentFeedbackResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Post a live ground update / citizen feedback on an incident",
)
@limiter.limit(settings.INCIDENT_UPDATE_RATE_LIMIT, key_func=user_incident_rate_key)
async def post_incident_update(
    request: Request,
    incident_id: int,
    payload: IncidentFeedbackCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> ApiResponse[IncidentFeedbackResponse]:
    """
    Allow any authenticated user (including CITIZEN) to post repeated ground
    updates/feedback so command & responders know what is happening on site.
    Schedules FieldIntelligence recomputation in the background.
    """
    entry = IncidentService.add_incident_update(
        db=db,
        incident_id=incident_id,
        payload=payload,
        user_id=current_user.id,
        user_name=getattr(current_user, "name", "Citizen Reporter"),
        user_role=getattr(current_user, "role", "CITIZEN"),
    )
    response_data = IncidentFeedbackResponse.model_validate(entry)

    try:
        await ws_manager.broadcast_to_channel(
            channel="incidents",
            event_type="INCIDENT_FEEDBACK",
            data=response_data.model_dump(mode="json"),
        )
    except Exception:
        pass

    session_factory, close_sess = _resolve_bg_session(request)
    background_tasks.add_task(
        run_field_intelligence_pipeline,
        incident_id,
        session_factory,
        False,
        close_sess,
    )

    return ApiResponse.created(
        data=response_data,
        message="Situation update posted successfully.",
    )


@router.get(
    "/{incident_id}/intelligence",
    response_model=ApiResponse[FieldIntelligenceResponse],
    summary="Get derived FieldIntelligence snapshot for an incident",
)
def get_incident_field_intelligence(
    incident_id: int,
    db: Session = Depends(get_db),
) -> ApiResponse[FieldIntelligenceResponse]:
    """Return the aggregated FieldIntelligence snapshot for an incident."""
    IncidentService.get_incident(db, incident_id)
    snap = FieldIntelligenceService.get_snapshot(db, incident_id)
    if snap is None:
        return ApiResponse.ok(
            data=FieldIntelligenceResponse(incident_id=incident_id),
            message="No field intelligence aggregated yet for this incident.",
        )
    return ApiResponse.ok(
        data=FieldIntelligenceResponse.model_validate(snap),
        message="Field intelligence snapshot retrieved.",
    )


@router.post(
    "/{incident_id}/updates/{update_id}/verify",
    response_model=ApiResponse[IncidentFeedbackResponse],
    summary="Verify or reject a field update (ADMIN/COMMANDER only)",
)
async def verify_incident_update(
    request: Request,
    incident_id: int,
    update_id: int,
    payload: UpdateVerificationRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(RequireRole(["ADMIN", "COMMANDER"])),
) -> ApiResponse[IncidentFeedbackResponse]:
    """Commander-only Human-in-the-Loop verification of a citizen/field update."""
    entry = IncidentService.verify_incident_update(
        db=db,
        incident_id=incident_id,
        update_id=update_id,
        target_status=payload.status,
        reviewer_id=current_user.id,
        notes=payload.notes,
    )
    session_factory, close_sess = _resolve_bg_session(request)
    background_tasks.add_task(
        run_field_intelligence_pipeline,
        incident_id,
        session_factory,
        entry.verification_status == "VERIFIED",
        close_sess,
    )
    return ApiResponse.ok(
        data=IncidentFeedbackResponse.model_validate(entry),
        message=f"Incident update #{update_id} marked as {entry.verification_status}.",
    )


@router.get(
    "/{incident_id}/escalations",
    response_model=ApiResponse[list[EscalationProposalResponse]],
    summary="List escalation proposals for an incident",
)
def list_incident_escalations(
    incident_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(RequireRole(["ADMIN", "COMMANDER", "DISPATCHER"])),
) -> ApiResponse[list[EscalationProposalResponse]]:
    """List pending and historical escalation proposals generated from field updates."""
    proposals = IncidentService.list_escalation_proposals(db, incident_id)
    return ApiResponse.ok(
        data=[EscalationProposalResponse.model_validate(p) for p in proposals],
        message=f"Retrieved {len(proposals)} escalation proposals.",
    )


@router.post(
    "/{incident_id}/escalations/{proposal_id}/resolve",
    response_model=ApiResponse[EscalationProposalResponse],
    summary="Approve or reject an escalation proposal (ADMIN/COMMANDER only)",
)
async def resolve_incident_escalation(
    request: Request,
    incident_id: int,
    proposal_id: int,
    payload: EscalationResolveRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(RequireRole(["ADMIN", "COMMANDER"])),
) -> ApiResponse[EscalationProposalResponse]:
    """
    Approve or reject a pending EscalationProposal.
    Only APPROVED proposals update official Incident fields and trigger AI recalculation.
    """
    proposal, incident = IncidentService.resolve_escalation_proposal(
        db=db,
        incident_id=incident_id,
        proposal_id=proposal_id,
        action=payload.action,
        reviewer_id=current_user.id,
        notes=payload.notes,
    )
    prop_dto = EscalationProposalResponse.model_validate(proposal)

    if proposal.status == "APPROVED":
        from app.modules.prediction.service import PredictionService

        PredictionService.invalidate_cache(incident_id)
        try:
            await ws_manager.broadcast_to_channel(
                channel="incidents",
                event_type="INCIDENT_UPDATED",
                data={
                    "id": incident.id,
                    "title": incident.title,
                    "severity": incident.severity,
                    "status": incident.status,
                    "estimated_affected_people": incident.estimated_affected_people,
                },
            )
        except Exception:
            pass

        session_factory, close_sess = _resolve_bg_session(request)
        from app.modules.ai.agents.incident_agent import schedule_debounced_agent_regeneration

        background_tasks.add_task(
            schedule_debounced_agent_regeneration,
            incident_id,
            session_factory or None,
            True,
            close_sess,
        )

    try:
        await ws_manager.broadcast_to_channel(
            channel="incidents",
            event_type="ESCALATION_RESOLVED",
            data=prop_dto.model_dump(mode="json"),
        )
        if proposal.status == "APPROVED":
            await ws_manager.broadcast_to_channel(
                channel="predictions",
                event_type="AI_RECALCULATED",
                data={"incident_id": incident_id, "reason": "escalation_approved"},
            )
    except Exception:
        pass

    return ApiResponse.ok(
        data=prop_dto,
        message=f"Escalation proposal #{proposal_id} {proposal.status.lower()}.",
    )


