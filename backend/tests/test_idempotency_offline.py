"""
Unit and Integration Tests for Scoped Idempotency & Offline Replay Support.
Validates:
- Idempotency key scoped by (user_id, http_method, path, request_body_hash)
- Key with mismatched request body returns 409 Conflict
- Different users cannot receive each other's cached responses (cross-user isolation)
- 24-hr TTL configuration (86400s)
- POST /api/v1/assignments idempotent replay
- PUT /api/v1/assignments/{id}/status idempotent replay with Idempotency-Key
- Mismatched body on PUT /api/v1/assignments/{id}/status triggers 409
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.cache.idempotency import IdempotencyManager, compute_body_hash, idempotency_manager
from app.modules.auth.models import User
from app.modules.incident.models import Incident
from app.modules.resource.models import RescueTeam, ResourceAssignment


@pytest.fixture(autouse=True)
def clear_idempotency():
    idempotency_manager.clear()
    yield
    idempotency_manager.clear()


class TestIdempotencyManagerUnit:
    def test_compute_body_hash_deterministic(self):
        b1 = {"a": 1, "b": [1, 2, 3]}
        b2 = {"b": [1, 2, 3], "a": 1}
        assert compute_body_hash(b1) == compute_body_hash(b2)
        assert compute_body_hash(None) == compute_body_hash("")

    def test_idempotency_scoping_and_replay(self):
        mgr = IdempotencyManager(default_ttl_seconds=86400)
        mgr.clear()

        # Store response for User 1 on POST /assignments
        mgr.store_scoped(
            key="idem-key-1",
            user_id=1,
            method="POST",
            path="/api/v1/assignments",
            response_data={"id": 42, "status": "ASSIGNED"},
            body={"team_id": 10, "incident_id": 5},
        )

        # 1. Matching request by same user -> returns cached response
        cached = mgr.check_and_get(
            key="idem-key-1",
            user_id=1,
            method="POST",
            path="/api/v1/assignments",
            body={"team_id": 10, "incident_id": 5},
        )
        assert cached == {"id": 42, "status": "ASSIGNED"}

        # 2. Same key but different request body -> raises 409 Conflict
        with pytest.raises(Exception) as excinfo:
            mgr.check_and_get(
                key="idem-key-1",
                user_id=1,
                method="POST",
                path="/api/v1/assignments",
                body={"team_id": 99, "incident_id": 5},  # Mismatched payload
            )
        assert excinfo.value.status_code == 409
        assert "different request payload" in str(excinfo.value.detail)

        # 3. Same key used by a DIFFERENT user -> isolated (returns None, cannot see User 1's data)
        diff_user_cached = mgr.check_and_get(
            key="idem-key-1",
            user_id=2,  # Different user
            method="POST",
            path="/api/v1/assignments",
            body={"team_id": 10, "incident_id": 5},
        )
        assert diff_user_cached is None

    def test_ttl_expiry_simulation(self):
        mgr = IdempotencyManager(default_ttl_seconds=1)
        mgr.clear()

        mgr.store_scoped(
            key="quick-key",
            user_id=1,
            method="PUT",
            path="/test",
            response_data={"done": True},
            body={"x": 1},
            ttl_seconds=1,
        )
        assert mgr.check_and_get("quick-key", user_id=1, method="PUT", path="/test", body={"x": 1}) == {"done": True}

        # Simulate time jump
        mgr._evict_expired(now=9999999999.0)
        assert mgr.check_and_get("quick-key", user_id=1, method="PUT", path="/test", body={"x": 1}) is None


class TestAssignmentsIdempotencyEndpoints:
    def test_post_assignment_idempotent_replay_and_mismatch(
        self, client: TestClient, db: Session, commander_headers: dict
    ):
        # Setup incident and rescue team
        inc = Incident(
            title="Fire for Idempotency Test",
            disaster_type="FIRE",
            severity="HIGH",
            status="ACTIVE",
            latitude=30.73,
            longitude=76.78,
            affected_radius_meters=500.0,
            reported_by=998,
        )
        team = RescueTeam(
            team_name="Alpha Squad Idem",
            vehicle_type="FIRE_TRUCK",
            status="AVAILABLE",
            latitude=30.74,
            longitude=76.79,
        )
        db.add_all([inc, team])
        db.commit()
        db.refresh(inc)
        db.refresh(team)

        headers = {**commander_headers, "Idempotency-Key": "test-uuid-post-001"}
        payload = {
            "incident_id": inc.id,
            "team_id": team.id,
            "notes": "Initial dispatch notes",
            "estimated_arrival_minutes": 10,
            "distance_km": 3.5,
        }

        # 1. First Dispatch -> 201 Created
        r1 = client.post("/api/v1/assignments", json=payload, headers=headers)
        assert r1.status_code == 201
        data1 = r1.json()["data"]
        assignment_id = data1["id"]

        # 2. Second Dispatch with exact same Idempotency-Key & payload -> 200 OK (Replay)
        r2 = client.post("/api/v1/assignments", json=payload, headers=headers)
        assert r2.status_code == 200
        data2 = r2.json()["data"]
        assert data2["id"] == assignment_id
        assert "previously dispatched" in r2.json()["message"]

        # 3. Third Dispatch with SAME key but DIFFERENT payload -> 409 Conflict
        mismatched_payload = {**payload, "notes": "Completely altered payload"}
        r3 = client.post("/api/v1/assignments", json=mismatched_payload, headers=headers)
        assert r3.status_code == 409
        assert "different request payload" in r3.json()["detail"]

    def test_put_assignment_status_idempotent_replay_and_mismatch(
        self, client: TestClient, db: Session, commander_headers: dict
    ):
        # Create an assignment directly
        inc = Incident(
            title="Status Test Incident",
            disaster_type="HAZMAT",
            severity="CRITICAL",
            status="ACTIVE",
            latitude=30.73,
            longitude=76.78,
            affected_radius_meters=300.0,
            reported_by=998,
        )
        team = RescueTeam(
            team_name="Bravo Squad Status",
            vehicle_type="HAZMAT_UNIT",
            status="DISPATCHED",
            latitude=30.74,
            longitude=76.79,
        )
        db.add_all([inc, team])
        db.commit()
        db.refresh(inc)
        db.refresh(team)

        assignment = ResourceAssignment(
            incident_id=inc.id,
            team_id=team.id,
            dispatched_by=998,
            status="DISPATCHED",
        )
        db.add(assignment)
        db.commit()
        db.refresh(assignment)

        headers = {**commander_headers, "Idempotency-Key": "test-uuid-put-status-001"}
        payload = {"status": "EN_ROUTE"}

        # 1. First status update -> 200 OK
        r1 = client.put(f"/api/v1/assignments/{assignment.id}/status", json=payload, headers=headers)
        assert r1.status_code == 200
        data1 = r1.json()["data"]
        assert data1["status"] == "EN_ROUTE"

        # 2. Replay with same Idempotency-Key -> 200 OK idempotent duplicate
        r2 = client.put(f"/api/v1/assignments/{assignment.id}/status", json=payload, headers=headers)
        assert r2.status_code == 200
        assert r2.json()["data"]["status"] == "EN_ROUTE"
        assert "previously updated" in r2.json()["message"]

        # 3. Same key with different status payload -> 409 Conflict
        r3 = client.put(
            f"/api/v1/assignments/{assignment.id}/status",
            json={"status": "ON_SCENE"},
            headers=headers,
        )
        assert r3.status_code == 409
        assert "different request payload" in r3.json()["detail"]
