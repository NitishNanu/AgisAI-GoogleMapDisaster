"""Tests for Citizen incident reporting & repeated live ground updates."""

from fastapi.testclient import TestClient


class TestCitizenReportingAndFeedback:
    def test_citizen_can_report_and_post_repeated_updates(
        self,
        client: TestClient,
        citizen_headers: dict,
    ):
        # 1. Citizen reports a real emergency incident
        report_res = client.post(
            "/api/v1/incidents",
            json={
                "title": "Transformer fire near Sector 17 Plaza",
                "description": "Heavy smoke visible from main road.",
                "disaster_type": "FIRE",
                "severity": "HIGH",
                "latitude": 30.7399,
                "longitude": 76.7830,
                "estimated_affected_people": 12,
            },
            headers=citizen_headers,
        )
        assert report_res.status_code == 201
        incident_id = report_res.json()["data"]["id"]

        # 2. Citizen cannot use admin/ops endpoints
        forbidden_update = client.put(
            f"/api/v1/incidents/{incident_id}",
            json={"status": "RESOLVED"},
            headers=citizen_headers,
        )
        assert forbidden_update.status_code == 403

        forbidden_spawn = client.post(
            "/api/v1/simulation/spawn-incident",
            json={
                "incident_type": "FIRE",
                "severity": "HIGH",
                "latitude": 30.74,
                "longitude": 76.78,
            },
            headers=citizen_headers,
        )
        assert forbidden_spawn.status_code == 403

        # 3. Citizen posts multiple sequential live ground updates
        u1 = client.post(
            f"/api/v1/incidents/{incident_id}/updates",
            json={
                "update_type": "ROAD_BLOCKED",
                "message": "East entry road is blocked by fallen electric pole.",
                "people_affected_estimate": 15,
            },
            headers=citizen_headers,
        )
        assert u1.status_code == 201
        assert u1.json()["data"]["author_role"] == "CITIZEN"

        u2 = client.post(
            f"/api/v1/incidents/{incident_id}/updates",
            json={
                "update_type": "ESCALATION",
                "severity_report": "CRITICAL",
                "message": "Sparks reaching adjacent shop roof, need fire truck urgently.",
                "people_affected_estimate": 25,
            },
            headers=citizen_headers,
        )
        assert u2.status_code == 201

        # 4. Listing updates returns both entries newest-first
        list_res = client.get(f"/api/v1/incidents/{incident_id}/updates")
        assert list_res.status_code == 200
        items = list_res.json()["data"]
        assert len(items) == 2
        assert items[0]["update_type"] == "ESCALATION"
        assert items[1]["update_type"] == "ROAD_BLOCKED"

    def test_unauthenticated_cannot_post_incident_update(
        self,
        client: TestClient,
        citizen_headers: dict,
    ):
        report_res = client.post(
            "/api/v1/incidents",
            json={
                "title": "Waterlogging under Sector 22 subway",
                "disaster_type": "FLOOD",
                "severity": "MEDIUM",
                "latitude": 30.7339,
                "longitude": 76.7727,
            },
            headers=citizen_headers,
        )
        incident_id = report_res.json()["data"]["id"]

        res = client.post(
            f"/api/v1/incidents/{incident_id}/updates",
            json={"message": "Water level rising fast.", "update_type": "SITUATION_UPDATE"},
        )
        assert res.status_code == 401
