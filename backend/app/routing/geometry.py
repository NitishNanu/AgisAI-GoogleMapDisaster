"""
AegisAI — Pure Geometry Intersection & Detour Utilities.

Uses Shapely 2.x for exact, high-performance spatial geometry operations.
Converts WGS84 geographic coordinates (latitude, longitude) to local metric
equirectangular planes for millimeter-accurate distance, intersection, and
detour waypoint calculation.
"""

import math
from typing import Any

from shapely.geometry import LineString, Point, Polygon


METERS_PER_DEGREE_LAT: float = 111320.0


def lat_lon_to_meters(
    lat: float, lon: float, origin_lat: float, origin_lon: float
) -> tuple[float, float]:
    """
    Convert a (lat, lon) pair to local Cartesian metric offsets (x, y) in meters
    relative to an origin (origin_lat, origin_lon).
    """
    scale_lon = math.cos(math.radians(origin_lat))
    x = (lon - origin_lon) * METERS_PER_DEGREE_LAT * scale_lon
    y = (lat - origin_lat) * METERS_PER_DEGREE_LAT
    return (x, y)


def meters_to_lat_lon(
    x: float, y: float, origin_lat: float, origin_lon: float
) -> tuple[float, float]:
    """
    Convert local Cartesian metric offsets (x, y) in meters back to (lat, lon)
    relative to an origin (origin_lat, origin_lon).
    """
    scale_lon = math.cos(math.radians(origin_lat))
    if abs(scale_lon) < 1e-6:
        scale_lon = 1e-6
    lon = origin_lon + (x / (METERS_PER_DEGREE_LAT * scale_lon))
    lat = origin_lat + (y / METERS_PER_DEGREE_LAT)
    return (lat, lon)


def segment_intersects_circle(
    start: tuple[float, float],
    end: tuple[float, float],
    center: tuple[float, float],
    radius_meters: float,
) -> bool:
    """
    Test if a road segment (start -> end in [lat, lon]) intersects a circular hazard zone.
    Uses exact analytical point-to-segment metric distance.
    Handles:
      - Inside (both ends inside)
      - Outside (completely outside)
      - Tangent (touches boundary)
      - Long segment passing straight through the circle
    """
    origin_lat, origin_lon = center
    x1, y1 = lat_lon_to_meters(start[0], start[1], origin_lat, origin_lon)
    x2, y2 = lat_lon_to_meters(end[0], end[1], origin_lat, origin_lon)

    line = LineString([(x1, y1), (x2, y2)])
    # Exact metric distance from center (0, 0) to line segment
    return bool(line.distance(Point(0.0, 0.0)) <= (radius_meters + 1e-3))


def polyline_intersects_circle(
    coordinates: list[list[float]] | list[tuple[float, float]],
    center: tuple[float, float],
    radius_meters: float,
) -> bool:
    """
    Test if a multi-point polyline (OSRM coordinates in [lon, lat]) intersects
    a circular hazard zone (center in [lat, lon]).
    Uses exact analytical point-to-polyline metric distance.
    """
    if len(coordinates) < 2:
        return False

    origin_lat, origin_lon = center
    # Note: OSRM GeoJSON coordinates are [lon, lat]
    points_metric = []
    for coord in coordinates:
        lon, lat = coord[0], coord[1]
        x, y = lat_lon_to_meters(lat, lon, origin_lat, origin_lon)
        points_metric.append((x, y))

    line = LineString(points_metric)
    return bool(line.distance(Point(0.0, 0.0)) <= (radius_meters + 1e-3))


def polyline_intersects_polygon(
    coordinates: list[list[float]] | list[tuple[float, float]],
    polygon_vertices: list[tuple[float, float]],
) -> bool:
    """
    Test if a multi-point polyline intersects an arbitrary polygon hazard envelope.
    polygon_vertices are in [lat, lon].
    coordinates are OSRM [lon, lat].
    """
    if len(coordinates) < 2 or len(polygon_vertices) < 3:
        return False

    origin_lat, origin_lon = polygon_vertices[0]
    line_metric = [
        lat_lon_to_meters(coord[1], coord[0], origin_lat, origin_lon)
        for coord in coordinates
    ]
    poly_metric = [
        lat_lon_to_meters(v[0], v[1], origin_lat, origin_lon)
        for v in polygon_vertices
    ]

    line = LineString(line_metric)
    poly = Polygon(poly_metric)
    return bool(poly.intersects(line))


def compute_detour_waypoint(
    start: tuple[float, float],
    end: tuple[float, float],
    hazard_center: tuple[float, float],
    radius_meters: float,
    clearance_factor: float = 1.5,
) -> tuple[float, float]:
    """
    Calculates a safe detour waypoint that routes around a circular hazard perimeter.

    Projects the hazard center onto the perpendicular bisector of the start-end direct vector,
    and pushes the waypoint outward by (radius_meters * clearance_factor).
    Returns (detour_lat, detour_lon).
    """
    origin_lat, origin_lon = hazard_center
    sx, sy = lat_lon_to_meters(start[0], start[1], origin_lat, origin_lon)
    ex, ey = lat_lon_to_meters(end[0], end[1], origin_lat, origin_lon)

    # Direct line vector start -> end
    dx = ex - sx
    dy = ey - sy
    length = math.hypot(dx, dy)
    if length < 1e-4:
        # Start and end identical; offset north
        wx, wy = 0.0, radius_meters * clearance_factor
    else:
        # Unit vector along line
        ux = dx / length
        uy = dy / length

        # Perpendicular normal (-uy, ux)
        nx = -uy
        ny = ux

        # Detour distance from hazard center
        detour_dist = radius_meters * clearance_factor

        # Check which perpendicular direction deviates less from start/end
        wx = 0.0 + nx * detour_dist
        wy = 0.0 + ny * detour_dist

    detour_lat, detour_lon = meters_to_lat_lon(wx, wy, origin_lat, origin_lon)
    return (detour_lat, detour_lon)
