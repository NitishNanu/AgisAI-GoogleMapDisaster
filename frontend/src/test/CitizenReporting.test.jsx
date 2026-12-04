import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";

import ReportIncidentModal from "../components/Disaster/ReportIncidentModal";
import IncidentFeedbackPanel from "../components/Disaster/IncidentFeedbackPanel";
import Sidebar from "../components/Layout/Sidebar";
import incidentService from "../services/incidentService";

const mockAuthState = {
    isAuthenticated: true,
    user: { id: 10, name: "Riya Citizen", email: "riya@citizen.test", role: "CITIZEN" },
    role: "CITIZEN",
    logout: vi.fn(),
    hasRole: (roles) => roles.includes("CITIZEN"),
};

vi.mock("../context/AuthContext", () => ({
    useAuth: () => mockAuthState,
}));

vi.mock("../services/incidentService", () => ({
    default: {
        createIncident: vi.fn(),
        getIncidentUpdates: vi.fn(),
        addIncidentUpdate: vi.fn(),
        getFieldIntelligence: vi.fn(),
        verifyIncidentUpdate: vi.fn(),
        getEscalationProposals: vi.fn(),
        resolveEscalationProposal: vi.fn(),
    },
}));

vi.mock("../services/websocketManager", () => ({
    default: {
        getStatus: () => "CONNECTED",
        onStatusChange: () => () => {},
        subscribe: () => () => {},
    },
}));

describe("Citizen Role Reporting & Repeated Feedback", () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    it("ReportIncidentModal submits a real incident via incidentService.createIncident", async () => {
        const onReported = vi.fn();
        const onClose = vi.fn();
        incidentService.createIncident.mockResolvedValue({ id: 99, title: "Gas leak near market" });

        render(
            <ReportIncidentModal
                isOpen={true}
                onClose={onClose}
                onIncidentReported={onReported}
            />
        );

        fireEvent.change(screen.getByPlaceholderText(/Fire broke out/i), {
            target: { value: "Gas leak near market" },
        });
        fireEvent.change(screen.getByPlaceholderText(/Describe injuries/i), {
            target: { value: "Strong smell near Sector 17 entrance" },
        });
        fireEvent.click(screen.getByRole("button", { name: /Submit Emergency Report/i }));

        await waitFor(() => {
            expect(incidentService.createIncident).toHaveBeenCalledWith(
                expect.objectContaining({
                    title: "Gas leak near market",
                    disaster_type: "FIRE",
                    severity: "HIGH",
                })
            );
            expect(onReported).toHaveBeenCalled();
            expect(onClose).toHaveBeenCalled();
        });
    });

    it("IncidentFeedbackPanel lets citizens post repeated live updates", async () => {
        incidentService.getIncidentUpdates.mockResolvedValue([]);
        incidentService.addIncidentUpdate
            .mockResolvedValueOnce({
                id: 1,
                incident_id: 42,
                author_name: "Riya Citizen",
                author_role: "CITIZEN",
                update_type: "ROAD_BLOCKED",
                message: "Main gate blocked by debris",
                created_at: new Date().toISOString(),
            })
            .mockResolvedValueOnce({
                id: 2,
                incident_id: 42,
                author_name: "Riya Citizen",
                author_role: "CITIZEN",
                update_type: "ESCALATION",
                message: "Fire spreading to second floor",
                created_at: new Date().toISOString(),
            });

        render(
            <IncidentFeedbackPanel
                incidentId={42}
                isAuthenticated={true}
                onRequireAuth={vi.fn()}
            />
        );

        const textarea = screen.getByPlaceholderText(/Share what is happening on the ground/i);
        fireEvent.change(textarea, { target: { value: "Main gate blocked by debris" } });
        fireEvent.click(screen.getByRole("button", { name: /Send Live Update/i }));

        await waitFor(() => {
            expect(screen.getByText(/Main gate blocked by debris/i)).toBeInTheDocument();
        });

        fireEvent.change(textarea, { target: { value: "Fire spreading to second floor" } });
        fireEvent.click(screen.getByRole("button", { name: /Send Live Update/i }));

        await waitFor(() => {
            expect(screen.getByText(/Fire spreading to second floor/i)).toBeInTheDocument();
        });
        expect(incidentService.addIncidentUpdate).toHaveBeenCalledTimes(2);
    });

    it("Sidebar scopes CITIZEN view to reporting and public resources only", () => {
        render(
            <Sidebar
                activeTab="INCIDENTS"
                onTabChange={vi.fn()}
                onOpenAuthModal={vi.fn()}
                onOpenReportModal={vi.fn()}
                onOpenLibrary={vi.fn()}
                onOpenWhatIf={vi.fn()}
                onOpenSpawnModal={vi.fn()}
                disastersCount={2}
                missionsCount={1}
            />
        );

        expect(screen.getByRole("button", { name: /Report Disaster/i })).toBeInTheDocument();
        expect(screen.getByRole("button", { name: /Incidents/i })).toBeInTheDocument();
        expect(screen.getByRole("button", { name: /Resources/i })).toBeInTheDocument();
        expect(screen.getByRole("button", { name: /Settings/i })).toBeInTheDocument();

        expect(screen.queryByRole("button", { name: /Spawn Incident/i })).not.toBeInTheDocument();
        expect(screen.queryByRole("button", { name: /AI Decisions/i })).not.toBeInTheDocument();
        expect(screen.queryByRole("button", { name: /Scenario Studio/i })).not.toBeInTheDocument();
        expect(screen.queryByRole("button", { name: /Digital Twin/i })).not.toBeInTheDocument();
    });

    it("IncidentFeedbackPanel renders FieldIntelligence summary, Verify buttons, and Escalation Approve for Commander", async () => {
        const onEscalated = vi.fn();
        incidentService.getIncidentUpdates.mockResolvedValue([
            {
                id: 55,
                incident_id: 42,
                author_name: "Riya Citizen",
                author_role: "CITIZEN",
                update_type: "ESCALATION",
                message: "Second floor engulfed, road blocked",
                verification_status: "UNVERIFIED",
                created_at: new Date().toISOString(),
            },
        ]);
        incidentService.getFieldIntelligence.mockResolvedValue({
            incident_id: 42,
            total_updates_count: 1,
            verified_updates_count: 0,
            unverified_updates_count: 1,
            confidence: 0.45,
            advisory_severity: "CRITICAL",
            hazards: ["FIRE"],
            blocked_roads: ["Sector 17 Road"],
            requested_vehicles: ["FIRE_TRUCK"],
        });
        incidentService.getEscalationProposals.mockResolvedValue([
            {
                id: 8,
                incident_id: 42,
                status: "PENDING",
                proposed_severity: "CRITICAL",
                proposed_estimated_affected_people: 30,
                trigger_reason: "2 escalation updates within 15m",
            },
        ]);
        incidentService.verifyIncidentUpdate.mockResolvedValue({
            id: 55,
            incident_id: 42,
            author_name: "Riya Citizen",
            author_role: "CITIZEN",
            update_type: "ESCALATION",
            message: "Second floor engulfed, road blocked",
            verification_status: "VERIFIED",
            created_at: new Date().toISOString(),
        });
        incidentService.resolveEscalationProposal.mockResolvedValue({
            id: 8,
            incident_id: 42,
            status: "APPROVED",
            proposed_severity: "CRITICAL",
            trigger_reason: "2 escalation updates within 15m",
        });

        render(
            <IncidentFeedbackPanel
                incidentId={42}
                isAuthenticated={true}
                canVerify={true}
                canViewEscalations={true}
                onRequireAuth={vi.fn()}
                onIncidentEscalated={onEscalated}
            />
        );

        await waitFor(() => {
            expect(screen.getByTestId("field-intelligence-summary")).toBeInTheDocument();
            expect(screen.getByTestId("escalation-proposals-box")).toBeInTheDocument();
        });

        fireEvent.click(screen.getByRole("button", { name: /Verify/i }));
        await waitFor(() => {
            expect(incidentService.verifyIncidentUpdate).toHaveBeenCalledWith(42, 55, "VERIFIED");
        });

        fireEvent.click(screen.getByRole("button", { name: /Approve & Upgrade Incident/i }));
        await waitFor(() => {
            expect(incidentService.resolveEscalationProposal).toHaveBeenCalledWith(42, 8, "APPROVED");
            expect(onEscalated).toHaveBeenCalled();
        });
    });
});
