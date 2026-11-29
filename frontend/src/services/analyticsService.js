/**
 * AegisAI Analytics & Telemetry Service
 * Queries dashboard KPIs, metrics breakdowns, resource utilization, audits, and exports.
 */

import api from "./api";

export const analyticsService = {
    /**
     * Get consolidated dashboard telemetry & system health metrics
     * GET /api/v1/analytics/dashboard
     */
    async getDashboardMetrics() {
        const response = await api.get("/analytics/dashboard");
        return response.data?.data || null;
    },

    /**
     * Get incident count by disaster type
     * GET /api/v1/analytics/incidents/by-type
     */
    async getIncidentsByType() {
        const response = await api.get("/analytics/incidents/by-type");
        return response.data?.data || [];
    },

    /**
     * Get incident count by severity level
     * GET /api/v1/analytics/incidents/by-severity
     */
    async getIncidentsBySeverity() {
        const response = await api.get("/analytics/incidents/by-severity");
        return response.data?.data || [];
    },

    /**
     * Get incident count by lifecycle status
     * GET /api/v1/analytics/incidents/by-status
     */
    async getIncidentsByStatus() {
        const response = await api.get("/analytics/incidents/by-status");
        return response.data?.data || [];
    },

    /**
     * Get cross-module resource utilization report
     * GET /api/v1/analytics/resources/utilization
     */
    async getResourceUtilization() {
        const response = await api.get("/analytics/resources/utilization");
        return response.data?.data || null;
    },

    /**
     * Get system-wide hospital capacity and readiness audit
     * GET /api/v1/analytics/audit/hospitals
     */
    async getHospitalAudit() {
        const response = await api.get("/analytics/audit/hospitals");
        return response.data?.data || null;
    },

    /**
     * Generate incident After-Action Review (AAR)
     * GET /api/v1/analytics/aar/incident/{incident_id}
     */
    async getIncidentAAR(incidentId) {
        const response = await api.get(`/analytics/aar/incident/${incidentId}`);
        return response.data?.data || null;
    },

    /**
     * Export all incidents as CSV with authentication header
     * GET /api/v1/analytics/export/incidents/csv
     */
    async exportIncidentsCSV() {
        const response = await api.get("/analytics/export/incidents/csv", {
            responseType: "blob",
        });
        return response.data;
    },

    /**
     * Generate and persist a full analytics situation report
     * POST /api/v1/analytics/reports
     */
    async generateReport(title = "Emergency Operations Report") {
        const response = await api.post("/analytics/reports", { title });
        return response.data?.data || null;
    },
};

export default analyticsService;
