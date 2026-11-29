"""
Tests for Hazard-Aware Evacuation Routing (Feature 5.2):
- Geometry intersection helpers (tangent, inside, outside, long segment)
- Alternative route selection when primary intersects hazard
- Detour waypoint calculation when all routes intersect hazard
- Digital twin road segment blocking upon hazard intersection and recovery
- Route endpoint contract: additive fields returned
"""

from unittest.mock import AsyncMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.incident.models import DisasterType, Incident, IncidentStatus, SeverityLevel
from app.modules.resource.models import RescueTeam, TeamStatus, VehicleType
from app.modules.simulation.engine import engine as sim_engine
from app.routing.geometry import (
    compute_detour_waypoint,
    lat_lon_to_meters,
    polyline_intersects_circle,
    polyline_intersects_polygon,
    segment_intersects_circle,
)
from app.routing.osrm import OSRMService


# ── Geometry Intersection Unit Tests ──────────────────────────────────────────


def test_geometry_segment_intersects_circle_all_four_cases():
    center = (30.7399, 76.7830)  # Sector 17
    radius_m = 500.0

    # 1. Inside: both endpoints inside circle (offset ~100m)
    inside_start = (30.7399, 76.7820)
    inside_end = (30.7399, 76.7840)
    assert segment_intersects_circle(inside_start, inside_end, center, radius_m) is True

    # 2. Outside: both endpoints far outside (> 2 km away)
    outside_start = (30.7100, 76.7500)
    outside_end = (30.7150, 76.7550)
    assert segment_intersects_circle(outside_start, outside_end, center, radius_m) is False

    # 3. Tangent: line segment passing near perimeter boundary (offset ~500m)
    tangent_lat = center[0] + (500.0 / 111320.0)
    tangent_start = (tangent_lat, center[1] - 0.005)
    tangent_end = (tangent_lat, center[1] + 0.005)
    assert segment_intersects_circle(tangent_start, tangent_end, center, radius_m) is True

    # Slightly further out (650m north) -> must be False
    tangent_miss_lat = center[0] + (650.0 / 111320.0)
    tangent_miss_start = (tangent_miss_lat, center[1] - 0.005)
    tangent_miss_end = (tangent_miss_lat, center[1] + 0.005)
    assert segment_intersects_circle(tangent_miss_start, tangent_miss_end, center, radius_m) is False

    # 4. Long segment: start and end are both 2 km outside, but line passes straight through center
    long_start = (center[0] - 0.02, center[1])
    long_end = (center[0] + 0.02, center[1])
    assert segment_intersects_circle(long_start, long_end, center, radius_m) is True


def test_geometry_polyline_intersects_polygon():
    poly = [
        (30.7350, 76.7800),
        (30.7450, 76.7800),
        (30.7450, 76.7900),
        (30.7350, 76.7900),
    ]

    intersecting_line = [
        [76.7700, 30.7400],
        [76.7850, 30.7400],
        [76.8000, 30.7400],
    ]
    assert polyline_intersects_polygon(intersecting_line, poly) is True

    clear_line = [
        [76.7000, 30.7000],
        [76.7100, 30.7000],
    ]
    assert polyline_intersects_polygon(clear_line, poly) is False


def test_compute_detour_waypoint_offsets_from_hazard():
    start = (30.7300, 76.7800)
    end = (30.7500, 76.7800)
    hazard = (30.7400, 76.7800)
    radius_m = 600.0

    detour_lat, detour_lon = compute_detour_waypoint(start, end, hazard, radius_m, clearance_factor=1.5)
    assert abs(detour_lon - 76.7800) > 0.003
    x, y = lat_lon_to_meters(detour_lat, detour_lon, hazard[0], hazard[1])
    import math
    dist = math.hypot(x, y)
    assert dist >= 850.0


# ── OSRM Hazard-Aware Routing Tests ───────────────────────────────────────────


@pytest.mark.asyncio
async def test_hazard_aware_routing_selects_safe_alternative():
    OSRMService.clear_cache()
    hazard_center = (30.7400, 76.7830)
    hazards = [{
        "id": 1,
        "title": "Sector 17 Chemical Incident",
        "latitude": hazard_center[0],
        "longitude": hazard_center[1],
        "radius_meters": 600.0,
    }]

    route_0 = {
        "distance": 3000.0,
        "duration": 300.0,
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [76.7700, 30.7400],
                [76.7830, 30.7400],  # Intersects hazard
                [76.8000, 30.7400],
            ],
        },
    }

    route_1 = {
        "distance": 3600.0,
        "duration": 380.0,
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [76.7700, 30.7400],
                [76.7700, 30.7200],  # Safe detour south
                [76.8000, 30.7200],
                [76.8000, 30.7400],
            ],
        },
    }

    mock_resp = httpx.Response(
        status_code=200,
        json={"code": "Ok", "routes": [route_0, route_1]},
        request=httpx.Request("GET", "http://test"),
    )

    with patch.object(httpx.AsyncClient, "get", new_callable=AsyncMock, return_value=mock_resp):
        route = await OSRMService.get_hazard_aware_route(
            start_lat=30.7400,
            start_lon=76.7700,
            end_lat=30.7400,
            end_lon=76.8000,
            hazards=hazards,
        )

    assert route["route_status"] == "rerouted"
    assert len(route["avoided_hazards"]) == 1
    assert route["avoided_hazards"][0]["id"] == 1
    assert route["extra_distance_m"] == 600.0
    assert route["extra_eta_s"] == 80.0
    assert route["distance_km"] == 3.6
    assert route["geometry"] == route_1["geometry"]
    assert route["original_route_geometry"] == route_0["geometry"]


@pytest.mark.asyncio
async def test_hazard_aware_routing_primary_is_safe_when_no_hazard_intersection():
    OSRMService.clear_cache()
    route_0 = {
        "distance": 2000.0,
        "duration": 200.0,
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [76.7700, 30.7400],
                [76.7800, 30.7400],
            ],
        },
    }

    mock_resp = httpx.Response(
        status_code=200,
        json={"code": "Ok", "routes": [route_0]},
        request=httpx.Request("GET", "http://test"),
    )

    hazards = [{
        "latitude": 30.7100,  # Far away
        "longitude": 76.7100,
        "radius_meters": 300.0,
    }]

    with patch.object(httpx.AsyncClient, "get", new_callable=AsyncMock, return_value=mock_resp):
        route = await OSRMService.get_hazard_aware_route(
            start_lat=30.7400,
            start_lon=76.7700,
            end_lat=30.7400,
            end_lon=76.7800,
            hazards=hazards,
        )

    assert route["route_status"] == "clear"
    assert len(route["avoided_hazards"]) == 0
    assert route["extra_distance_m"] == 0.0
    assert route["extra_eta_s"] == 0.0


@pytest.mark.asyncio
async def test_hazard_aware_routing_all_candidates_cross_returns_no_safe_route():
    OSRMService.clear_cache()
    hazard_center = (30.7400, 76.7830)
    hazards = [{
        "id": 1,
        "title": "Massive Toxic Chemical Cloud",
        "latitude": hazard_center[0],
        "longitude": hazard_center[1],
        "radius_meters": 5000.0,  # Huge 5km radius enveloping all candidate paths
    }]

    route_0 = {
        "distance": 3000.0,
        "duration": 300.0,
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [76.7700, 30.7400],
                [76.7830, 30.7400],
                [76.8000, 30.7400],
            ],
        },
    }
    route_alt = {
        "distance": 3200.0,
        "duration": 320.0,
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [76.7700, 30.7400],
                [76.7830, 30.7450],
                [76.8000, 30.7400],
            ],
        },
    }

    mock_resp = httpx.Response(
        status_code=200,
        json={"code": "Ok", "routes": [route_0, route_alt]},
        request=httpx.Request("GET", "http://test"),
    )

    with patch.object(httpx.AsyncClient, "get", new_callable=AsyncMock, return_value=mock_resp):
        route = await OSRMService.get_hazard_aware_route(
            start_lat=30.7400,
            start_lon=76.7700,
            end_lat=30.7400,
            end_lon=76.8000,
            hazards=hazards,
        )

    assert route["route_status"] == "no_safe_route"
    assert route["geometry"] is None
    assert route["distance_km"] is None
    assert "rejected_candidates" in route
    assert len(route["rejected_candidates"]) >= 2


@pytest.mark.asyncio
async def test_hazard_aware_routing_hazard_clears_returns_clear_route():
    OSRMService.clear_cache()
    route_0 = {
        "distance": 2500.0,
        "duration": 250.0,
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [76.7700, 30.7400],
                [76.7800, 30.7400],
            ],
        },
    }

    mock_resp = httpx.Response(
        status_code=200,
        json={"code": "Ok", "routes": [route_0]},
        request=httpx.Request("GET", "http://test"),
    )

    with patch.object(httpx.AsyncClient, "get", new_callable=AsyncMock, return_value=mock_resp):
        # Initial state: hazard is completely cleared (empty list)
        route = await OSRMService.get_hazard_aware_route(
            start_lat=30.7400,
            start_lon=76.7700,
            end_lat=30.7400,
            end_lon=76.7800,
            hazards=[],
        )

    assert route["route_status"] == "clear"
    assert route["distance_km"] == 2.5


@pytest.mark.asyncio
async def test_hazard_aware_routing_cache_invalidation_on_hazard_change():
    OSRMService.clear_cache()
    route_clear = {
        "distance": 2000.0,
        "duration": 200.0,
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [76.7700, 30.7400],
                [76.7800, 30.7400],
            ],
        },
    }
    route_detour = {
        "distance": 2800.0,
        "duration": 280.0,
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [76.7700, 30.7400],
                [76.7700, 30.7100],
                [76.7800, 30.7400],
            ],
        },
    }

    mock_resp_clear = httpx.Response(
        status_code=200,
        json={"code": "Ok", "routes": [route_clear]},
        request=httpx.Request("GET", "http://test"),
    )
    mock_resp_detour = httpx.Response(
        status_code=200,
        json={"code": "Ok", "routes": [route_clear, route_detour]},
        request=httpx.Request("GET", "http://test"),
    )

    # Call 1: No hazards -> returns "clear" and populates cache
    with patch.object(httpx.AsyncClient, "get", new_callable=AsyncMock, return_value=mock_resp_clear):
        route1 = await OSRMService.get_hazard_aware_route(
            start_lat=30.7400, start_lon=76.7700, end_lat=30.7400, end_lon=76.7800, hazards=[]
        )
    assert route1["route_status"] == "clear"

    # Call 2: Hazard appears intersecting route_clear -> Cache key changes due to hazard version!
    hazards = [{"id": 99, "latitude": 30.7400, "longitude": 76.7750, "radius_meters": 400.0}]
    with patch.object(httpx.AsyncClient, "get", new_callable=AsyncMock, return_value=mock_resp_detour):
        route2 = await OSRMService.get_hazard_aware_route(
            start_lat=30.7400, start_lon=76.7700, end_lat=30.7400, end_lon=76.7800, hazards=hazards
        )
    assert route2["route_status"] == "rerouted"
    assert route2["distance_km"] == 2.8


@pytest.mark.asyncio
async def test_hazard_aware_routing_unverified_fallback_on_osrm_failure():
    OSRMService.clear_cache()
    with patch("httpx.AsyncClient.get", side_effect=RuntimeError("Connection refused to OSRM")):
        route = await OSRMService.get_hazard_aware_route(
            start_lat=30.7400,
            start_lon=76.7700,
            end_lat=30.7400,
            end_lon=76.8000,
            hazards=[],
        )

    assert route["route_status"] == "unverified"
    assert route["distance_km"] > 0
    assert "geometry" in route


# ── Twin Road Segment Blocking Tests ──────────────────────────────────────────


def test_twin_road_segment_blocked_by_hazard_and_cleared_on_removal():
    sim_engine.reset()
    target_road = next((r for r in sim_engine.roads if r.id == 2), None)
    assert target_road is not None
    assert target_road.is_blocked is False

    sim_engine.force_add_disaster(30.7399, 76.7830, "CRITICAL")
    sim_engine._simulate_roads()

    assert target_road.is_blocked is True
    assert target_road.blocked_reason == "HAZARD_INTERSECTION"

    sim_engine._active_disaster_locations.clear()
    sim_engine._simulate_roads()
    assert target_road.is_blocked is False
    assert target_road.blocked_reason is None


# ── Endpoint Contract & Authentication Integration Tests ───────────────────────


def test_api_route_to_rescue_team_unauthenticated_returns_401(client: TestClient, db: Session):
    incident = Incident(
        title="Auth Test Incident",
        disaster_type=DisasterType.FIRE,
        severity=SeverityLevel.MEDIUM,
        status=IncidentStatus.ACTIVE,
        latitude=30.7400,
        longitude=76.7800,
        reported_by=1,
    )
    team = RescueTeam(
        team_name="Protected Squad",
        vehicle_type=VehicleType.AMBULANCE,
        members=4,
        status=TeamStatus.AVAILABLE,
        latitude=30.7200,
        longitude=76.7600,
    )
    db.add_all([incident, team])
    db.commit()

    # No Authorization header provided
    res = client.get(f"/api/v1/disasters/{incident.id}/route-to-rescue-team/{team.id}")
    assert res.status_code == 401


def test_api_route_to_rescue_team_authenticated_returns_additive_fields(
    client: TestClient, db: Session, commander_headers: dict
):
    import uuid

    incident = Incident(
        title="Routing Test Flood",
        disaster_type=DisasterType.FLOOD,
        severity=SeverityLevel.HIGH,
        status=IncidentStatus.ACTIVE,
        latitude=30.7400,
        longitude=76.7800,
        affected_radius_meters=800.0,
        reported_by=1,
    )
    team = RescueTeam(
        team_name=f"Hazmat Squad {uuid.uuid4().hex[:6]}",
        vehicle_type=VehicleType.AMBULANCE,
        members=4,
        status=TeamStatus.AVAILABLE,
        latitude=30.7200,
        longitude=76.7600,
    )
    db.add_all([incident, team])
    db.commit()
    db.refresh(incident)
    db.refresh(team)

    res = client.get(
        f"/api/v1/disasters/{incident.id}/route-to-rescue-team/{team.id}",
        headers=commander_headers,
    )
    assert res.status_code == 200
    data = res.json()["data"]

    assert "route_status" in data
    assert data["route_status"] in ("clear", "rerouted", "no_safe_route", "unverified")
    assert "avoided_hazards" in data
    assert isinstance(data["avoided_hazards"], list)
    assert "extra_distance_m" in data
    assert "extra_eta_s" in data
    assert "blocked_road_count" in data
    assert "original_route_geometry" in data
    assert "geometry" in data
    assert "geometry" in data
    assert "distance_km" in data
    assert "duration_minutes" in data
