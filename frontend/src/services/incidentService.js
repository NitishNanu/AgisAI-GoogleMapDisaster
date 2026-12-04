/**
 * AegisAI Incident & Disaster Service
 * Handles listing, reporting, updating, and smart recommendation queries.
 */

import api from "./api";

export const incidentService = {
    /**
     * Get paginated incidents list
     * GET /api/v1/incidents
     */
    async getIncidents(params = {}) {
        const response = await api.get("/incidents", { params });
        return response.data?.data?.items || response.data?.data || [];
    },

    /**
     * Get single incident by ID
     * GET /api/v1/incidents/{id}
     */
    async getIncident(id) {
        const response = await api.get(`/incidents/${id}`);
        return response.data?.data || null;
    },

    /**
     * List chronological ground updates & citizen feedback for an incident
     * GET /api/v1/incidents/{id}/updates
     */
    async getIncidentUpdates(incidentId) {
        const response = await api.get(`/incidents/${incidentId}/updates`);
        return response.data?.data || [];
    },

    /**
     * Post a live ground update / citizen feedback entry for an incident
     * POST /api/v1/incidents/{id}/updates
     */
    async addIncidentUpdate(incidentId, payload) {
        const response = await api.post(`/incidents/${incidentId}/updates`, payload);
        return response.data?.data || null;
    },

    /**
     * Get derived FieldIntelligence snapshot for an incident
     * GET /api/v1/incidents/{id}/intelligence
     */
    async getFieldIntelligence(incidentId) {
        const response = await api.get(`/incidents/${incidentId}/intelligence`);
        return response.data?.data || null;
    },

    /**
     * Verify or reject an incident update (ADMIN / COMMANDER)
     * POST /api/v1/incidents/{id}/updates/{updateId}/verify
     */
    async verifyIncidentUpdate(incidentId, updateId, status, notes = null) {
        const response = await api.post(`/incidents/${incidentId}/updates/${updateId}/verify`, {
            status,
            notes,
        });
        return response.data?.data || null;
    },

    /**
     * List escalation proposals for an incident (ADMIN / COMMANDER / DISPATCHER)
     * GET /api/v1/incidents/{id}/escalations
     */
    async getEscalationProposals(incidentId) {
        const response = await api.get(`/incidents/${incidentId}/escalations`);
        return response.data?.data || [];
    },

    /**
     * Approve or reject a pending escalation proposal (ADMIN / COMMANDER)
     * POST /api/v1/incidents/{id}/escalations/{proposalId}/resolve
     */
    async resolveEscalationProposal(incidentId, proposalId, action, notes = null) {
        const response = await api.post(`/incidents/${incidentId}/escalations/${proposalId}/resolve`, {
            action,
            notes,
        });
        return response.data?.data || null;
    },

    /**
     * Report a new incident
     * POST /api/v1/incidents
     */
    async createIncident(incidentData) {
        const response = await api.post("/incidents", incidentData);
        return response.data?.data || null;
    },

    /**
     * Update an incident (status, severity, coordinates)
     * PUT /api/v1/incidents/{id}
     */
    async updateIncident(id, updateData) {
        const response = await api.put(`/incidents/${id}`, updateData);
        return response.data?.data || null;
    },

    /**
     * Delete an incident (ADMIN / COMMANDER)
     * DELETE /api/v1/incidents/{id}
     */
    async deleteIncident(id) {
        const response = await api.delete(`/incidents/${id}`);
        return response.data;
    },

    /**
     * Get nearest available rescue team (PostGIS)
     * GET /api/v1/incidents/{id}/nearest-rescue-team
     */
    async getNearestRescueTeam(disasterId) {
        const response = await api.get(`/incidents/${disasterId}/nearest-rescue-team`);
        return response.data?.data || null;
    },

    /**
     * Get AI-ranked recommended rescue teams
     * GET /api/v1/incidents/{id}/recommended-teams
     */
    async getRecommendedRescueTeams(disasterId, limit = 5) {
        const response = await api.get(`/incidents/${disasterId}/recommended-teams`, {
            params: { limit }
        });
        const resData = response.data?.data || {};
        return {
            success: true,
            teams: resData.all_teams || [],
            recommended_team: resData.recommended || null,
            reason: resData.reason || ""
        };
    },

    /**
     * Get OSRM road route between disaster and rescue team
     * GET /api/v1/disasters/{id}/route-to-rescue-team/{team_id}
     */
    async getRouteToRescueTeam(disasterId, teamId) {
        const response = await api.get(`/disasters/${disasterId}/route-to-rescue-team/${teamId}`);
        return response.data?.data || null;
    },

    /**
     * Get nearby hospitals within radius
     * GET /api/v1/incidents/{id}/nearby-hospitals
     */
    async getNearbyHospitals(disasterId, radiusKm = 15.0) {
        const response = await api.get(`/incidents/${disasterId}/nearby-hospitals`, {
            params: { radius_km: radiusKm }
        });
        return response.data?.data || [];
    },

    /**
     * Get nearby shelters within radius
     * GET /api/v1/incidents/{id}/nearby-shelters
     */
    async getNearbyShelters(disasterId, radiusKm = 15.0) {
        const response = await api.get(`/incidents/${disasterId}/nearby-shelters`, {
            params: { radius_km: radiusKm }
        });
        return response.data?.data || [];
    },

    /**
     * AI Incident Commander Agent: Generate Incident Action Plan (IAP)
     * POST /api/v1/agents/incident/{id}/iap
     */
    async getIncidentIAP(incidentId) {
        const response = await api.post(`/agents/incident/${incidentId}/iap`);
        return response.data?.data || null;
    },

    /**
     * AI Incident Commander Agent: Dynamic Multi-Horizon Hazard Spread Envelopes
     * POST /api/v1/agents/incident/{id}/hazard-envelope
     */
    async getHazardEnvelope(incidentId) {
        const response = await api.post(`/agents/incident/${incidentId}/hazard-envelope`);
        return response.data?.data || null;
    },

    /**
     * Export ICS-201 / ICS-204 Incident Report as PDF
     * GET /api/v1/incidents/{id}/report.pdf
     */
    async exportIncidentPdf(incidentId) {
        const response = await api.get(`/incidents/${incidentId}/report.pdf`, {
            responseType: "blob"
        });
        return response.data;
    },

    /**
     * Download ICS-201 / ICS-204 Incident Report PDF in browser
     */
    async downloadIncidentPdf(incidentId, filename = null) {
        const blob = await this.exportIncidentPdf(incidentId);
        const url = window.URL.createObjectURL(new Blob([blob], { type: "application/pdf" }));
        const link = document.createElement("a");
        link.href = url;
        link.setAttribute("download", filename || `Incident_${incidentId}_Report.pdf`);
        document.body.appendChild(link);
        link.click();
        link.remove();
        window.URL.revokeObjectURL(url);
    }
};

export default incidentService;
