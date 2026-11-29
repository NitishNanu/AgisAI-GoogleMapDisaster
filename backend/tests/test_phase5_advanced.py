import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.hospital.models import Hospital
from app.modules.incident.models import Incident


class TestWebSocketStream:
    def test_websocket_connection_and_ping(self, client: TestClient, commander_token: str):
        with client.websocket_connect(f"/ws/v1/stream?client_id=test-client-1&token={commander_token}") as ws:
            init_msg = ws.receive_json()
            assert init_msg["event"] == "connection_established"
            assert init_msg["client_id"] == "test-client-1"

            # Send ping
            ws.send_json({"action": "ping", "timestamp": "2026-08-26T21:00:00Z"})
            pong_msg = ws.receive_json()
            assert pong_msg["event"] == "pong"

            # Subscribe to simulation channel
            ws.send_json({"action": "subscribe", "channel": "simulation"})
            sub_msg = ws.receive_json()
            assert sub_msg["event"] == "subscription_confirmed"
            assert sub_msg["channel"] == "simulation"

    def test_websocket_rejects_unauthenticated(self, client: TestClient):
        with pytest.raises(Exception):
            with client.websocket_connect("/ws/v1/stream?client_id=unauth-client"):
                pass

    def test_websocket_rejects_expired_token(self, client: TestClient):
        from datetime import timedelta
        from app.core.security.jwt import _create_token
        expired = _create_token("999", timedelta(minutes=-10), token_type="access", extra_claims={"role": "CITIZEN"})
        with pytest.raises(Exception):
            with client.websocket_connect(f"/ws/v1/stream?client_id=expired-client&token={expired}"):
                pass

    def test_websocket_rejects_invalid_message_token(self, client: TestClient, citizen_token: str):
        with client.websocket_connect(f"/ws/v1/stream?client_id=test-client-invalid-token&token={citizen_token}") as ws:
            init_msg = ws.receive_json()
            assert init_msg["event"] == "connection_established"
            ws.send_json({"action": "ping", "token": "invalid_tampered_token_gibberish"})
            msg = ws.receive_json()
            assert msg["event"] == "error"
            assert "Invalid token" in msg["message"]


class TestWhatIfAnalysisEngine:
    def test_what_if_comparison_api(self, client: TestClient, commander_headers: dict):
        payload = {
            "name": "Dynamic AI Evacuation Plan",
            "strategy": "AI_DYNAMIC_EVACUATION",
            "ticks": 10,
            "seed": 100,
            "evacuation_speed_multiplier": 2.0,
            "panic_reduction_factor": 0.5,
        }
        res = client.post(
            "/api/v1/simulation/what-if/compare",
            json=payload,
            headers=commander_headers,
        )
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        comparison = data["data"]
        assert "baseline_scenario" in comparison
        assert "intervened_scenario" in comparison
        assert "casualty_reduction_count" in comparison
        assert "casualty_reduction_percentage" in comparison
        assert "executive_recommendation" in comparison
        assert len(comparison["baseline_scenario"]["timeline"]) == 10
        assert len(comparison["intervened_scenario"]["timeline"]) == 10

    def test_what_if_requires_auth(self, client: TestClient):
        res = client.post("/api/v1/simulation/what-if/compare", json={})
        assert res.status_code in (401, 403)


class TestSimulationReplayEngine:
    def test_replay_history_and_seek(self, client: TestClient, admin_headers: dict):
        # Run 2 ticks via API to generate replay history
        res1 = client.post("/api/v1/simulation/action", json={"action": "tick"}, headers=admin_headers)
        assert res1.status_code == 200
        res2 = client.post("/api/v1/simulation/action", json={"action": "tick"}, headers=admin_headers)
        assert res2.status_code == 200

        # Query replay history
        res_hist = client.get("/api/v1/simulation/replay/history", headers=admin_headers)
        assert res_hist.status_code == 200
        history_data = res_hist.json()["data"]
        assert isinstance(history_data, list)
        assert len(history_data) >= 2

        latest_tick = history_data[0]["tick"]

        # Seek specific tick
        res_seek = client.get(
            f"/api/v1/simulation/replay/tick/{latest_tick}",
            headers=admin_headers,
        )
        assert res_seek.status_code == 200
        snapshot = res_seek.json()["data"]
        assert snapshot["tick"] == latest_tick
        assert "safe_citizens" in snapshot

    def test_create_checkpoint(self, client: TestClient, admin_headers: dict):
        res = client.post(
            "/api/v1/simulation/replay/checkpoint",
            json={"name": "test_checkpoint_alpha"},
            headers=admin_headers,
        )
        assert res.status_code == 201
        assert res.json()["data"]["name"] == "test_checkpoint_alpha"


class TestReportingAndAudits:
    def test_incident_after_action_report(self, client: TestClient, db: Session, commander_headers: dict):
        # Create an incident
        incident = Incident(
            title="AAR Test Chemical Fire",
            disaster_type="FIRE",
            severity="HIGH",
            status="RESOLVED",
            latitude=30.7046,
            longitude=76.7985,
            estimated_affected_people=120,
            reported_by=999,
        )
        db.add(incident)
        db.commit()

        res = client.get(
            f"/api/v1/analytics/aar/incident/{incident.id}",
            headers=commander_headers,
        )
        assert res.status_code == 200
        data = res.json()["data"]
        assert data["incident_id"] == incident.id
        assert data["disaster_type"] == "FIRE"
        assert "executive_summary" in data
        assert "lessons_learned" in data
        assert isinstance(data["lessons_learned"], list)
        assert data["estimated_affected_people"] == 120

    def test_hospital_readiness_audit(self, client: TestClient, db: Session, commander_headers: dict):
        hospital = Hospital(
            name="Audit Test Hospital",
            beds=200,
            icu_beds=30,
            oxygen_available=True,
            blood_bank_available=True,
            is_operational=True,
            latitude=30.7350,
            longitude=76.7750,
        )
        db.add(hospital)
        db.commit()

        res = client.get(
            "/api/v1/analytics/audit/hospitals",
            headers=commander_headers,
        )
        assert res.status_code == 200
        data = res.json()["data"]
        assert "total_hospitals" in data
        assert "total_beds_capacity" in data
        assert "oxygen_readiness_pct" in data
        assert len(data["facilities"]) >= 1

    def test_export_incidents_csv(self, client: TestClient, commander_headers: dict):
        res = client.get(
            "/api/v1/analytics/export/incidents/csv",
            headers=commander_headers,
        )
        assert res.status_code == 200
        assert "text/csv" in res.headers.get("content-type", "")
        assert "ID,Title,Disaster Type" in res.text


class TestDecisionExecutionAtomic:
    def test_overlapping_decision_executes_create_single_mission(self, client: TestClient, db: Session, commander_headers: dict):
        """
        Verify that two overlapping concurrent execute calls for the same approved decision
        atomically transition status such that exactly ONE mission/assignment is created.
        """
        import threading
        import uuid
        from app.modules.ai.enums import DecisionStatus, DecisionType
        from app.modules.ai.models import AIDecision
        from app.modules.incident.enums import DisasterType, IncidentStatus, SeverityLevel
        from app.modules.incident.models import Incident
        from app.modules.resource.enums import TeamStatus, VehicleType
        from app.modules.resource.models import RescueTeam, ResourceAssignment
        from app.services.mission_service import MissionService

        # 1. Setup Incident & RescueTeam
        incident = Incident(
            title="Atomic Dispatch Test Fire",
            disaster_type=DisasterType.FIRE,
            severity=SeverityLevel.HIGH,
            status=IncidentStatus.ACTIVE,
            latitude=28.6139,
            longitude=77.2090,
            reported_by=1,
        )
        team = RescueTeam(
            team_name=f"Fire Squad {uuid.uuid4().hex[:6]}",
            vehicle_type=VehicleType.FIRE_TRUCK,
            members=5,
            status=TeamStatus.AVAILABLE,
            latitude=28.6140,
            longitude=77.2091,
        )
        db.add_all([incident, team])
        db.commit()
        db.refresh(incident)
        db.refresh(team)

        # 2. Setup Approved AIDecision
        decision = AIDecision(
            decision_uuid=str(uuid.uuid4()),
            decision_type=DecisionType.DISPATCH_RESOURCE.value,
            incident_id=incident.id,
            resource_id=team.id,
            status=DecisionStatus.APPROVED.value,
            priority="HIGH",
            confidence=0.95,
            score=0.90,
            action={
                "incident_id": incident.id,
                "resource_id": team.id,
                "recommended_notes": "Urgent multi-threaded dispatch test",
            },
        )
        db.add(decision)
        db.commit()
        db.refresh(decision)

        # 3. Two overlapping executes using threads with a barrier
        barrier = threading.Barrier(2)
        responses = []

        def worker():
            barrier.wait()
            res = client.post(
                f"/api/v1/ai/decisions/{decision.id}/execute",
                headers=commander_headers,
            )
            responses.append(res)

        t1 = threading.Thread(target=worker)
        t2 = threading.Thread(target=worker)
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        # Both requests must complete successfully (200 OK)
        assert len(responses) == 2
        for r in responses:
            assert r.status_code == 200, f"Unexpected response: {r.status_code} - {r.text}"

        # 4. Verify in DB: exactly ONE assignment and ONE mission was created
        db.expire_all()
        assignments = db.query(ResourceAssignment).filter(ResourceAssignment.incident_id == incident.id).all()
        assert len(assignments) == 1, f"Expected 1 assignment, got {len(assignments)}"

        active_missions = MissionService.get_active_missions(db)
        incident_missions = [m for m in active_missions if m["assignment_id"] == assignments[0].id]
        assert len(incident_missions) == 1, f"Expected 1 mission, got {len(incident_missions)}"

        # Final decision status must be EXECUTED
        db.refresh(decision)
        assert decision.status == DecisionStatus.EXECUTED.value

    def test_execute_decision_rollback_on_assignment_failure(
        self, client: TestClient, db: Session, commander_headers: dict
    ):
        """
        Verify that execute_decision keeps status update and assignment creation in one
        transaction: if create_assignment raises an exception, the transaction is rolled back,
        leaving the decision in its previous APPROVED state (not EXECUTED).
        """
        import uuid
        from unittest.mock import patch
        from app.modules.incident.models import Incident, DisasterType, SeverityLevel, IncidentStatus
        from app.modules.resource.models import RescueTeam, VehicleType, TeamStatus
        from app.modules.ai.models import AIDecision
        from app.modules.ai.enums import DecisionType, DecisionStatus
        from app.services.assignment_service import AssignmentService

        incident = Incident(
            title="Rollback Test Fire",
            disaster_type=DisasterType.FIRE,
            severity=SeverityLevel.HIGH,
            status=IncidentStatus.ACTIVE,
            latitude=28.6139,
            longitude=77.2090,
            reported_by=1,
        )
        team = RescueTeam(
            team_name=f"Rollback Squad {uuid.uuid4().hex[:6]}",
            vehicle_type=VehicleType.FIRE_TRUCK,
            members=4,
            status=TeamStatus.AVAILABLE,
            latitude=28.6140,
            longitude=77.2091,
        )
        db.add_all([incident, team])
        db.commit()
        db.refresh(incident)
        db.refresh(team)

        decision = AIDecision(
            decision_uuid=str(uuid.uuid4()),
            decision_type=DecisionType.DISPATCH_RESOURCE.value,
            incident_id=incident.id,
            resource_id=team.id,
            status=DecisionStatus.APPROVED.value,
            priority="HIGH",
            confidence=0.92,
            score=0.88,
            action={
                "incident_id": incident.id,
                "resource_id": team.id,
                "recommended_notes": "Rollback verification mission",
            },
        )
        db.add(decision)
        db.commit()
        db.refresh(decision)
        dec_id = decision.id

        # Mock AssignmentService.create_assignment to simulate an unrecoverable failure
        with patch.object(
            AssignmentService,
            "create_assignment",
            side_effect=RuntimeError("Simulated assignment service DB deadlock or failure"),
        ):
            res = client.post(
                f"/api/v1/ai/decisions/{dec_id}/execute",
                headers=commander_headers,
            )
            assert res.status_code in (400, 409, 500)

        # Verify atomic rollback: decision status MUST remain APPROVED, not EXECUTED
        reloaded_decision = db.query(AIDecision).filter(AIDecision.id == dec_id).first()
        assert reloaded_decision is not None
        assert reloaded_decision.status == DecisionStatus.APPROVED.value
        assert reloaded_decision.executed_at is None
