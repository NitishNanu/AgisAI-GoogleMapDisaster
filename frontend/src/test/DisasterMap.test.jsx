import React from 'react';
import { describe, it, expect, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import DisasterMap from '../components/Map/DisasterMap';

// Mock Leaflet and react-leaflet components for jsdom
vi.mock('react-leaflet', () => ({
  MapContainer: ({ children }) => <div data-testid="map-container">{children}</div>,
  TileLayer: () => <div data-testid="tile-layer" />,
  Marker: ({ children }) => <div data-testid="marker">{children}</div>,
  Popup: ({ children }) => <div data-testid="popup">{children}</div>,
  Polyline: ({ positions, pathOptions }) => (
    <div
      data-testid="polyline"
      data-color={pathOptions?.color}
      data-dasharray={pathOptions?.dashArray}
      data-positions={JSON.stringify(positions)}
    />
  ),
  Circle: ({ children }) => <div data-testid="circle">{children}</div>,
  CircleMarker: ({ children }) => <div data-testid="circle-marker">{children}</div>,
  useMap: () => ({ flyToBounds: vi.fn() }),
}));

describe('DisasterMap Hazard-Aware Routing Component', () => {
  it('renders direct active route in sky-blue when route_status is safe', () => {
    const activeRoute = {
      route_status: 'safe',
      distance_km: 4.2,
      duration_minutes: 8.5,
      geometry: {
        type: 'LineString',
        coordinates: [
          [76.77, 30.74],
          [76.80, 30.74],
        ],
      },
    };

    render(<DisasterMap activeRoute={activeRoute} />);

    expect(screen.getByTestId('map-container')).toBeInTheDocument();
    expect(screen.queryByTestId('route-detour-badge')).not.toBeInTheDocument();

    const polylines = screen.getAllByTestId('polyline');
    expect(polylines.some((p) => p.getAttribute('data-color') === '#38bdf8')).toBe(true);
  });

  it('renders hazard detour badge and both original and safe routes when route_status is detour', () => {
    const activeRoute = {
      route_status: 'detour',
      distance_km: 5.8,
      duration_minutes: 12.0,
      extra_distance_m: 1600.0,
      extra_eta_s: 210.0,
      avoided_hazards: [{ id: 1, title: 'Sector 17 Chemical Incident' }],
      blocked_road_count: 1,
      original_route_geometry: {
        type: 'LineString',
        coordinates: [
          [76.77, 30.74],
          [76.783, 30.74],
          [76.80, 30.74],
        ],
      },
      geometry: {
        type: 'LineString',
        coordinates: [
          [76.77, 30.74],
          [76.77, 30.72],
          [76.80, 30.72],
          [76.80, 30.74],
        ],
      },
    };

    render(<DisasterMap activeRoute={activeRoute} />);

    // Detour badge must be visible with extra distance and ETA
    const badge = screen.getByTestId('route-detour-badge');
    expect(badge).toBeInTheDocument();
    expect(badge).toHaveTextContent(/Hazard Detour Active/i);
    expect(badge).toHaveTextContent(/\+1\.6 km/);
    expect(badge).toHaveTextContent(/\+4 min/);

    const polylines = screen.getAllByTestId('polyline');
    // Original blocked route in red dashed line (#ef4444)
    const originalLine = polylines.find((p) => p.getAttribute('data-color') === '#ef4444');
    expect(originalLine).toBeTruthy();
    expect(originalLine.getAttribute('data-dasharray')).toBe('6, 8');

    // Safe detour route in emerald solid line (#10b981)
    const detourLine = polylines.find((p) => p.getAttribute('data-color') === '#10b981');
    expect(detourLine).toBeTruthy();
    expect(detourLine.getAttribute('data-dasharray')).toBeNull();
  });

  it('renders blocked roads with red dashed polyline styling', () => {
    const roads = [
      {
        id: 2,
        name: 'Sector 17 - Sector 22 Link Road',
        start_latitude: 30.7399,
        start_longitude: 76.783,
        end_latitude: 30.7339,
        end_longitude: 76.7727,
        length_km: 1.2,
        congestion_factor: 1.0,
        is_blocked: true,
        blocked_reason: 'HAZARD_INTERSECTION',
      },
    ];

    render(<DisasterMap roads={roads} />);

    const polylines = screen.getAllByTestId('polyline');
    const blockedRoad = polylines.find((p) => p.getAttribute('data-color') === '#ef4444');
    expect(blockedRoad).toBeTruthy();
    expect(blockedRoad.getAttribute('data-dasharray')).toBe('8, 8');
  });
});
