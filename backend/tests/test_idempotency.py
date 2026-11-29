"""
AegisAI — Idempotency Cache Test Suite (F-09).

Tests:
- IdempotencyManager in-memory fallback duplicate detection
- IdempotencyManager TTL expiration eviction
- IdempotencyManager bounded capacity constraint (never exceeds cap)
- API endpoint duplicate dispatch handling with X-Idempotency-Key
"""

import time
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.cache.idempotency import IdempotencyManager, idempotency_manager
from app.modules.incident.models import Incident
from app.modules.resource.models import RescueTeam


class TestIdempotencyUnit:
    def test_duplicate_key_returns_cached_response(self):
        manager = IdempotencyManager(default_ttl_seconds=300, max_in_memory_items=10)
        manager.set("key-1", {"id": 101, "status": "DISPATCHED"})

        result = manager.get("key-1")
        assert result is not None
        assert result["id"] == 101
        assert result["status"] == "DISPATCHED"

    def test_expired_key_returns_none(self):
        manager = IdempotencyManager(default_ttl_seconds=1, max_in_memory_items=10)
        # Store with 0.1s TTL
        manager.set("exp-key", {"value": "transient"}, ttl_seconds=0.1)

        # Immediate retrieval works
        assert manager.get("exp-key") is not None

        # Sleep past TTL
        time.sleep(0.15)
        # Must return None after expiry
        assert manager.get("exp-key") is None

    def test_in_memory_cache_never_exceeds_cap(self):
        cap = 5
        manager = IdempotencyManager(default_ttl_seconds=300, max_in_memory_items=cap)

        # Insert 15 items into a cache capped at 5
        for i in range(15):
            manager.set(f"item-{i}", {"index": i})
            assert len(manager._memory_cache) <= cap

        assert len(manager._memory_cache) == cap
        # The oldest items (0-9) should have been evicted, newest (10-14) retained
        assert manager.get("item-0") is None
        assert manager.get("item-14") is not None


class TestIdempotencyAPI:
    def test_dispatch_duplicate_idempotency_key(
        self, client: TestClient, db: Session, commander_headers: dict
    ):
        # Clear idempotency manager cache
        idempotency_manager.clear()

        # Seed disaster and team
        disaster = Incident(
            title="Idempotency Disaster",
            disaster_type="FIRE",
            severity="HIGH",
            status="ACTIVE",
            latitude=30.73,
            longitude=76.78,
            reported_by=999,
        )
        team = RescueTeam(
            team_name="Idempotency Rescue Unit",
            vehicle_type="FIRE_TRUCK",
            members=6,
            status="AVAILABLE",
            latitude=30.72,
            longitude=76.77,
        )
        db.add_all([disaster, team])
        db.commit()

        idempotency_headers = dict(commander_headers)
        idempotency_headers["X-Idempotency-Key"] = f"idem-key-{disaster.id}-{team.id}"

        payload = {
            "incident_id": disaster.id,
            "team_id": team.id,
            "notes": "First attempt at dispatch",
            "estimated_arrival_minutes": 8.0,
            "distance_km": 3.2,
        }

        # 1. First request -> 201 Created
        res1 = client.post("/api/v1/assignments", json=payload, headers=idempotency_headers)
        assert res1.status_code == 201
        data1 = res1.json()
        assert data1["success"] is True
        assignment_id_1 = data1["data"]["id"]

        # 2. Duplicate request with identical X-Idempotency-Key -> 200 OK returning cached assignment
        res2 = client.post("/api/v1/assignments", json=payload, headers=idempotency_headers)
        assert res2.status_code == 200
        data2 = res2.json()
        assert data2["success"] is True
        assert "previously dispatched" in data2["message"].lower() or "idempotent" in data2["message"].lower()
        assignment_id_2 = data2["data"]["id"]

        # Assignment IDs must be identical (not a duplicate assignment created in DB)
        assert assignment_id_1 == assignment_id_2
