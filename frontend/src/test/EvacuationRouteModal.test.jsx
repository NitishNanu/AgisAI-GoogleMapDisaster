import React from 'react';
import { describe, it, expect, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import DisasterMap from '../components/Map/DisasterMap';

// Mock react-leaflet components for JSDOM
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

describe('Evacuation Route & Hazard Overlay Views', () => {
  it('renders "clear" route in sky blue without detour badge', () => {
    const route = {
      route_status: 'clear',
      distance_km: 3.2,
      duration_minutes: 6.0,
      geometry: {
        type: 'LineString',
        coordinates: [
          [76.77, 30.74],
          [76.79, 30.74],
        ],
      },
    };

    render(<DisasterMap activeRoute={route} />);
    expect(screen.getByTestId('map-container')).toBeInTheDocument();
    expect(screen.queryByTestId('route-detour-badge')).not.toBeInTheDocument();
    expect(screen.queryByTestId('route-no-safe-route-badge')).not.toBeInTheDocument();

    const polylines = screen.getAllByTestId('polyline');
    expect(polylines.some((p) => p.getAttribute('data-color') === '#38bdf8')).toBe(true);
  });

  it('renders "rerouted" status with detour badge and dashed red original path', () => {
    const route = {
      route_status: 'rerouted',
      distance_km: 4.8,
      duration_minutes: 10.5,
      extra_distance_m: 1200.0,
      extra_eta_s: 180.0,
      avoided_hazards: [{ id: 1, title: 'Sector 17 Commercial Fire' }],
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
        ],
      },
    };

    render(<DisasterMap activeRoute={route} />);
    expect(screen.getByTestId('route-detour-badge')).toBeInTheDocument();
    expect(screen.getByText(/Hazard Detour Active/i)).toBeInTheDocument();

    const polylines = screen.getAllByTestId('polyline');
    expect(polylines.some((p) => p.getAttribute('data-color') === '#ef4444')).toBe(true);
    expect(polylines.some((p) => p.getAttribute('data-color') === '#10b981')).toBe(true);
  });

  it('renders "no_safe_route" with danger badge and shows original path in dashed red', () => {
    const route = {
      route_status: 'no_safe_route',
      distance_km: null,
      duration_minutes: null,
      geometry: null,
      original_route_geometry: {
        type: 'LineString',
        coordinates: [
          [76.77, 30.74],
          [76.783, 30.74],
          [76.80, 30.74],
        ],
      },
      rejected_candidates: [
        { type: 'primary', intersected_hazards: 1, blocked_roads: 1 },
      ],
    };

    render(<DisasterMap activeRoute={route} />);
    expect(screen.getByTestId('route-no-safe-route-badge')).toBeInTheDocument();
    expect(screen.getByText(/No Safe Route Available/i)).toBeInTheDocument();
    expect(screen.getByText(/All candidate corridors cross active hazard zones/i)).toBeInTheDocument();

    const polylines = screen.getAllByTestId('polyline');
    expect(polylines.some((p) => p.getAttribute('data-color') === '#ef4444')).toBe(true);
  });

  it('renders "unverified" status with amber warning badge', () => {
    const route = {
      route_status: 'unverified',
      distance_km: 3.5,
      duration_minutes: 7.0,
      geometry: {
        type: 'LineString',
        coordinates: [
          [76.77, 30.74],
          [76.80, 30.74],
        ],
      },
    };

    render(<DisasterMap activeRoute={route} />);
    expect(screen.getByTestId('route-unverified-badge')).toBeInTheDocument();
    expect(screen.getByText(/Unverified Route/i)).toBeInTheDocument();

    const polylines = screen.getAllByTestId('polyline');
    expect(polylines.some((p) => p.getAttribute('data-color') === '#f59e0b')).toBe(true);
  });
});
