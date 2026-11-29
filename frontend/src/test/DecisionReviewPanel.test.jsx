import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import DecisionReviewPanel from '../components/AIDecisions/DecisionReviewPanel';
import { aiDecisionService } from '../services/aiDecisionService';

const mockUser = { role: 'COMMANDER' };

vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({
    user: mockUser,
    token: 'test-token',
    hasRole: (roles) => roles.includes(mockUser.role),
    isAuthenticated: true,
  }),
}));

vi.mock('../services/aiDecisionService', () => ({
  aiDecisionService: {
    listDecisions: vi.fn(),
    generateDecisions: vi.fn(),
    approveDecision: vi.fn(),
    rejectDecision: vi.fn(),
    executeDecision: vi.fn(),
    getExplanation: vi.fn(),
  },
}));

describe('DecisionReviewPanel Component', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders header, title, and filter pills correctly', async () => {
    aiDecisionService.listDecisions.mockResolvedValueOnce({
      data: { items: [], total: 0 },
    });

    render(<DecisionReviewPanel />);

    expect(screen.getByText(/AI Tactical Decision Review/i)).toBeInTheDocument();
    expect(screen.getByText(/Human-in-the-Loop decision review/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Generate Decisions/i })).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /^ALL$/i })).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /REVIEW REQUIRED/i })).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /^APPROVED$/i })).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /^EXECUTED$/i })).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /^REJECTED$/i })).toBeInTheDocument();
    });
  });

  it('renders empty state when no decisions exist', async () => {
    aiDecisionService.listDecisions.mockResolvedValueOnce({
      data: { items: [], total: 0 },
    });

    render(<DecisionReviewPanel />);

    await waitFor(() => {
      expect(screen.getByText(/No AI Decisions Pending/i)).toBeInTheDocument();
    });
  });

  it('renders decision cards with priority, action directive, and metrics when data is present', async () => {
    const mockDecisions = [
      {
        id: 101,
        decision_uuid: 'dec-101-uuid',
        priority: 'CRITICAL',
        status: 'REVIEW_REQUIRED',
        decision_type: 'MASS_CASUALTY_TRIAGE',
        policy_name: 'OPTIMIZED',
        confidence: 0.94,
        score: 0.88,
        action: { directive: 'Dispatch 2 triage ambulances to Sector 17' },
        reasoning: ['Casualty count exceeded threshold', 'Hospital ICU load at 40%'],
      },
    ];

    aiDecisionService.listDecisions.mockResolvedValueOnce({
      data: { items: mockDecisions, total: 1 },
    });

    render(<DecisionReviewPanel />);

    await waitFor(() => {
      expect(screen.getByText(/MASS_CASUALTY_TRIAGE/i)).toBeInTheDocument();
      expect(screen.getByText(/CRITICAL/i)).toBeInTheDocument();
      expect(screen.getByText(/REVIEW_REQUIRED/i)).toBeInTheDocument();
      expect(screen.getByText(/94%/i)).toBeInTheDocument();
      expect(screen.getByText(/88%/i)).toBeInTheDocument();
      expect(screen.getByText(/Dispatch 2 triage ambulances to Sector 17/i)).toBeInTheDocument();
      expect(screen.getByText(/Casualty count exceeded threshold/i)).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /Approve & Dispatch/i })).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /✕ Reject/i })).toBeInTheDocument();
    });
  });

  it('handles error state and allows retry', async () => {
    aiDecisionService.listDecisions.mockRejectedValueOnce(new Error('PostgreSQL connection failed'));

    render(<DecisionReviewPanel />);

    await waitFor(() => {
      expect(screen.getByText(/Error loading decisions:/i)).toBeInTheDocument();
      expect(screen.getByText(/PostgreSQL connection failed/i)).toBeInTheDocument();
    });

    // Mock success for retry
    aiDecisionService.listDecisions.mockResolvedValueOnce({
      data: { items: [], total: 0 },
    });

    const retryBtn = screen.getByRole('button', { name: /Retry/i });
    fireEvent.click(retryBtn);

    await waitFor(() => {
      expect(screen.queryByText(/PostgreSQL connection failed/i)).not.toBeInTheDocument();
      expect(screen.getByText(/No AI Decisions Pending/i)).toBeInTheDocument();
    });
  });

  describe('Role-based access guards (ADMIN, COMMANDER, DISPATCHER, RESPONDER, CITIZEN)', () => {
    const sampleDecisions = [
      {
        id: 201,
        decision_uuid: 'dec-review-201',
        status: 'REVIEW_REQUIRED',
        priority: 'HIGH',
        decision_type: 'RESOURCE_ALLOCATION',
        confidence: 0.92,
        score: 0.85,
        action: { directive: 'Deploy 2 engines' },
        reasoning: ['Structure fire imminent'],
      },
      {
        id: 202,
        decision_uuid: 'dec-exec-202',
        status: 'APPROVED',
        priority: 'CRITICAL',
        decision_type: 'EVACUATION_ROUTING',
        confidence: 0.96,
        score: 0.90,
        action: { directive: 'Evacuate Sector 9' },
        reasoning: ['Flash flood warning active'],
      },
    ];

    it('role DISPATCHER: cannot review (shows clearance warning) but can execute approved decisions', async () => {
      mockUser.role = 'DISPATCHER';
      aiDecisionService.listDecisions.mockResolvedValueOnce({
        data: { items: sampleDecisions, total: 2 },
      });

      render(<DecisionReviewPanel />);

      await waitFor(() => {
        expect(screen.getByText(/Deploy 2 engines/i)).toBeInTheDocument();
      });

      // Cannot review: review buttons hidden, warning visible
      expect(screen.queryByRole('button', { name: /Approve & Dispatch/i })).not.toBeInTheDocument();
      expect(screen.queryByRole('button', { name: /✕ Reject/i })).not.toBeInTheDocument();
      expect(screen.getByText(/Commander clearance required to review/i)).toBeInTheDocument();

      // Can execute approved decision
      expect(screen.getByRole('button', { name: /🚀 Execute Mission/i })).toBeInTheDocument();
    });

    it('role COMMANDER: can review (shows approve & reject buttons) and can execute approved decisions', async () => {
      mockUser.role = 'COMMANDER';
      aiDecisionService.listDecisions.mockResolvedValueOnce({
        data: { items: sampleDecisions, total: 2 },
      });

      render(<DecisionReviewPanel />);

      await waitFor(() => {
        expect(screen.getByText(/Deploy 2 engines/i)).toBeInTheDocument();
      });

      // Can review
      expect(screen.getByRole('button', { name: /Approve & Dispatch/i })).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /✕ Reject/i })).toBeInTheDocument();
      expect(screen.queryByText(/Commander clearance required to review/i)).not.toBeInTheDocument();

      // Can execute
      expect(screen.getByRole('button', { name: /🚀 Execute Mission/i })).toBeInTheDocument();
    });

    it('role ADMIN: can review (shows approve & reject buttons) and can execute approved decisions', async () => {
      mockUser.role = 'ADMIN';
      aiDecisionService.listDecisions.mockResolvedValueOnce({
        data: { items: sampleDecisions, total: 2 },
      });

      render(<DecisionReviewPanel />);

      await waitFor(() => {
        expect(screen.getByText(/Deploy 2 engines/i)).toBeInTheDocument();
      });

      // Can review
      expect(screen.getByRole('button', { name: /Approve & Dispatch/i })).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /✕ Reject/i })).toBeInTheDocument();

      // Can execute
      expect(screen.getByRole('button', { name: /🚀 Execute Mission/i })).toBeInTheDocument();
    });

    it('role RESPONDER: cannot review (shows clearance warning) and cannot execute approved decisions', async () => {
      mockUser.role = 'RESPONDER';
      aiDecisionService.listDecisions.mockResolvedValueOnce({
        data: { items: sampleDecisions, total: 2 },
      });

      render(<DecisionReviewPanel />);

      await waitFor(() => {
        expect(screen.getByText(/Deploy 2 engines/i)).toBeInTheDocument();
      });

      // Cannot review
      expect(screen.queryByRole('button', { name: /Approve & Dispatch/i })).not.toBeInTheDocument();
      expect(screen.queryByRole('button', { name: /✕ Reject/i })).not.toBeInTheDocument();
      expect(screen.getByText(/Commander clearance required to review/i)).toBeInTheDocument();

      // Cannot execute
      expect(screen.queryByRole('button', { name: /🚀 Execute Mission/i })).not.toBeInTheDocument();
    });

    it('role CITIZEN: cannot review (shows clearance warning) and cannot execute approved decisions', async () => {
      mockUser.role = 'CITIZEN';
      aiDecisionService.listDecisions.mockResolvedValueOnce({
        data: { items: sampleDecisions, total: 2 },
      });

      render(<DecisionReviewPanel />);

      await waitFor(() => {
        expect(screen.getByText(/Deploy 2 engines/i)).toBeInTheDocument();
      });

      // Cannot review
      expect(screen.queryByRole('button', { name: /Approve & Dispatch/i })).not.toBeInTheDocument();
      expect(screen.queryByRole('button', { name: /✕ Reject/i })).not.toBeInTheDocument();
      expect(screen.getByText(/Commander clearance required to review/i)).toBeInTheDocument();

      // Cannot execute
      expect(screen.queryByRole('button', { name: /🚀 Execute Mission/i })).not.toBeInTheDocument();
    });

    it('every button shown for a role maps to an endpoint that role can call', async () => {
      const roleEndpointPermissions = {
        ADMIN: ['/generate', '/approve', '/reject', '/modify', '/execute'],
        COMMANDER: ['/generate', '/approve', '/reject', '/modify', '/execute'],
        DISPATCHER: ['/generate', '/execute'],
        RESPONDER: [],
        CITIZEN: [],
      };

      for (const [role, allowedEndpoints] of Object.entries(roleEndpointPermissions)) {
        mockUser.role = role;
        aiDecisionService.listDecisions.mockResolvedValueOnce({
          data: { items: sampleDecisions, total: 2 },
        });

        const { unmount } = render(<DecisionReviewPanel />);

        await waitFor(() => {
          expect(screen.getByText(/Deploy 2 engines/i)).toBeInTheDocument();
        });

        const hasGenerateBtn = Boolean(screen.queryByRole('button', { name: /Generate Decisions/i }));
        const hasApproveBtn = Boolean(screen.queryByRole('button', { name: /Approve & Dispatch/i }));
        const hasRejectBtn = Boolean(screen.queryByRole('button', { name: /✕ Reject/i }));
        const hasExecuteBtn = Boolean(screen.queryByRole('button', { name: /🚀 Execute Mission/i }));

        if (hasGenerateBtn) {
          expect(allowedEndpoints).toContain('/generate');
        } else {
          expect(allowedEndpoints).not.toContain('/generate');
        }

        if (hasApproveBtn) {
          expect(allowedEndpoints).toContain('/approve');
        } else {
          expect(allowedEndpoints).not.toContain('/approve');
        }

        if (hasRejectBtn) {
          expect(allowedEndpoints).toContain('/reject');
        } else {
          expect(allowedEndpoints).not.toContain('/reject');
        }

        if (hasExecuteBtn) {
          expect(allowedEndpoints).toContain('/execute');
        } else {
          expect(allowedEndpoints).not.toContain('/execute');
        }

        unmount();
      }
    });
  });
});
