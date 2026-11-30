"""
AegisAI — OSRM Road Routing Service.

Calls the OSRM routing engine for real road distance, travel time, and
turn-by-turn geometry between two WGS84 coordinate pairs.

Falls back to a Haversine straight-line estimate (×1.3 road-factor heuristic)
if the OSRM service is unavailable or returns an error.

Configuration (from settings):
  OSRM_BASE_URL             — Base URL of the OSRM instance (default: public demo)
  OSRM_TIMEOUT_SECONDS      — HTTP request timeout in seconds (default: 5.0)
"""

import copy
import hashlib
import math
from typing import Any

import httpx
import structlog

from app.core.config.settings import settings

logger = structlog.get_logger("aegis_ai.routing.osrm")


def calculate_haversine_fallback(
    start_lat: float,
    start_lon: float,
    end_lat: float,
    end_lon: float,
) -> dict:
    """
    Haversine great-circle distance with a 1.3× road-factor heuristic.

    Used when OSRM is unreachable. Returns the same shape as a real OSRM
    response so callers need no special-case logic.
    """
    r_earth = 6371.0
    dlat = math.radians(end_lat - start_lat)
    dlon = math.radians(end_lon - start_lon)
    a = (
        math.sin(dlat / 2.0) ** 2
        + math.cos(math.radians(start_lat))
        * math.cos(math.radians(end_lat))
        * math.sin(dlon / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    direct_km = r_earth * c
    road_km = max(0.1, round(direct_km * 1.3, 2))
    eta_minutes = max(1.0, round((road_km / 40.0) * 60.0, 2))

    return {
        "distance_km": road_km,
        "duration_minutes": eta_minutes,
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [start_lon, start_lat],
                [end_lon, end_lat],
            ],
        },
    }


class OSRMService:
    """
    OSRM HTTP client with hazard-aware routing, candidate verification,
    and hazard-versioned LRU caching.
    """

    _route_cache: dict[tuple, dict[str, Any]] = {}

    @classmethod
    def clear_cache(cls) -> None:
        """Clear routing cache (for tests)."""
        cls._route_cache.clear()

    @classmethod
    def compute_hazard_version(
        cls,
        hazards: list[dict[str, Any]] | None,
        blocked_roads: list[Any] | None,
    ) -> str:
        """
        Compute a deterministic hash representing the current hazard & obstacle state.
        When hazards change (moved, resized, or cleared), this hash changes.
        """
        haz_items = []
        for h in (hazards or []):
            h_id = h.get("id") or h.get("title") or "h"
            c_lat = round(float(h.get("latitude") or h.get("center_latitude") or 0.0), 4)
            c_lon = round(float(h.get("longitude") or h.get("center_longitude") or 0.0), 4)
            r_m = round(float(h.get("radius_meters") or (float(h.get("radius_km", 0.5)) * 1000.0)), 1)
            haz_items.append((str(h_id), c_lat, c_lon, r_m))
        haz_items.sort(key=lambda x: x[0])

        blocked_items = []
        for r in (blocked_roads or []):
            is_b = getattr(r, "is_blocked", False) or (isinstance(r, dict) and r.get("is_blocked"))
            if is_b:
                r_id = getattr(r, "id", None) if not isinstance(r, dict) else r.get("id")
                blocked_items.append(str(r_id or "b"))
        blocked_items.sort()

        raw = f"hazards:{haz_items}|blocked:{blocked_items}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]

    @classmethod
    async def get_route(
        cls,
        start_lat: float,
        start_lon: float,
        end_lat: float,
        end_lon: float,
    ) -> dict:
        """
        Fetch road route from OSRM between two coordinate pairs with caching.
        """
        cache_key = (
            round(start_lat, 4),
            round(start_lon, 4),
            round(end_lat, 4),
            round(end_lon, 4),
        )
        if cache_key in cls._route_cache:
            return copy.deepcopy(cls._route_cache[cache_key])

        coordinates = f"{start_lon},{start_lat};{end_lon},{end_lat}"
        url = f"{settings.OSRM_BASE_URL}/route/v1/driving/{coordinates}"
        params = {
            "overview": "full",
            "geometries": "geojson",
            "steps": "false",
        }

        try:
            async with httpx.AsyncClient(timeout=settings.OSRM_TIMEOUT_SECONDS) as client:
                response = await client.get(url, params=params)
                response.raise_for_status()
                data = response.json()

            if data.get("code") == "Ok" and data.get("routes"):
                route = data["routes"][0]
                result = {
                    "distance_km": round(route["distance"] / 1000, 2),
                    "duration_minutes": round(route["duration"] / 60, 2),
                    "geometry": route["geometry"],
                }
                cls._route_cache[cache_key] = copy.deepcopy(result)
                return result

        except Exception as error:
            logger.warning(
                "osrm_request_failed_using_haversine_fallback",
                osrm_url=url,
                error=str(error),
            )

        fallback = calculate_haversine_fallback(
            start_lat=start_lat,
            start_lon=start_lon,
            end_lat=end_lat,
            end_lon=end_lon,
        )
        cls._route_cache[cache_key] = copy.deepcopy(fallback)
        return fallback

    @classmethod
    async def get_hazard_aware_route(
        cls,
        start_lat: float,
        start_lon: float,
        end_lat: float,
        end_lon: float,
        hazards: list[dict[str, Any]] | None = None,
        blocked_roads: list[Any] | None = None,
    ) -> dict[str, Any]:
        """
        Fetch hazard-aware route from OSRM, evaluating alternative candidates
        and routing around active hazard zones.

        Vocabulary strictly enforced:
          - "clear": Primary route is free of hazards and road closures.
          - "rerouted": Primary route crosses a hazard, but a safe alternative or detour was found.
          - "no_safe_route": All candidate routes and detours cross active hazard zones.
          - "unverified": OSRM is unreachable; fallback used.
        """
        from app.routing.geometry import (
            polyline_intersects_circle,
            polyline_intersects_polygon,
            compute_detour_waypoint,
        )

        hazards = hazards or []
        blocked_roads = blocked_roads or []

        hazard_ver = cls.compute_hazard_version(hazards, blocked_roads)
        cache_key = (
            round(start_lat, 5),
            round(start_lon, 5),
            round(end_lat, 5),
            round(end_lon, 5),
            hazard_ver,
        )
        if cache_key in cls._route_cache:
            logger.debug("hazard_aware_route_cache_hit", key=cache_key)
            return copy.deepcopy(cls._route_cache[cache_key])

        # 1. Fetch primary route and alternatives from OSRM
        coordinates = f"{start_lon},{start_lat};{end_lon},{end_lat}"
        url = f"{settings.OSRM_BASE_URL}/route/v1/driving/{coordinates}"
        params = {
            "overview": "full",
            "geometries": "geojson",
            "steps": "false",
            "alternatives": "true",
        }

        osrm_routes = []
        osrm_reachable = False
        try:
            async with httpx.AsyncClient(timeout=settings.OSRM_TIMEOUT_SECONDS) as client:
                response = await client.get(url, params=params)
                if response.status_code == 200:
                    data = response.json()
                    if data.get("code") == "Ok" and data.get("routes"):
                        osrm_routes = data["routes"]
                        osrm_reachable = True
        except Exception as error:
            logger.warning(
                "osrm_request_failed_attempting_fallback",
                osrm_url=url,
                error=str(error),
            )

        def is_route_safe(geom: dict) -> tuple[bool, list[dict], int]:
            coords = geom.get("coordinates", [])
            intersected_hazards = []
            blocked_count = 0

            for h in hazards:
                c_lat = h.get("latitude") or h.get("center_latitude")
                c_lon = h.get("longitude") or h.get("center_longitude")
                r_m = float(h.get("radius_meters") or (float(h.get("radius_km", 0.5)) * 1000.0))
                if c_lat is not None and c_lon is not None:
                    if polyline_intersects_circle(coords, (c_lat, c_lon), r_m):
                        intersected_hazards.append(h)

                poly_coords = h.get("polygon_coordinates") or h.get("coordinates")
                if poly_coords and isinstance(poly_coords, list) and len(poly_coords) >= 3:
                    if polyline_intersects_polygon(coords, poly_coords):
                        if h not in intersected_hazards:
                            intersected_hazards.append(h)

            for road in blocked_roads:
                r_blocked = getattr(road, "is_blocked", False) or (isinstance(road, dict) and road.get("is_blocked"))
                if r_blocked:
                    r_start = (
                        getattr(road, "start_latitude", None) if not isinstance(road, dict) else road.get("start_latitude"),
                        getattr(road, "start_longitude", None) if not isinstance(road, dict) else road.get("start_longitude"),
                    )
                    r_end = (
                        getattr(road, "end_latitude", None) if not isinstance(road, dict) else road.get("end_latitude"),
                        getattr(road, "end_longitude", None) if not isinstance(road, dict) else road.get("end_longitude"),
                    )
                    if (
                        r_start[0] is not None
                        and r_start[1] is not None
                        and r_end[0] is not None
                        and r_end[1] is not None
                    ):
                        mid = (
                            (float(r_start[0]) + float(r_end[0])) / 2.0,
                            (float(r_start[1]) + float(r_end[1])) / 2.0,
                        )
                        if polyline_intersects_circle(coords, mid, 100.0):
                            blocked_count += 1

            is_safe = (len(intersected_hazards) == 0 and blocked_count == 0)
            return is_safe, intersected_hazards, blocked_count

        # Case A: OSRM succeeded and returned at least one route
        if osrm_reachable and osrm_routes:
            primary_route = osrm_routes[0]
            primary_geom = primary_route["geometry"]
            primary_dist_m = float(primary_route["distance"])
            primary_dur_s = float(primary_route["duration"])

            is_safe, avoided, blocked = is_route_safe(primary_geom)
            if is_safe:
                res = {
                    "distance_km": round(primary_dist_m / 1000.0, 2),
                    "duration_minutes": round(primary_dur_s / 60.0, 2),
                    "geometry": primary_geom,
                    "route_status": "clear",
                    "avoided_hazards": [],
                    "extra_distance_m": 0.0,
                    "extra_eta_s": 0.0,
                    "blocked_road_count": 0,
                    "original_route_geometry": primary_geom,
                }
                cls._route_cache[cache_key] = res
                return res

            rejected_candidates = [
                {
                    "type": "primary",
                    "geometry": primary_geom,
                    "intersected_hazards": len(avoided),
                    "blocked_roads": blocked,
                }
            ]

            # Primary intersected hazard! Check alternatives
            for idx, alt_route in enumerate(osrm_routes[1:]):
                alt_geom = alt_route["geometry"]
                alt_safe, alt_avoided, alt_blocked = is_route_safe(alt_geom)
                if alt_safe:
                    alt_dist_m = float(alt_route["distance"])
                    alt_dur_s = float(alt_route["duration"])
                    res = {
                        "distance_km": round(alt_dist_m / 1000.0, 2),
                        "duration_minutes": round(alt_dur_s / 60.0, 2),
                        "geometry": alt_geom,
                        "route_status": "rerouted",
                        "avoided_hazards": avoided,
                        "extra_distance_m": max(0.0, round(alt_dist_m - primary_dist_m, 1)),
                        "extra_eta_s": max(0.0, round(alt_dur_s - primary_dur_s, 1)),
                        "blocked_road_count": blocked,
                        "original_route_geometry": primary_geom,
                    }
                    cls._route_cache[cache_key] = res
                    return res
                else:
                    rejected_candidates.append({
                        "type": f"alternative_{idx + 1}",
                        "geometry": alt_geom,
                        "intersected_hazards": len(alt_avoided),
                        "blocked_roads": alt_blocked,
                    })

            # All OSRM candidates intersect hazards -> Calculate detour waypoint
            detour_wp = None
            if avoided:
                h = avoided[0]
                c_lat = h.get("latitude") or h.get("center_latitude") or ((start_lat + end_lat) / 2.0)
                c_lon = h.get("longitude") or h.get("center_longitude") or ((start_lon + end_lon) / 2.0)
                r_m = float(h.get("radius_meters") or (float(h.get("radius_km", 0.5)) * 1000.0))
                detour_wp = compute_detour_waypoint(
                    (start_lat, start_lon),
                    (end_lat, end_lon),
                    (c_lat, c_lon),
                    r_m,
                    clearance_factor=1.5,
                )

            if detour_wp:
                detour_coords = f"{start_lon},{start_lat};{detour_wp[1]},{detour_wp[0]};{end_lon},{end_lat}"
                detour_url = f"{settings.OSRM_BASE_URL}/route/v1/driving/{detour_coords}"
                try:
                    async with httpx.AsyncClient(timeout=settings.OSRM_TIMEOUT_SECONDS) as client:
                        detour_res = await client.get(
                            detour_url,
                            params={"overview": "full", "geometries": "geojson", "steps": "false"},
                        )
                        if detour_res.status_code == 200:
                            detour_data = detour_res.json()
                            if detour_data.get("code") == "Ok" and detour_data.get("routes"):
                                d_route = detour_data["routes"][0]
                                d_geom = d_route["geometry"]
                                d_safe, d_avoided, d_blocked = is_route_safe(d_geom)
                                if d_safe:
                                    d_dist_m = float(d_route["distance"])
                                    d_dur_s = float(d_route["duration"])
                                    res = {
                                        "distance_km": round(d_dist_m / 1000.0, 2),
                                        "duration_minutes": round(d_dur_s / 60.0, 2),
                                        "geometry": d_geom,
                                        "route_status": "rerouted",
                                        "avoided_hazards": avoided,
                                        "extra_distance_m": max(0.0, round(d_dist_m - primary_dist_m, 1)),
                                        "extra_eta_s": max(0.0, round(d_dur_s - primary_dur_s, 1)),
                                        "blocked_road_count": blocked,
                                        "original_route_geometry": primary_geom,
                                    }
                                    cls._route_cache[cache_key] = res
                                    return res
                                else:
                                    rejected_candidates.append({
                                        "type": "osrm_waypoint_detour",
                                        "geometry": d_geom,
                                        "intersected_hazards": len(d_avoided),
                                        "blocked_roads": d_blocked,
                                    })
                except Exception as exc:
                    logger.debug("osrm_detour_waypoint_failed", error=str(exc))

            if detour_wp:
                synth_geom = {
                    "type": "LineString",
                    "coordinates": [
                        [start_lon, start_lat],
                        [detour_wp[1], detour_wp[0]],
                        [end_lon, end_lat],
                    ],
                }
                synth_safe, s_avoided, s_blocked = is_route_safe(synth_geom)
                if synth_safe:
                    extra_dist = round(primary_dist_m * 0.25, 1)
                    extra_eta = round(primary_dur_s * 0.30, 1)
                    res = {
                        "distance_km": round((primary_dist_m + extra_dist) / 1000.0, 2),
                        "duration_minutes": round((primary_dur_s + extra_eta) / 60.0, 2),
                        "geometry": synth_geom,
                        "route_status": "rerouted",
                        "avoided_hazards": avoided,
                        "extra_distance_m": extra_dist,
                        "extra_eta_s": extra_eta,
                        "blocked_road_count": blocked,
                        "original_route_geometry": primary_geom,
                    }
                    cls._route_cache[cache_key] = res
                    return res
                else:
                    rejected_candidates.append({
                        "type": "synthetic_detour",
                        "geometry": synth_geom,
                        "intersected_hazards": len(s_avoided),
                        "blocked_roads": s_blocked,
                    })

            # Every candidate intersects hazards or road blocks -> NO SAFE ROUTE
            res = {
                "distance_km": None,
                "duration_minutes": None,
                "geometry": None,
                "route_status": "no_safe_route",
                "avoided_hazards": avoided,
                "extra_distance_m": 0.0,
                "extra_eta_s": 0.0,
                "blocked_road_count": blocked,
                "original_route_geometry": primary_geom,
                "rejected_candidates": rejected_candidates,
            }
            cls._route_cache[cache_key] = res
            return res

        # Case B: OSRM is offline / unreachable -> Haversine fallback with "unverified"
        direct_route = calculate_haversine_fallback(start_lat, start_lon, end_lat, end_lon)
        primary_geom = direct_route["geometry"]
        is_safe, avoided, blocked = is_route_safe(primary_geom)

        if is_safe:
            return {
                "distance_km": direct_route["distance_km"],
                "duration_minutes": direct_route["duration_minutes"],
                "geometry": primary_geom,
                "route_status": "unverified",
                "avoided_hazards": [],
                "extra_distance_m": 0.0,
                "extra_eta_s": 0.0,
                "blocked_road_count": 0,
                "original_route_geometry": primary_geom,
            }

        detour_wp = compute_detour_waypoint(
            (start_lat, start_lon),
            (end_lat, end_lon),
            (
                avoided[0].get("latitude") or avoided[0].get("center_latitude") or (start_lat + end_lat) / 2,
                avoided[0].get("longitude") or avoided[0].get("center_longitude") or (start_lon + end_lon) / 2,
            ),
            float(avoided[0].get("radius_meters") or 500.0),
        ) if avoided else ((start_lat + end_lat) / 2 + 0.005, (start_lon + end_lon) / 2 - 0.005)

        detour_geom = {
            "type": "LineString",
            "coordinates": [
                [start_lon, start_lat],
                [detour_wp[1], detour_wp[0]],
                [end_lon, end_lat],
            ],
        }
        base_dist_m = direct_route["distance_km"] * 1000.0
        extra_dist_m = round(base_dist_m * 0.25, 1)
        extra_eta_s = round(direct_route["duration_minutes"] * 60.0 * 0.3, 1)

        return {
            "distance_km": round((base_dist_m + extra_dist_m) / 1000.0, 2),
            "duration_minutes": round((direct_route["duration_minutes"] * 60.0 + extra_eta_s) / 60.0, 2),
            "geometry": detour_geom,
            "route_status": "unverified",
            "avoided_hazards": avoided,
            "extra_distance_m": extra_dist_m,
            "extra_eta_s": extra_eta_s,
            "blocked_road_count": blocked,
            "original_route_geometry": primary_geom,
        }

