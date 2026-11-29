import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, act, waitFor, fireEvent, within } from '@testing-library/react';
import Dashboard from '../pages/Dashboard';
import wsManager from '../services/websocketManager';

// Mock Leaflet Map to avoid jsdom canvas rendering errors
vi.mock('../components/Map/DisasterMap', () => ({
  default: () => <div data-testid="mock-disaster-map">Disaster Map Mock</div>,
}));

vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({
    token: 'mock-jwt-token',
    isAuthenticated: true,
    user: { id: 1, name: 'Commander Alpha', email: 'commander@aegis.local', role: 'COMMANDER' },
    hasRole: (roles) => roles.includes('COMMANDER') || roles.includes('ADMIN'),
  }),
  AuthProvider: ({ children }) => <div>{children}</div>,
}));

vi.mock('../services/disasterService', () => ({
  getDisasters: vi.fn().mockResolvedValue([
    { id: 1, title: 'Downtown Fire', disaster_type: 'FIRE', severity: 'HIGH', status: 'ACTIVE', latitude: 28.61, longitude: 77.20 }
  ]),
  updateDisaster: vi.fn().mockResolvedValue({}),
  getHospitals: vi.fn().mockResolvedValue([{ id: 1, name: 'City Hospital', capacity: 100, occupied: 20 }]),
  getShelters: vi.fn().mockResolvedValue([{ id: 1, name: 'North Shelter', capacity: 50, current_occupancy: 10 }]),
  getRescueTeams: vi.fn().mockResolvedValue([{ id: 1, team_name: 'Alpha Rescue', status: 'AVAILABLE', vehicle_type: 'FIRE_TRUCK' }]),
  getRecommendedRescueTeams: vi.fn().mockResolvedValue([]),
  getAssignments: vi.fn().mockResolvedValue([]),
  createAssignment: vi.fn().mockResolvedValue({}),
  getMissions: vi.fn().mockResolvedValue({ data: [] }),
  updateAssignmentStatus: vi.fn().mockResolvedValue({}),
}));

vi.mock('../services/simulationService', () => ({
  default: {
    getSimulationState: vi.fn().mockResolvedValue({
      status: 'RUNNING',
      current_tick: 5,
      is_running: true,
      active_incidents: 1,
    }),
    getCitySnapshot: vi.fn().mockResolvedValue({
      tick_count: 5,
      safe_citizens: 120,
      endangered_citizens: 20,
      evacuating_citizens: 10,
      injured_citizens: 0,
      rescued_citizens: 0,
      active_disasters_count: 1,
      citizens: [],
      buildings: [],
    }),
    getSimulationEvents: vi.fn().mockResolvedValue([]),
    getReplayHistory: vi.fn().mockResolvedValue([
      { tick: 2, timestamp: '2026-11-28T06:00:00Z', safe_citizens: 130, endangered_citizens: 10, injured_citizens: 0, damaged_buildings: 0, active_incidents: 1, summary: {} },
      { tick: 5, timestamp: '2026-11-28T06:01:00Z', safe_citizens: 120, endangered_citizens: 20, injured_citizens: 0, damaged_buildings: 0, active_incidents: 1, summary: {} },
    ]),
    seekReplayTick: vi.fn().mockImplementation((tick) => Promise.resolve({
      tick,
      timestamp: '2026-11-28T06:00:00Z',
      safe_citizens: 130,
      endangered_citizens: 10,
      injured_citizens: 0,
      damaged_buildings: 0,
      active_incidents: 1,
      state_snapshot: {
        tick_count: tick,
        status: 'RUNNING',
        safe_citizens: 130,
        endangered_citizens: 10,
        injured_citizens: 0,
        evacuating_citizens: 5,
        rescued_citizens: 5,
        active_disasters_count: 1,
        citizens: [],
        buildings: [],
      },
    })),
    getCheckpoints: vi.fn().mockResolvedValue([]),
    createCheckpoint: vi.fn().mockResolvedValue({ name: 'checkpoint', tick: 5 }),
    getReplayStats: vi.fn().mockResolvedValue({ max_snapshots: 200, current_snapshots: 2 }),
  },
}));

vi.mock('../services/predictionService', () => ({
  default: {
    getPredictiveDashboard: vi.fn().mockResolvedValue({ data: null }),
  },
}));

vi.mock('../services/incidentService', () => ({
  default: {
    generateIAP: vi.fn().mockResolvedValue({}),
    getIncidents: vi.fn().mockResolvedValue([]),
  },
}));

vi.mock('../services/scenarioService', () => ({
  default: {
    getPresets: vi.fn().mockResolvedValue([]),
    validateScenario: vi.fn().mockResolvedValue({ is_valid: true, errors: [] }),
    previewScenario: vi.fn().mockResolvedValue(null),
    listScenarios: vi.fn().mockResolvedValue([]),
  },
  scenarioService: {
    getPresets: vi.fn().mockResolvedValue([]),
    validateScenario: vi.fn().mockResolvedValue({ is_valid: true, errors: [] }),
    previewScenario: vi.fn().mockResolvedValue(null),
    listScenarios: vi.fn().mockResolvedValue([]),
  },
}));

vi.mock('../services/aiDecisionService', () => {
  const mockSvc = {
    listDecisions: vi.fn().mockResolvedValue([]),
    getPendingDecisions: vi.fn().mockResolvedValue([]),
    getDecisionHistory: vi.fn().mockResolvedValue([]),
    generateDecisions: vi.fn().mockResolvedValue({}),
    approveDecision: vi.fn().mockResolvedValue({}),
    rejectDecision: vi.fn().mockResolvedValue({}),
    executeDecision: vi.fn().mockResolvedValue({}),
    getExplanation: vi.fn().mockResolvedValue({}),
  };
  return {
    default: mockSvc,
    aiDecisionService: mockSvc,
  };
});

vi.mock('../services/analyticsService', () => {
  const mockAnalytics = {
    getDashboardMetrics: vi.fn().mockResolvedValue({
      total_incidents: 5,
      active_incidents: 1,
      resolved_incidents: 4,
      total_missions: 3,
      avg_response_time_minutes: 12.4,
      total_citizens_rescued: 45,
    }),
    getIncidentsByType: vi.fn().mockResolvedValue([]),
    getIncidentsBySeverity: vi.fn().mockResolvedValue([]),
    getIncidentsByStatus: vi.fn().mockResolvedValue([]),
    getResourceUtilization: vi.fn().mockResolvedValue({}),
    getHospitalAudit: vi.fn().mockResolvedValue([]),
    getHistoricalAARs: vi.fn().mockResolvedValue([]),
    getIncidentAAR: vi.fn().mockResolvedValue({}),
    exportIncidentsCSV: vi.fn().mockResolvedValue(new Blob(['csv'])),
    exportTelemetryCsv: vi.fn().mockResolvedValue(new Blob(['csv'])),
  };
  return {
    default: mockAnalytics,
    analyticsService: mockAnalytics,
  };
});

describe('Dashboard Component Smoke & Multi-Panel Navigation Tests', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('smoke test: renders Dashboard with mocked services and mounts without throwing', async () => {
    render(<Dashboard />);

    await waitFor(() => {
      expect(screen.getByTestId('mock-disaster-map')).toBeInTheDocument();
    });
    expect(screen.getByText(/AegisAI/i)).toBeInTheDocument();
    expect(screen.getByText(/Active Incidents/i)).toBeInTheDocument();
  });

  it('navigates seamlessly across all sidebar tabs and renders child panels with zero errors', async () => {
    render(<Dashboard />);

    await waitFor(() => {
      expect(screen.getByTestId('mock-disaster-map')).toBeInTheDocument();
    });

    const nav = screen.getByRole('navigation');

    // 1. Missions tab
    const missionsBtn = within(nav).getByRole('button', { name: /missions/i });
    fireEvent.click(missionsBtn);
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /Active Mission Control/i })).toBeInTheDocument();
    });

    // 2. AI Decisions tab
    const decisionsBtn = within(nav).getByRole('button', { name: /ai decisions/i });
    fireEvent.click(decisionsBtn);
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /AI Tactical Decision Review/i })).toBeInTheDocument();
    });

    // 3. Scenario Studio tab
    const scenarioBtn = within(nav).getByRole('button', { name: /scenario studio/i });
    fireEvent.click(scenarioBtn);
    await waitFor(() => {
      expect(screen.getByText(/Design & launch custom scenarios/i)).toBeInTheDocument();
    });

    // 4. Digital Twin tab
    const simBtn = within(nav).getByRole('button', { name: /digital twin/i });
    fireEvent.click(simBtn);
    await waitFor(() => {
      expect(screen.getByText(/Simulation Timeline Scrubber/i)).toBeInTheDocument();
    });

    // 5. Predictive AI tab
    const predBtn = within(nav).getByRole('button', { name: /predictive ai/i });
    fireEvent.click(predBtn);
    await waitFor(() => {
      expect(screen.getByText(/Disaster forecasting & triage/i)).toBeInTheDocument();
    });

    // 6. Analytics tab
    const analyticsBtn = within(nav).getByRole('button', { name: /analytics/i });
    fireEvent.click(analyticsBtn);
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /Operational Analytics/i })).toBeInTheDocument();
    });

    // 7. Resources tab
    const resourcesBtn = within(nav).getByRole('button', { name: /resources/i });
    fireEvent.click(resourcesBtn);
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /Resources/i })).toBeInTheDocument();
      expect(screen.getByText(/City Hospital/i)).toBeInTheDocument();
    });

    // 8. Settings tab
    const settingsBtn = within(nav).getByRole('button', { name: /settings/i });
    fireEvent.click(settingsBtn);
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /System Settings/i })).toBeInTheDocument();
    });
  });

  it('replay mode isolation: live websocket ticks do not update the view while replay mode is on', async () => {
    render(<Dashboard />);

    await waitFor(() => {
      expect(screen.getByTestId('mock-disaster-map')).toBeInTheDocument();
    });

    const nav = screen.getByRole('navigation');

    // 1. Switch to Simulation tab so the ReplayScrubberPanel is rendered
    const simTabBtn = within(nav).getByRole('button', { name: /digital twin/i });
    fireEvent.click(simTabBtn);

    // 2. Locate timeline scrubber and scrub to Tick #2
    await waitFor(() => {
      expect(screen.getByText(/Simulation Timeline Scrubber/i)).toBeInTheDocument();
    });

    const slider = await screen.findByRole('slider');
    fireEvent.change(slider, { target: { value: '2' } });

    // Verify Replay Banner appears for Tick #2
    await waitFor(() => {
      expect(screen.getByText(/REPLAY — not live \(Tick #2\)/i)).toBeInTheDocument();
    });

    // 4. Send a live SIMULATION_TICK WebSocket frame for Tick #99
    act(() => {
      wsManager.handleIncomingMessage({
        event: 'SIMULATION_TICK',
        data: {
          tick: 99,
          safe_citizens: 50,
          endangered_citizens: 90,
          evacuating_citizens: 10,
          injured_citizens: 10,
          rescued_citizens: 0,
          disasters_count: 5,
        },
      });
    });

    // Verify the replay view is still preserved at Tick #2 and was NOT overwritten by live tick 99
    expect(screen.getByText(/REPLAY — not live \(Tick #2\)/i)).toBeInTheDocument();
    expect(screen.queryByText(/Tick #99/i)).not.toBeInTheDocument();

    // 5. Click 'Return to live' to restore live mode
    const returnToLiveBtn = screen.getByTestId('dashboard-return-to-live-btn');
    fireEvent.click(returnToLiveBtn);

    // Verify Replay banner disappears
    await waitFor(() => {
      expect(screen.queryByText(/REPLAY — not live/i)).not.toBeInTheDocument();
    });
  });
});
