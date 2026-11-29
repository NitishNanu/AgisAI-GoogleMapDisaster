"""Analytics Service Unit Tests."""


from app.modules.analytics.schemas import (
    DashboardSummary,
    EmergencyAnalyticsSummary,
    ResourceUtilizationReport,
)


class TestDashboardSummary:
    def test_dashboard_summary_returns_correct_type(self, mocker):
        mock_db = mocker.MagicMock()

        # Mock all DB queries
        mock_db.query.return_value.filter.return_value.count.return_value = 5
        mock_db.query.return_value.filter.return_value.filter.return_value.count.return_value = 2
        mock_db.query.return_value.count.return_value = 10
        mock_db.query.return_value.filter.return_value.scalar.return_value = 500

        from app.modules.analytics.service import AnalyticsService
        summary = AnalyticsService.get_dashboard_summary(mock_db)
        assert isinstance(summary, DashboardSummary)

    def test_dashboard_has_non_negative_values(self, mocker):
        mock_db = mocker.MagicMock()
        mock_db.query.return_value.filter.return_value.count.return_value = 0
        mock_db.query.return_value.filter.return_value.filter.return_value.count.return_value = 0
        mock_db.query.return_value.count.return_value = 0
        mock_db.query.return_value.filter.return_value.scalar.return_value = 0

        from app.modules.analytics.service import AnalyticsService
        summary = AnalyticsService.get_dashboard_summary(mock_db)
        assert summary.total_active_incidents >= 0
        assert summary.available_rescue_teams >= 0
        assert summary.total_hospitals >= 0


class TestIncidentBreakdowns:
    def test_type_breakdown_returns_list(self, mocker):
        mock_repo = mocker.MagicMock()
        mock_repo.count_incidents_by_type.return_value = [
            {"type": "FIRE", "count": 3},
            {"type": "FLOOD", "count": 2},
        ]
        mocker.patch(
            "app.modules.analytics.service.AnalyticsRepository",
            return_value=mock_repo,
        )
        mock_db = mocker.MagicMock()

        from app.modules.analytics.service import AnalyticsService
        result = AnalyticsService.get_incident_breakdown_by_type(mock_db)
        assert isinstance(result, list)
        assert len(result) == 2
        assert result[0]["type"] == "FIRE"
        assert result[0]["count"] == 3

    def test_severity_breakdown_returns_list(self, mocker):
        mock_repo = mocker.MagicMock()
        mock_repo.count_incidents_by_severity.return_value = [
            {"severity": "CRITICAL", "count": 4},
        ]
        mocker.patch(
            "app.modules.analytics.service.AnalyticsRepository",
            return_value=mock_repo,
        )
        mock_db = mocker.MagicMock()

        from app.modules.analytics.service import AnalyticsService
        result = AnalyticsService.get_incident_breakdown_by_severity(mock_db)
        assert len(result) == 1
        assert result[0]["severity"] == "CRITICAL"


class TestResourceUtilization:
    def test_resource_utilization_report_structure(self, mocker):
        mock_repo = mocker.MagicMock()
        mock_repo.get_team_utilization.return_value = {
            "total": 6, "available": 4, "dispatched": 2,
            "on_standby": 0, "utilization_percent": 33.3,
        }
        mock_repo.get_shelter_utilization.return_value = {
            "total_shelters": 6, "total_capacity": 4500,
            "total_occupancy": 1190, "available_capacity": 3310,
            "occupancy_percent": 26.4,
        }
        mock_repo.get_hospital_summary.return_value = {
            "total": 5, "operational": 5, "offline": 0,
            "total_beds": 2450, "total_icu_beds": 385, "with_oxygen": 5,
        }
        mock_repo.get_recent_assignments.return_value = []

        mocker.patch(
            "app.modules.analytics.service.AnalyticsRepository",
            return_value=mock_repo,
        )
        mock_db = mocker.MagicMock()

        from app.modules.analytics.service import AnalyticsService
        report = AnalyticsService.get_resource_utilization_report(mock_db)
        assert isinstance(report, ResourceUtilizationReport)
        assert report.teams.total == 6
        assert report.shelters.total_shelters == 6
        assert report.hospitals.total == 5


class TestLegacySummary:
    def test_emergency_summary_returns_correct_type(self, mocker):
        mock_db = mocker.MagicMock()
        mock_db.query.return_value.filter.return_value.count.return_value = 3
        mock_db.query.return_value.count.return_value = 8
        mock_db.query.return_value.scalar.return_value = 1000

        from app.modules.analytics.service import AnalyticsService
        result = AnalyticsService.get_emergency_summary(mock_db)
        assert isinstance(result, EmergencyAnalyticsSummary)
        assert result.system_health_score == 99.9


class TestRealDBAnalytics:
    def test_get_hospital_summary_and_resource_utilization_real_db(self, db):
        from app.modules.analytics.repository import AnalyticsRepository
        from app.modules.analytics.service import AnalyticsService
        from app.modules.hospital.models import Hospital
        from app.modules.resource.models import RescueTeam, Shelter

        # Seed real DB entities
        hosp = Hospital(
            name="General Hospital Test",
            total_beds=150,
            available_beds=80,
            icu_capacity=25,
            available_icu=10,
            oxygen_available=True,
            blood_bank_available=True,
            is_operational=True,
            latitude=30.7333,
            longitude=76.7794,
        )
        team = RescueTeam(
            team_name="Alpha Fire Unit",
            vehicle_type="FIRE_TRUCK",
            members=4,
            status="AVAILABLE",
            latitude=30.7330,
            longitude=76.7790,
        )
        shelter = Shelter(
            name="Community Shelter Test",
            capacity=200,
            current_occupancy=45,
            latitude=30.7340,
            longitude=76.7800,
        )
        db.add_all([hosp, team, shelter])
        db.flush()

        repo = AnalyticsRepository(db)
        summary = repo.get_hospital_summary()
        assert summary["total"] >= 1
        assert summary["total_beds"] >= 150
        assert summary["total_icu_beds"] >= 25
        assert summary["operational"] >= 1
        assert summary["with_oxygen"] >= 1

        report = AnalyticsService.get_resource_utilization_report(db)
        assert isinstance(report, ResourceUtilizationReport)
        assert report.hospitals.total_beds >= 150
        assert report.hospitals.total_icu_beds >= 25
        assert report.shelters.total_capacity >= 200
        assert report.teams.total >= 1

    def test_resource_utilization_endpoint_real_db(self, client, commander_headers, db):
        from app.modules.hospital.models import Hospital

        hosp = Hospital(
            name="Emergency Care Center",
            total_beds=200,
            available_beds=120,
            icu_capacity=30,
            available_icu=15,
            oxygen_available=True,
            blood_bank_available=False,
            is_operational=True,
            latitude=30.7350,
            longitude=76.7810,
        )
        db.add(hosp)
        db.flush()

        response = client.get(
            "/api/v1/analytics/resources/utilization",
            headers=commander_headers,
        )
        assert response.status_code == 200
        body = response.json()
        assert body["success"] is True
        data = body["data"]
        assert "teams" in data
        assert "shelters" in data
        assert "hospitals" in data
        assert data["hospitals"]["total_beds"] >= 200
        assert data["hospitals"]["total_icu_beds"] >= 30

