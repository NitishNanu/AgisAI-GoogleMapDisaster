import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import BlackboardModal from '../components/Disaster/BlackboardModal';

const mockBlackboardService = vi.hoisted(() => ({
  getBlackboardMessages: vi.fn(),
  runBlackboardRound: vi.fn(),
}));

vi.mock('../services/blackboardService', () => ({
  default: mockBlackboardService,
  blackboardService: mockBlackboardService,
}));

const mockIncident = {
  id: 101,
  title: 'Sector 17 Commercial Complex Fire',
  disaster_type: 'FIRE',
  severity: 'CRITICAL',
};

const mockDeliberationMessages = [
  {
    id: 1,
    incident_id: 101,
    agent_name: 'DispatcherAgent',
    round_number: 1,
    message_type: 'RESOURCE_PROPOSAL',
    status: 'PROPOSED',
    content: {
      selected_team_id: 12,
      team_name: 'Engine Company 4',
      team_type: 'FIRE_TRUCK',
      distance_km: 2.4,
      estimated_eta_seconds: 360,
      solver_method: 'scipy_lsa',
      rationale: 'Optimal Hungarian bipartite assignment matches Engine Company 4 at 2.4 km.',
    },
  },
  {
    id: 2,
    incident_id: 101,
    agent_name: 'MedicalAgent',
    round_number: 1,
    message_type: 'MEDICAL_ASSESSMENT',
    status: 'VERIFIED',
    content: {
      recommended_hospital_id: 5,
      hospital_name: 'City Trauma Center',
      available_beds: 42,
      available_icu: 12,
      capacity_status: 'OPTIMAL',
      rationale: 'City Trauma Center verified with 12 available ICU beds.',
    },
  },
  {
    id: 3,
    incident_id: 101,
    agent_name: 'GeospatialAgent',
    round_number: 1,
    message_type: 'GEOSPATIAL_ANALYSIS',
    status: 'WARNING',
    content: {
      hazard_radius_meters: 850,
      blocked_roads_detected: 2,
      safe_ingress_corridor: 'Corridor-Alpha-45deg',
      detour_required: true,
      rationale: 'Hazard envelope blocks Sector 17 North Avenue; detour via Corridor-Alpha-45deg required.',
    },
  },
  {
    id: 4,
    incident_id: 101,
    agent_name: 'CommanderAgent',
    round_number: 1,
    message_type: 'COMMAND_SYNTHESIS',
    status: 'SYNTHESIZED',
    content: {
      proposed_decision_id: 99,
      status: 'REVIEW_REQUIRED',
      conflict_resolutions: [
        'Hazard envelope intersects direct transit: enforced tactical detour via Corridor-Alpha-45deg.',
      ],
      directive: 'Deploy Engine Company 4 via Corridor-Alpha-45deg; transport casualties to City Trauma Center.',
      rationale: 'Commander formulated tactical response decision #99 after cross-agent deliberation.',
    },
  },
];

describe('BlackboardModal Component', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders nothing when isOpen is false', () => {
    const { container } = render(
      <BlackboardModal isOpen={false} incident={mockIncident} onClose={vi.fn()} />
    );
    expect(container.firstChild).toBeNull();
  });

  it('loads and renders multi-agent deliberation messages when opened', async () => {
    mockBlackboardService.getBlackboardMessages.mockResolvedValueOnce(mockDeliberationMessages);

    render(
      <BlackboardModal isOpen={true} incident={mockIncident} onClose={vi.fn()} />
    );

    await waitFor(() => {
      expect(screen.getByText(/Multi-Agent Coordination Blackboard/i)).toBeInTheDocument();
      expect(screen.getByText(/Dispatcher Agent/i)).toBeInTheDocument();
      expect(screen.getByText(/Medical Agent/i)).toBeInTheDocument();
      expect(screen.getByText(/Geospatial Agent/i)).toBeInTheDocument();
      expect(screen.getByText(/Commander Agent/i)).toBeInTheDocument();
    });

    expect(screen.getAllByText(/Engine Company 4/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText(/City Trauma Center/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText(/Corridor-Alpha-45deg/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText(/Decision #99/i).length).toBeGreaterThanOrEqual(1);
  });

  it('triggers coordination round on button click and displays updated feed', async () => {
    mockBlackboardService.getBlackboardMessages.mockResolvedValueOnce([]);
    mockBlackboardService.runBlackboardRound.mockResolvedValueOnce({
      incident_id: 101,
      round_number: 1,
      messages: mockDeliberationMessages,
    });

    render(
      <BlackboardModal isOpen={true} incident={mockIncident} onClose={vi.fn()} />
    );

    await waitFor(() => {
      expect(screen.getByText(/No agent deliberation messages posted yet/i)).toBeInTheDocument();
    });

    const runBtn = screen.getByTestId('run-blackboard-btn');
    fireEvent.click(runBtn);

    await waitFor(() => {
      expect(mockBlackboardService.runBlackboardRound).toHaveBeenCalledWith(101);
      expect(screen.getByText(/Dispatcher Agent/i)).toBeInTheDocument();
    });
  });

  it('calls onReviewInDecisions when Review in AI Decisions button is clicked', async () => {
    mockBlackboardService.getBlackboardMessages.mockResolvedValueOnce(mockDeliberationMessages);
    const onReviewInDecisions = vi.fn();

    render(
      <BlackboardModal
        isOpen={true}
        incident={mockIncident}
        onClose={vi.fn()}
        onReviewInDecisions={onReviewInDecisions}
      />
    );

    await waitFor(() => {
      expect(screen.getByTestId('review-in-decisions-btn')).toBeInTheDocument();
    });

    const reviewBtn = screen.getByTestId('review-in-decisions-btn');
    fireEvent.click(reviewBtn);

    expect(onReviewInDecisions).toHaveBeenCalledWith(99);
  });
});
