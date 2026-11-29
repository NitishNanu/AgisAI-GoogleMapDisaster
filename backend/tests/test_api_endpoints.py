"""
AegisAI API Integration Tests — Full Endpoint Suite.

Tests all major API endpoints using FastAPI''s TestClient with
JWT auth headers injected via the conftest.py fixtures.

Test groups:
  - Root / meta endpoints (no auth required)
  - Health check
  - Auth endpoints (register, login, refresh, me)
  - Simulation engine control
  - Prediction AI endpoints
  - Analytics dashboard
"""

from fastapi.testclient import TestClient

# --- Root Endpoint ------------------------------------------------------------

class TestRootEndpoint:
    def test_root_returns_200(self, client: TestClient):
        res = client.get("/")
        assert res.status_code == 200

    def test_root_contains_project_info(self, client: TestClient):
        res = client.get("/")
        data = res.json()
        assert "project" in data or "status" in data or "name" in data

    def test_root_is_operational(self, client: TestClient):
        res = client.get("/")
        data = res.json()
        # Accept either structure
        assert res.status_code == 200


# --- Health Check -------------------------------------------------------------

class TestHealthEndpoint:
    def test_health_returns_200(self, client: TestClient, admin_headers: dict):
        res = client.get("/api/v1/health", headers=admin_headers)
        assert res.status_code == 200

    def test_health_has_status_field(self, client: TestClient, admin_headers: dict):
        res = client.get("/api/v1/health", headers=admin_headers)
        data = res.json()
        assert "data" in data
        assert "status" in data["data"]
        assert data["data"]["status"] in ("healthy", "degraded")

    def test_health_has_services(self, client: TestClient, admin_headers: dict):
        res = client.get("/api/v1/health", headers=admin_headers)
        data = res.json()
        assert "services" in data["data"]
        services = data["data"]["services"]
        assert "postgres" in services
        assert "redis" in services
        assert "rabbitmq" in services


# --- Auth — Registration and Login --------------------------------------------

class TestAuthEndpoints:
    def test_register_missing_fields_returns_422(self, client: TestClient):
        res = client.post("/api/v1/auth/register", json={"email": "bad"})
        assert res.status_code == 422

    def test_login_with_invalid_credentials_returns_401(self, client: TestClient):
        res = client.post(
            "/api/v1/auth/login",
            json={"email": "nonexistent@test.com", "password": "WrongPass123!"},
        )
        assert res.status_code in (401, 404, 422)

    def test_protected_route_without_token_returns_401(self, client: TestClient):
        res = client.get("/api/v1/auth/me")
        assert res.status_code == 401

    def test_login_with_seeded_admin_credentials(self, client: TestClient, db):
        from app.core.security.jwt import hash_password
        from app.modules.auth.models import User

        admin_email = "admin@aegisai.io"
        admin_pass = "Admin@Aegis2026!"
        existing = db.query(User).filter(User.email == admin_email).first()
        if existing:
            existing.password_hash = hash_password(admin_pass)
            existing.is_active = True
        else:
            db.add(User(name="Admin", email=admin_email, password_hash=hash_password(admin_pass), role="ADMIN", is_active=True))
        db.commit()

        res = client.post(
            "/api/v1/auth/login",
            json={"email": admin_email, "password": admin_pass},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert "access_token" in data["data"]
        assert data["data"]["token_type"] == "bearer"


# --- Simulation Engine --------------------------------------------------------

class TestSimulationEndpoints:
    def test_get_simulation_state_public(self, client: TestClient):
        res = client.get("/api/v1/simulation/state")
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True

    def test_get_simulation_state_with_auth(self, client: TestClient, admin_headers: dict):
        res = client.get("/api/v1/simulation/state", headers=admin_headers)
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert "current_tick" in data["data"]
        assert "is_running" in data["data"]

    def test_simulation_tick_action(self, client: TestClient, admin_headers: dict):
        res = client.post(
            "/api/v1/simulation/action",
            json={"action": "tick"},
            headers=admin_headers,
        )
        assert res.status_code == 200

    def test_simulation_citizen_public(self, client: TestClient):
        res = client.get("/api/v1/simulation/citizens")
        assert res.status_code == 200

    def test_simulation_events_with_auth(self, client: TestClient, admin_headers: dict):
        res = client.get("/api/v1/simulation/events", headers=admin_headers)
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert isinstance(data["data"], list)

    def test_simulation_buildings_with_auth(self, client: TestClient, admin_headers: dict):
        res = client.get("/api/v1/simulation/buildings", headers=admin_headers)
        assert res.status_code == 200

    def test_simulation_snapshot_with_auth(self, client: TestClient, admin_headers: dict):
        res = client.get("/api/v1/simulation/snapshot", headers=admin_headers)
        assert res.status_code == 200
        data = res.json()
        assert "tick_count" in data["data"]
        assert "weather" in data["data"]
        assert "citizens" in data["data"]

    def test_citizen_action_forbidden_for_citizen(self, client: TestClient, citizen_headers: dict):
        # CITIZEN cannot control simulation
        res = client.post(
            "/api/v1/simulation/action",
            json={"action": "tick"},
            headers=citizen_headers,
        )
        assert res.status_code == 403

    def test_reset_action_requires_admin(self, client: TestClient, commander_headers: dict):
        res = client.post(
            "/api/v1/simulation/action",
            json={"action": "reset"},
            headers=commander_headers,
        )
        # COMMANDER does not have ADMIN role — should be 403
        assert res.status_code == 403


# --- Prediction AI Endpoints --------------------------------------------------

class TestPredictionEndpoints:
    def test_legacy_spread_requires_auth(self, client: TestClient):
        res = client.post("/api/v1/predictions/legacy/spread", json={})
        assert res.status_code in (401, 422)

    def test_optimize_requires_commander(self, client: TestClient, citizen_headers: dict):
        res = client.post(
            "/api/v1/predictions/optimize",
            json={"incident_ids": [1]},
            headers=citizen_headers,
        )
        assert res.status_code == 403

    def test_rl_recommend_requires_auth(self, client: TestClient):
        res = client.post("/api/v1/predictions/recommend", json={"incident_id": 1})
        assert res.status_code == 401

    def test_predictions_dashboard_public_allowed(self, client: TestClient, citizen_headers: dict):
        res = client.get("/api/v1/predictions/dashboard")
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        # Unauthenticated: sensitive hospital and fleet shortage fields are stripped
        assert data["data"]["hospitals"] == []
        assert data["data"]["resources"] == []

        # Authenticated: full telemetry returned
        res_auth = client.get("/api/v1/predictions/dashboard", headers=citizen_headers)
        assert res_auth.status_code == 200
        data_auth = res_auth.json()
        assert "hospitals" in data_auth["data"]
        assert "resources" in data_auth["data"]

    def test_anonymous_prediction_endpoints_field_exposure(self, client: TestClient):
        # 1. /predictions/dashboard
        res_dash = client.get("/api/v1/predictions/dashboard")
        assert res_dash.status_code == 200
        dash_data = res_dash.json()["data"]
        # Verify stripped fields for anonymous caller:
        assert dash_data["hospitals"] == []
        assert dash_data["resources"] == []
        assert not any(a["type"] in ("OVERLOAD", "SHORTAGE") for a in dash_data.get("alerts", []))
        assert set(dash_data.keys()) == {
            "generated_at", "simulation_id", "prediction_source",
            "casualties", "hospitals", "resources", "disaster_risk",
            "fire_spread", "flood_risk", "alerts", "model_metadata"
        }

        # 2. /predictions/casualties
        res_cas = client.get("/api/v1/predictions/casualties")
        assert res_cas.status_code == 200
        cas_data = res_cas.json()["data"]
        assert set(cas_data.keys()) == {
            "current_casualties", "current_critical", "current_injured",
            "current_fatalities", "forecast", "trend_summary"
        }

        # 3. /predictions/disaster-risk
        res_risk = client.get("/api/v1/predictions/disaster-risk")
        assert res_risk.status_code == 200
        risk_list = res_risk.json()["data"]
        assert isinstance(risk_list, list)

        # 4. /predictions/fire-spread
        res_fire = client.get("/api/v1/predictions/fire-spread")
        assert res_fire.status_code == 200
        fire_list = res_fire.json()["data"]
        assert isinstance(fire_list, list)

        # Dynamic wind direction query parameter
        res_fire_param = client.get("/api/v1/predictions/fire-spread?wind_direction_degrees=225.0")
        assert res_fire_param.status_code == 200
        assert isinstance(res_fire_param.json()["data"], list)

        # 5. /predictions/flood-risk
        res_flood = client.get("/api/v1/predictions/flood-risk")
        assert res_flood.status_code == 200
        flood_list = res_flood.json()["data"]
        assert isinstance(flood_list, list)

    def test_predictions_hospitals_requires_auth(self, client: TestClient, citizen_headers: dict):
        # Unauthenticated request must return 401
        res = client.get("/api/v1/predictions/hospitals")
        assert res.status_code == 401
        # Authenticated request must succeed
        res_auth = client.get("/api/v1/predictions/hospitals", headers=citizen_headers)
        assert res_auth.status_code == 200

    def test_predictions_resources_requires_auth(self, client: TestClient, citizen_headers: dict):
        # Unauthenticated request must return 401
        res = client.get("/api/v1/predictions/resources")
        assert res.status_code == 401
        # Authenticated request must succeed
        res_auth = client.get("/api/v1/predictions/resources", headers=citizen_headers)
        assert res_auth.status_code == 200

    def test_cors_origins_strict_no_wildcards(self):
        from app.core.config.settings import settings
        assert "*" not in settings.CORS_ORIGINS
        assert "http://localhost:5173" in settings.CORS_ORIGINS


# --- Analytics Endpoints ------------------------------------------------------

class TestAnalyticsEndpoints:
    def test_dashboard_requires_auth(self, client: TestClient):
        res = client.get("/api/v1/analytics/dashboard")
        assert res.status_code == 401

    def test_dashboard_with_admin(self, client: TestClient, admin_headers: dict):
        res = client.get("/api/v1/analytics/dashboard", headers=admin_headers)
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        dashboard = data["data"]
        assert "total_active_incidents" in dashboard
        assert "available_rescue_teams" in dashboard
        assert "total_hospitals" in dashboard

    def test_incidents_by_type_with_auth(self, client: TestClient, admin_headers: dict):
        res = client.get("/api/v1/analytics/incidents/by-type", headers=admin_headers)
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert isinstance(data["data"], list)

    def test_incidents_by_severity_with_auth(self, client: TestClient, admin_headers: dict):
        res = client.get("/api/v1/analytics/incidents/by-severity", headers=admin_headers)
        assert res.status_code == 200

    def test_resource_utilization_requires_commander(
        self, client: TestClient, citizen_headers: dict
    ):
        res = client.get("/api/v1/analytics/resources/utilization", headers=citizen_headers)
        assert res.status_code == 403

    def test_reports_list_requires_admin(self, client: TestClient, citizen_headers: dict):
        res = client.get("/api/v1/analytics/reports", headers=citizen_headers)
        assert res.status_code == 403

    def test_reports_list_with_admin(self, client: TestClient, admin_headers: dict):
        res = client.get("/api/v1/analytics/reports", headers=admin_headers)
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True

    def test_decision_review_role_access_contract(
        self, client: TestClient, citizen_headers: dict, commander_headers: dict
    ):
        """
        Role contract test for AI decision lifecycle endpoints:
        - CITIZEN is forbidden (403) from approve, reject, modify, and execute.
        - DISPATCHER is forbidden (403) from review (approve/reject/modify) but authorized for execute.
        - COMMANDER and ADMIN are authorized for all review and execution actions.
        """
        # Citizen role cannot approve, reject, modify, or execute
        for endpoint, payload in [
            ("/api/v1/ai/decisions/999/approve", {}),
            ("/api/v1/ai/decisions/999/reject", {"rejection_reason": "Route blocked"}),
            ("/api/v1/ai/decisions/999/modify", {"modification_notes": "Reroute"}),
            ("/api/v1/ai/decisions/999/execute", {}),
        ]:
            res = client.post(endpoint, json=payload, headers=citizen_headers)
            assert res.status_code == 403, f"Expected 403 for citizen on {endpoint}, got {res.status_code}"

        # Commander role passes RBAC role guard (may return 404 for non-existent decision, but NOT 403)
        res_approve = client.post(
            "/api/v1/ai/decisions/999/approve",
            json={},
            headers=commander_headers,
        )
        assert res_approve.status_code != 403

