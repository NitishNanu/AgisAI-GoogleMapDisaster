"""
Tests for ICS-Style Incident Action Plan & Briefing PDF Generation (Feature 5.3):
- GET /api/v1/incidents/{id}/report.pdf endpoint
- Role-based authorization guards (ADMIN, COMMANDER, DISPATCHER only; 401/403 for others)
- Extraction of ICS-201 and ICS-204 sections using pypdf
- Validation of real DB data (title, coordinates, assigned rescue teams, audit hash)
"""

import io
import uuid

import pytest
pypdf = pytest.importorskip("pypdf")
from pypdf import PdfReader
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.audit.service import AuditService
from app.modules.incident.models import DisasterType, Incident, IncidentStatus, SeverityLevel
from app.modules.resource.models import RescueTeam, ResourceAssignment, TeamStatus, VehicleType


def test_export_incident_ics_pdf_end_to_end(
    client: TestClient, db: Session, commander_headers: dict
):
    # 1. Setup Incident
    inc_title = f"Test ICS Chemical Tank Fire {uuid.uuid4().hex[:6]}"
    incident = Incident(
        title=inc_title,
        disaster_type=DisasterType.HAZMAT,
        severity=SeverityLevel.CRITICAL,
        status=IncidentStatus.ACTIVE,
        latitude=30.7399,
        longitude=76.7830,
        affected_radius_meters=1200.0,
        estimated_casualties=14,
        critical_patients=4,
        reported_by=1,
    )
    db.add(incident)
    db.commit()
    db.refresh(incident)

    # 2. Setup Tactical Rescue Team & Operational Assignment (ICS-204)
    team_name = f"Alpha Hazmat Unit {uuid.uuid4().hex[:4]}"
    team = RescueTeam(
        team_name=team_name,
        vehicle_type=VehicleType.HAZMAT_UNIT,
        members=6,
        status=TeamStatus.DISPATCHED,
        latitude=30.7300,
        longitude=76.7700,
    )
    db.add(team)
    db.commit()
    db.refresh(team)

    assignment = ResourceAssignment(
        incident_id=incident.id,
        team_id=team.id,
        dispatched_by=1,
        status="EN_ROUTE",
        estimated_arrival_minutes=8.5,
        distance_km=3.2,
        notes="Urgent containment perimeter setup",
    )
    db.add(assignment)
    db.commit()
    db.refresh(assignment)

    # 3. Create Audit Trail Entry
    AuditService.log(
        db=db,
        action="INCIDENT_CRITICAL_DISPATCH",
        entity_type="incidents",
        entity_id=incident.id,
        user_id=1,
        details={"incident_id": incident.id, "team_id": team.id},
    )

    # 4. Request ICS PDF Report
    res = client.get(
        f"/api/v1/incidents/{incident.id}/report.pdf",
        headers=commander_headers,
    )
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/pdf"
    assert f"incident_{incident.id}_ics_report.pdf" in res.headers["content-disposition"]

    pdf_bytes = res.content
    assert len(pdf_bytes) > 1000

    # 5. Extract text using pypdf to verify real values and ICS structure
    reader = PdfReader(io.BytesIO(pdf_bytes))
    assert len(reader.pages) >= 1

    extracted_text = ""
    for page in reader.pages:
        extracted_text += page.extract_text() + "\n"

    # Verify ICS-201 Section Headers and real values
    normalized_text = " ".join(extracted_text.split())
    assert "INCIDENT BRIEFING & ACTION PLAN" in normalized_text
    assert "ICS 201" in normalized_text or "ICS-201" in normalized_text
    assert inc_title in normalized_text
    assert "CRITICAL" in normalized_text
    assert "30.7399" in normalized_text
    assert "76.7830" in normalized_text

    # Verify ICS-204 Operational Assignment Section and real assigned team
    assert "OPERATIONAL ASSIGNMENT LIST" in normalized_text
    assert "ICS-204" in normalized_text or "ICS 204" in normalized_text
    assert team_name in normalized_text
    assert "HAZMAT_UNIT" in normalized_text or "HAZMAT" in normalized_text
    assert "EN_ROUTE" in normalized_text

    # Verify Cryptographic Audit Section
    assert "CRYPTOGRAPHIC AUDIT LOG & CHAIN OF CUSTODY" in normalized_text
    assert "VERIFIED INTACT" in normalized_text


def test_export_incident_ics_pdf_role_guards(
    client: TestClient, db: Session, citizen_token: str, commander_headers: dict
):
    incident = Incident(
        title="Role Guard Incident",
        disaster_type=DisasterType.FIRE,
        severity=SeverityLevel.MEDIUM,
        status=IncidentStatus.ACTIVE,
        latitude=30.73,
        longitude=76.78,
        reported_by=1,
    )
    db.add(incident)
    db.commit()
    db.refresh(incident)

    # 1. Unauthenticated -> 401
    res_unauth = client.get(f"/api/v1/incidents/{incident.id}/report.pdf")
    assert res_unauth.status_code == 401

    # 2. CITIZEN role -> 403 Forbidden
    res_citizen = client.get(
        f"/api/v1/incidents/{incident.id}/report.pdf",
        headers={"Authorization": f"Bearer {citizen_token}"},
    )
    assert res_citizen.status_code == 403

    # 3. COMMANDER role -> 200 OK
    res_commander = client.get(
        f"/api/v1/incidents/{incident.id}/report.pdf",
        headers=commander_headers,
    )
    assert res_commander.status_code == 200


def test_export_incident_ics_pdf_not_found(client: TestClient, commander_headers: dict):
    res = client.get(
        "/api/v1/incidents/999999/report.pdf",
        headers=commander_headers,
    )
    assert res.status_code == 404


def test_pdf_report_incident_with_no_assignments_renders(
    client: TestClient, db: Session, commander_headers: dict
):
    """Incident with 0 assigned units renders cleanly with placeholder ICS-204 text."""
    incident = Incident(
        title="Unassigned Wildfire Outpost",
        disaster_type=DisasterType.FIRE,
        severity=SeverityLevel.LOW,
        status=IncidentStatus.ACTIVE,
        latitude=30.7100,
        longitude=76.7500,
        reported_by=1,
    )
    db.add(incident)
    db.commit()

    res = client.get(
        f"/api/v1/incidents/{incident.id}/report.pdf",
        headers=commander_headers,
    )
    assert res.status_code == 200
    reader = PdfReader(io.BytesIO(res.content))
    extracted = " ".join([page.extract_text() for page in reader.pages])
    normalized = " ".join(extracted.split())

    assert "No active tactical units assigned" in normalized
    assert "Standing by for AI Decision" in normalized
    assert "Commander Dispatch" in normalized


def test_pdf_report_special_characters_and_long_text_renders_without_crash(db: Session):
    """Special characters (& < > " ' é ñ ₹) and long text must be XML-escaped and render cleanly."""
    from app.modules.incident.pdf_report import generate_incident_ics_pdf

    special_title = "Fire at Plaza & Market <Sector 17> 'High-Rise' \"Tower B\" — Café & Rupee ₹100k Stock"
    long_notes = "Extremely critical situation: " + ("Perimeter breach reported by sector command; " * 8)

    incident = Incident(
        id=888,
        title=special_title,
        disaster_type=DisasterType.FIRE,
        severity=SeverityLevel.HIGH,
        status=IncidentStatus.ACTIVE,
        latitude=30.7399,
        longitude=76.7830,
        affected_radius_meters=900.0,
        estimated_casualties=5,
        critical_patients=1,
        reported_by=1,
    )

    fake_team = RescueTeam(
        id=77,
        team_name="Squad Alpha & Bravo <Hazard Special>",
        vehicle_type=VehicleType.HAZMAT_UNIT,
        status=TeamStatus.DISPATCHED,
    )
    assignment = ResourceAssignment(
        id=12,
        incident_id=888,
        team_id=77,
        team=fake_team,
        status="EN_ROUTE",
        estimated_arrival_minutes=4.2,
        distance_km=1.8,
        notes=long_notes,
    )

    pdf_bytes = generate_incident_ics_pdf(incident=incident, assignments=[assignment])
    assert len(pdf_bytes) > 1000

    reader = PdfReader(io.BytesIO(pdf_bytes))
    extracted = " ".join([page.extract_text() for page in reader.pages])
    assert "Plaza & Market" in extracted
    assert "High-Rise" in extracted


def test_pdf_report_missing_data_prints_not_available(db: Session):
    """Missing fields should render as 'not available' without unhandled None errors."""
    from app.modules.incident.pdf_report import generate_incident_ics_pdf

    sparse_incident = Incident(
        id=999,
        title=None,
        disaster_type=None,
        severity=None,
        status=None,
        latitude=None,
        longitude=None,
        affected_radius_meters=None,
        reported_by=1,
    )

    pdf_bytes = generate_incident_ics_pdf(incident=sparse_incident, assignments=[])
    reader = PdfReader(io.BytesIO(pdf_bytes))
    extracted = " ".join([page.extract_text() for page in reader.pages])

    assert "not available" in extracted


def test_pdf_report_audit_entry_written_and_measured_latency(
    client: TestClient, db: Session, commander_headers: dict
):
    """Verifies AuditService logs INCIDENT_REPORT_EXPORTED and measures generation latency."""
    import time
    from app.modules.audit.models import AuditLog

    incident = Incident(
        title="Audit Stamp Verification Incident",
        disaster_type=DisasterType.HAZMAT,
        severity=SeverityLevel.MEDIUM,
        status=IncidentStatus.ACTIVE,
        latitude=30.74,
        longitude=76.78,
        reported_by=1,
    )
    db.add(incident)
    db.commit()

    start_time = time.perf_counter()
    res = client.get(
        f"/api/v1/incidents/{incident.id}/report.pdf",
        headers=commander_headers,
    )
    elapsed_ms = (time.perf_counter() - start_time) * 1000.0
    assert res.status_code == 200

    # Generation latency assert: must be fast (< 250ms)
    assert elapsed_ms < 250.0, f"PDF export took too long: {elapsed_ms:.1f}ms"

    # Verify audit log entry
    audit_entry = (
        db.query(AuditLog)
        .filter(AuditLog.action == "INCIDENT_REPORT_EXPORTED", AuditLog.entity_id == str(incident.id))
        .first()
    )
    assert audit_entry is not None
    assert audit_entry.details.get("report_type") == "ICS-201-204-PDF"
    assert audit_entry.entry_hash is not None

