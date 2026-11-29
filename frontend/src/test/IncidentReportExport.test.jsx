import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import Dashboard from '../pages/Dashboard';
import api from '../services/api';

vi.mock('../components/Map/DisasterMap', () => ({
  default: () => <div data-testid="mock-disaster-map">Disaster Map Mock</div>,
}));

vi.mock('../services/api', () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
    put: vi.fn(),
    delete: vi.fn(),
  },
}));

vi.mock('../services/websocketManager', () => {
  const mockWs = {
    connect: vi.fn(),
    disconnect: vi.fn(),
    on: vi.fn(() => vi.fn()),
    off: vi.fn(),
    subscribe: vi.fn(() => vi.fn()),
    onStatusChange: vi.fn((cb) => {
      if (typeof cb === 'function') cb('connected');
      return vi.fn();
    }),
    getStatus: vi.fn(() => 'connected'),
    send: vi.fn(),
  };
  return {
    default: mockWs,
    wsManager: mockWs,
  };
});

vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({
    user: { id: 1, email: 'commander@aegis.local', role: 'COMMANDER' },
    token: 'mock-jwt-token',
    hasRole: (roles) => roles.includes('COMMANDER'),
  }),
  AuthProvider: ({ children }) => <div>{children}</div>,
}));

describe('Incident Report Export Button & Actions', () => {
  const mockDisasters = [
    {
      id: 101,
      title: 'Sector 17 Chemical Incident',
      disaster_type: 'HAZMAT',
      severity: 'CRITICAL',
      status: 'ACTIVE',
      latitude: 30.7399,
      longitude: 76.7830,
      affected_radius_meters: 850.0,
    },
  ];

  beforeEach(() => {
    vi.clearAllMocks();

    api.get.mockImplementation((url) => {
      if (url.includes('/incidents/101/report.pdf')) {
        return Promise.resolve({
          data: new Blob(['%PDF-1.4 mock content'], { type: 'application/pdf' }),
          headers: { 'content-type': 'application/pdf' },
        });
      }
      if (url === '/incidents' || url.includes('/incidents?') || url === '/disasters' || url.includes('/disasters?')) {
        return Promise.resolve({
          data: {
            data: mockDisasters,
          },
        });
      }
      if (url.includes('/hospitals')) {
        return Promise.resolve({ data: { data: [{ id: 1, name: 'PGIMER Trauma Center', capacity: 100, occupied: 25 }] } });
      }
      if (url.includes('/simulation/state')) {
        return Promise.resolve({ data: { data: { tick: 1, safe_citizens: 120 } } });
      }
      return Promise.resolve({ data: { data: [] } });
    });

    window.URL.createObjectURL = vi.fn(() => 'blob:http://localhost/mock-uuid');
    window.URL.revokeObjectURL = vi.fn();
  });

  it('renders Export ICS Report button when disaster is selected by authorized role', async () => {
    render(<Dashboard />);

    await waitFor(() => {
      expect(screen.getByText(/Sector 17 Chemical Incident/i)).toBeInTheDocument();
    });

    // Select the incident
    fireEvent.click(screen.getByText(/Sector 17 Chemical Incident/i));

    await waitFor(() => {
      expect(screen.getByTestId('export-ics-report-btn')).toBeInTheDocument();
      expect(screen.getByText(/Export Incident Report \(PDF\)/i)).toBeInTheDocument();
    });
  });

  it('triggers authenticated blob download when Export ICS-201/204 PDF is clicked', async () => {
    render(<Dashboard />);

    await waitFor(() => {
      expect(screen.getByText(/Sector 17 Chemical Incident/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText(/Sector 17 Chemical Incident/i));

    const exportBtn = await screen.findByTestId('export-ics-report-btn');
    fireEvent.click(exportBtn);

    await waitFor(() => {
      expect(api.get).toHaveBeenCalledWith(
        '/incidents/101/report.pdf',
        expect.objectContaining({ responseType: 'blob' })
      );
      expect(window.URL.createObjectURL).toHaveBeenCalled();
    });
  });
});
