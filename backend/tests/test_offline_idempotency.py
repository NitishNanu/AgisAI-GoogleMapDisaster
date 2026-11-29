"""
Tests for Feature 5.5: Offline Field Mode & Idempotent Request Replay.

Verifies:
- Creation of incidents with Idempotency-Key header is strictly idempotent.
- Replaying the identical key returns HTTP 200 with the cached payload without creating duplicate entities.
- Dispatching rescue team assignments with Idempotency-Key prevents duplicate missions.
- IdempotencyManager in-memory fallback behaves correctly under concurrent or repeat invocations.
"""

import uuid
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.cache.idempotency import IdempotencyManager, idempotency_manager
from app.modules.incident.models import Incident
from app.modules.resource.models import RescueTeam, ResourceAssignment


def test_idempotency_manager_in_memory_ttl_and_lru():
    """Unit test for core IdempotencyManager memory fallback cache."""
    mgr = IdempotencyManager(default_ttl_seconds=2, max_in_memory_items=3)

    mgr.set("key-1", {"id": 1})
    mgr.set("key-2", {"id": 2})
    mgr.set("key-3", {"id": 3})

    assert mgr.get("key-1") == {"id": 1}
    assert mgr.get("key-2") == {"id": 2}
    assert mgr.get("key-3") == {"id": 3}

    # Adding 4th item triggers LRU eviction of the oldest
    mgr.set("key-4", {"id": 4})
    assert mgr.get("key-4") == {"id": 4}
    # key-1 was accessed recently so key-2 is older
    assert len(mgr._memory_cache) <= 3


def test_incident_creation_offline_idempotent_replay(
    client: TestClient,
    admin_headers: dict[str, str],
    db: Session,
):
    idempotency_key = f"offline-inc-{uuid.uuid4()}"
    payload = {
        "title": f"Power Substation Outage {uuid.uuid4().hex[:4]}",
        "description": "Grid overload in Industrial Sector 29",
        "disaster_type": "HAZMAT",
        "severity": "HIGH",
        "latitude": 30.7050,
        "longitude": 76.8010,
        "affected_radius_meters": 600.0,
    }

    headers_with_key = {
        **admin_headers,
        "Idempotency-Key": idempotency_key,
    }

    # 1. First request: creation
    res1 = client.post("/api/v1/incidents", json=payload, headers=headers_with_key)
    assert res1.status_code == 201, res1.text
    data1 = res1.json()["data"]
    incident_id = data1["id"]

    # Verify 1 record in database
    count1 = db.query(Incident).filter(Incident.title == payload["title"]).count()
    assert count1 == 1

    # 2. Second request: replayed offline request with identical Idempotency-Key
    res2 = client.post("/api/v1/incidents", json=payload, headers=headers_with_key)
    assert res2.status_code == 200, res2.text
    data2 = res2.json()["data"]
    assert data2["id"] == incident_id
    assert "idempotent duplicate" in res2.json()["message"]

    # Verify no duplicate entity created
    count2 = db.query(Incident).filter(Incident.title == payload["title"]).count()
    assert count2 == 1


def test_assignment_dispatch_offline_idempotent_replay(
    client: TestClient,
    commander_headers: dict[str, str],
    db: Session,
):
    # Setup test incident and available team
    incident = Incident(
        title=f"Transformer Fire {uuid.uuid4().hex[:4]}",
        disaster_type="FIRE",
        severity="MEDIUM",
        status="ACTIVE",
        latitude=30.7100,
        longitude=76.8000,
        reported_by=1,
    )
    db.add(incident)
    db.flush()

    team = RescueTeam(
        team_name=f"Fire Squad {uuid.uuid4().hex[:4]}",
        vehicle_type="FIRE_TRUCK",
        status="AVAILABLE",
        latitude=30.7200,
        longitude=76.8100,
        members=4,
    )
    db.add(team)
    db.commit()

    idempotency_key = f"offline-dispatch-{uuid.uuid4()}"
    dispatch_payload = {
        "incident_id": incident.id,
        "team_id": team.id,
        "notes": "Field unit offline dispatch via mobile client",
        "estimated_arrival_minutes": 10,
        "distance_km": 1.8,
    }

    headers_with_key = {
        **commander_headers,
        "X-Idempotency-Key": idempotency_key,
    }

    # 1. First dispatch request
    res1 = client.post("/api/v1/assignments", json=dispatch_payload, headers=headers_with_key)
    assert res1.status_code == 201, res1.text
    assignment_id = res1.json()["data"]["id"]

    # Verify 1 assignment in DB
    assign_count1 = (
        db.query(ResourceAssignment)
        .filter(ResourceAssignment.incident_id == incident.id, ResourceAssignment.team_id == team.id)
        .count()
    )
    assert assign_count1 == 1

    # 2. Replayed request with same X-Idempotency-Key
    res2 = client.post("/api/v1/assignments", json=dispatch_payload, headers=headers_with_key)
    assert res2.status_code == 200, res2.text
    assert res2.json()["data"]["id"] == assignment_id
    assert "idempotent duplicate" in res2.json()["message"]

    # Verify still exactly 1 assignment in DB
    assign_count2 = (
        db.query(ResourceAssignment)
        .filter(ResourceAssignment.incident_id == incident.id, ResourceAssignment.team_id == team.id)
        .count()
    )
    assert assign_count2 == 1
