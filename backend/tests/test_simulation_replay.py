"""
Tests for 5.1 Replay Timeline Scrubber (Flight Recorder).

Validates:
1. Ring buffer bounded capacity (deque with maxlen eviction).
2. Approximate memory usage accounting without changing snapshot shape.
3. Summary stats per tick (safe, endangered, injured, damaged buildings, active incidents).
4. Named checkpoints saving and listing.
5. Out-of-range historical tick returns 404 with clear message.
6. API endpoints for replay history, seek, checkpoints, and stats.
"""

import pytest
from fastapi.testclient import TestClient

from app.modules.simulation.engine import engine
from app.modules.simulation.replay import (
    APPROX_BYTES_PER_SNAPSHOT,
    ReplaySnapshot,
    SimulationReplayManager,
    replay_manager,
)


class TestReplayManagerUnit:
    def test_ring_buffer_eviction_and_cap(self):
        """Verify that ring buffer strictly caps memory by evicting oldest snapshots."""
        manager = SimulationReplayManager(max_snapshots=10)
        assert manager.max_snapshots == 10

        city_snapshot = engine.get_snapshot()

        # Record 15 snapshots
        for tick in range(1, 16):
            manager.record_tick_snapshot(tick=tick, city_state=city_snapshot)

        # Buffer must have exactly 10 snapshots
        assert len(manager._history) == 10
        stats = manager.get_memory_stats()
        assert stats["current_snapshots"] == 10
        assert stats["max_snapshots"] == 10
        assert stats["oldest_tick"] == 6  # Ticks 1..5 were evicted
        assert stats["newest_tick"] == 15

        # Seeking evicted tick returns None
        assert manager.get_snapshot_by_tick(3) is None
        # Seeking retained tick returns valid snapshot
        s10 = manager.get_snapshot_by_tick(10)
        assert s10 is not None
        assert s10.tick == 10

    def test_memory_stats_reporting(self):
        """Verify memory calculation reflects snapshot count accurately."""
        manager = SimulationReplayManager(max_snapshots=200)
        city_snapshot = engine.get_snapshot()

        manager.record_tick_snapshot(tick=1, city_state=city_snapshot)
        manager.record_tick_snapshot(tick=2, city_state=city_snapshot)

        stats = manager.get_memory_stats()
        assert stats["current_snapshots"] == 2
        assert stats["bytes_per_snapshot_approx"] == APPROX_BYTES_PER_SNAPSHOT
        assert stats["total_memory_bytes_approx"] == 2 * APPROX_BYTES_PER_SNAPSHOT
        assert "total_memory_mb" in stats

    def test_tick_summary_additive_fields(self):
        """Verify additive summary fields exist and capture state counts correctly."""
        manager = SimulationReplayManager(max_snapshots=50)
        city_snapshot = engine.get_snapshot()

        snapshot = manager.record_tick_snapshot(tick=42, city_state=city_snapshot)
        assert snapshot.tick == 42
        assert snapshot.safe_citizens == city_snapshot.safe_citizens
        assert snapshot.endangered_citizens == city_snapshot.endangered_citizens
        assert snapshot.injured_citizens == city_snapshot.injured_citizens
        assert snapshot.active_incidents == city_snapshot.active_disasters_count
        assert snapshot.damaged_buildings >= 0
        assert snapshot.summary is not None
        assert "safe_citizens" in snapshot.summary
        assert "damaged_buildings" in snapshot.summary
        assert "active_incidents" in snapshot.summary

    def test_named_checkpoints(self):
        """Verify named checkpoint creation and lookup."""
        manager = SimulationReplayManager(max_snapshots=50)
        city_snapshot = engine.get_snapshot()

        snap = manager.record_tick_snapshot(tick=5, city_state=city_snapshot)
        manager.create_named_checkpoint("baseline_initial", snap)

        assert manager.get_checkpoint("baseline_initial") is not None
        assert manager.get_checkpoint("baseline_initial").tick == 5
        assert manager.get_checkpoint("nonexistent") is None

        checkpoints = manager.list_named_checkpoints()
        assert len(checkpoints) == 1
        assert checkpoints[0]["name"] == "baseline_initial"
        assert checkpoints[0]["tick"] == 5


class TestReplayApiEndpoints:
    def test_replay_history_and_additive_fields(self, client: TestClient, admin_headers: dict):
        """Ensure /api/v1/simulation/replay/history returns new summary fields."""
        # Advance simulation to create history
        client.post("/api/v1/simulation/action", json={"action": "tick"}, headers=admin_headers)

        res = client.get("/api/v1/simulation/replay/history?limit=10", headers=admin_headers)
        assert res.status_code == 200
        payload = res.json()
        assert payload["success"] is True
        data = payload["data"]
        assert isinstance(data, list)
        assert len(data) >= 1

        entry = data[0]
        assert "tick" in entry
        assert "timestamp" in entry
        assert "safe_citizens" in entry
        assert "endangered_citizens" in entry
        assert "injured_citizens" in entry
        assert "damaged_buildings" in entry
        assert "active_incidents" in entry
        assert "summary" in entry
        # state_snapshot must be excluded from history to keep it lightweight
        assert "state_snapshot" not in entry

    def test_seek_valid_and_out_of_range_tick(self, client: TestClient, admin_headers: dict):
        """Ensure /api/v1/simulation/replay/tick/{target_tick} returns 200 for valid tick and 404 for out-of-range."""
        client.post("/api/v1/simulation/action", json={"action": "tick"}, headers=admin_headers)

        res_hist = client.get("/api/v1/simulation/replay/history?limit=1", headers=admin_headers)
        valid_tick = res_hist.json()["data"][0]["tick"]

        # Valid tick -> 200 OK
        res_valid = client.get(f"/api/v1/simulation/replay/tick/{valid_tick}", headers=admin_headers)
        assert res_valid.status_code == 200
        snapshot_data = res_valid.json()["data"]
        assert snapshot_data["tick"] == valid_tick
        assert "state_snapshot" in snapshot_data
        assert snapshot_data["state_snapshot"] is not None

        # Out-of-range tick -> 404 NOT FOUND with clear error message
        res_invalid = client.get("/api/v1/simulation/replay/tick/999999", headers=admin_headers)
        assert res_invalid.status_code == 404
        assert "No replay snapshot found for tick 999999" in res_invalid.text

    def test_named_checkpoint_lifecycle(self, client: TestClient, admin_headers: dict):
        """Ensure checkpoints can be created and listed via API."""
        create_res = client.post(
            "/api/v1/simulation/replay/checkpoint",
            json={"name": "flood_initial_breach"},
            headers=admin_headers,
        )
        assert create_res.status_code == 201
        assert create_res.json()["data"]["name"] == "flood_initial_breach"

        list_res = client.get("/api/v1/simulation/replay/checkpoints", headers=admin_headers)
        assert list_res.status_code == 200
        checkpoints = list_res.json()["data"]
        assert any(cp["name"] == "flood_initial_breach" for cp in checkpoints)

    def test_replay_stats_endpoint(self, client: TestClient, admin_headers: dict):
        """Ensure /api/v1/simulation/replay/stats returns memory and ring buffer status."""
        res = client.get("/api/v1/simulation/replay/stats", headers=admin_headers)
        assert res.status_code == 200
        stats = res.json()["data"]
        assert "current_snapshots" in stats
        assert "max_snapshots" in stats
        assert stats["max_snapshots"] == 200
        assert "bytes_per_snapshot_approx" in stats
        assert "total_memory_mb" in stats

    @pytest.mark.parametrize(
        "role_header_fixture",
        ["citizen_headers", "responder_headers", "dispatcher_headers"],
    )
    def test_replay_endpoints_forbidden_for_non_commander_admin(
        self, client: TestClient, request: pytest.FixtureRequest, role_header_fixture: str
    ):
        """Assert that CITIZEN, RESPONDER, and DISPATCHER receive 403 on all replay endpoints."""
        headers = request.getfixturevalue(role_header_fixture)

        # 1. /replay/history -> 403
        r_hist = client.get("/api/v1/simulation/replay/history", headers=headers)
        assert r_hist.status_code == 403

        # 2. /replay/tick/1 -> 403
        r_tick = client.get("/api/v1/simulation/replay/tick/1", headers=headers)
        assert r_tick.status_code == 403

        # 3. /replay/checkpoints -> 403
        r_cps = client.get("/api/v1/simulation/replay/checkpoints", headers=headers)
        assert r_cps.status_code == 403

        # 4. /replay/stats -> 403
        r_stats = client.get("/api/v1/simulation/replay/stats", headers=headers)
        assert r_stats.status_code == 403

        # 5. /replay/checkpoint POST -> 403
        r_create = client.post("/api/v1/simulation/replay/checkpoint", json={"name": "test"}, headers=headers)
        assert r_create.status_code == 403

    def test_replay_endpoints_allowed_for_commander(self, client: TestClient, commander_headers: dict):
        """Assert that COMMANDER role is authorized for replay endpoints."""
        res_hist = client.get("/api/v1/simulation/replay/history", headers=commander_headers)
        assert res_hist.status_code == 200

        res_cps = client.get("/api/v1/simulation/replay/checkpoints", headers=commander_headers)
        assert res_cps.status_code == 200

        res_stats = client.get("/api/v1/simulation/replay/stats", headers=commander_headers)
        assert res_stats.status_code == 200

    def test_replay_timestamps_strictly_increasing(self):
        """Verify that replay snapshot timestamps strictly increase monotonically across ticks."""
        from datetime import datetime
        manager = SimulationReplayManager(max_snapshots=20)
        city_snapshot = engine.get_snapshot()

        for tick in range(1, 11):
            manager.record_tick_snapshot(tick=tick, city_state=city_snapshot)

        # In chronological order (ticks 1..10)
        snapshots = sorted(list(manager._history), key=lambda s: s.tick)
        assert len(snapshots) == 10

        for i in range(len(snapshots) - 1):
            t_curr = datetime.fromisoformat(snapshots[i].timestamp)
            t_next = datetime.fromisoformat(snapshots[i + 1].timestamp)
            assert t_curr < t_next, f"Timestamp not strictly increasing between tick {snapshots[i].tick} and {snapshots[i+1].tick}"
