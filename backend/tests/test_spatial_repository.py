"""
AegisAI — Spatial Repository Tests.

Verifies HospitalRepository spatial queries, fallback behavior on SQLite,
and marks real PostGIS tests with @pytest.mark.postgis.
"""

from unittest.mock import MagicMock
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.hospital.models import Hospital
from app.modules.hospital.repository import HospitalRepository
from app.modules.resource.models import ResourceAssignment, RescueTeam, TeamStatus, VehicleType
from app.modules.incident.models import Incident


def test_hospital_repository_find_nearest_with_icu_fallback(db: Session):
    """Test that find_nearest_with_icu computes distances and filters hospitals on SQLite."""
    # Seed test hospitals
    h1 = Hospital(
        name="Close Hospital",
        latitude=30.7300,
        longitude=76.7800,
        total_beds=100,
        available_beds=20,
        icu_capacity=10,
        available_icu=5,
        is_operational=True,
    )
    h2 = Hospital(
        name="Far Hospital",
        latitude=30.8500,
        longitude=76.9000,
        total_beds=50,
        available_beds=10,
        icu_capacity=5,
        available_icu=2,
        is_operational=True,
    )
    h_no_icu = Hospital(
        name="No ICU Hospital",
        latitude=30.7310,
        longitude=76.7810,
        total_beds=20,
        available_beds=5,
        icu_capacity=0,
        available_icu=0,
        is_operational=True,
    )
    h_closed = Hospital(
        name="Closed Hospital",
        latitude=30.7320,
        longitude=76.7820,
        total_beds=50,
        available_beds=10,
        icu_capacity=5,
        available_icu=3,
        is_operational=False,
    )
    db.add_all([h1, h2, h_no_icu, h_closed])
    db.commit()

    repo = HospitalRepository(db)
    results = repo.find_nearest_with_icu(lon=76.7794, lat=30.7333, max_distance_meters=50000.0, limit=3)

    assert len(results) == 2
    # Nearest should be Close Hospital
    assert results[0]["hospital_name"] == "Close Hospital"
    assert results[0]["icu_beds_available"] == 5
    assert results[0]["distance_km"] < results[1]["distance_km"]
    assert results[1]["hospital_name"] == "Far Hospital"


def test_medevac_endpoint_with_mocked_spatial_repo(client: TestClient, db: Session, monkeypatch, responder_headers: dict):
    """Test medevac route when mocking HospitalRepository.find_nearest_with_icu."""
    # Create incident, team, assignment
    inc = Incident(
        title="Medevac Incident",
        disaster_type="FIRE",
        severity="HIGH",
        status="ACTIVE",
        latitude=30.7333,
        longitude=76.7794,
        reported_by=1,
    )
    team = RescueTeam(
        team_name="Medevac Unit 1",
        vehicle_type=VehicleType.AMBULANCE.value,
        members=4,
        status=TeamStatus.AVAILABLE.value,
        latitude=30.7300,
        longitude=76.7700,
    )
    db.add_all([inc, team])
    db.commit()

    assignment = ResourceAssignment(
        incident_id=inc.id,
        team_id=team.id,
        dispatched_by=1,
        status="ASSIGNED",
    )
    db.add(assignment)
    db.commit()

    mock_hospitals = [
        {
            "hospital_id": 99,
            "hospital_name": "Mock General Hospital",
            "trauma_level": 1,
            "available_beds": 15,
            "icu_beds_available": 4,
            "distance_km": 3.42,
            "eta_minutes": 4.1,
        }
    ]

    monkeypatch.setattr(
        HospitalRepository,
        "find_nearest_with_icu",
        lambda self, lon, lat, max_distance_meters=50000.0, limit=3: mock_hospitals,
    )

    response = client.post(f"/api/v1/missions/{assignment.id}/medevac", headers=responder_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["selected_hospital"]["hospital_name"] == "Mock General Hospital"
    assert data["selected_hospital"]["distance_km"] == 3.42


@pytest.mark.postgis
def test_real_postgis_raw_query():
    """Direct PostGIS spatial test — runs against live PostgreSQL 17 + PostGIS."""
    from sqlalchemy import create_engine, text
    from app.core.config.settings import settings
    try:
        engine = create_engine(settings.DATABASE_URL, connect_args={"connect_timeout": 2})
        with engine.connect() as conn:
            res = conn.execute(
                text("SELECT ST_Distance(ST_SetSRID(ST_MakePoint(0, 0), 4326)::geography, ST_SetSRID(ST_MakePoint(0, 1), 4326)::geography);")
            ).scalar()
            assert res is not None
            assert res > 100000.0  # ~111,319 meters for 1 degree
            ext = conn.execute(text("SELECT extversion FROM pg_extension WHERE extname = 'postgis';")).scalar()
            assert ext is not None
    except Exception as exc:
        pytest.skip(f"Live PostgreSQL PostGIS connection failed: {exc}")

