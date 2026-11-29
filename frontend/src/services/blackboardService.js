/**
 * AegisAI Multi-Agent Blackboard Service
 * Fetches blackboard conversation history and triggers coordination rounds.
 */

import api from "./api";

export const blackboardService = {
    /**
     * Trigger a multi-agent deliberation round on an incident
     * POST /api/v1/agents/blackboard/{incidentId}/run
     */
    async runBlackboardRound(incidentId) {
        const response = await api.post(`/agents/blackboard/${incidentId}/run`);
        return response.data?.data || null;
    },

    /**
     * Get blackboard message history for an incident
     * GET /api/v1/agents/blackboard/{incidentId}/messages
     */
    async getBlackboardMessages(incidentId) {
        const response = await api.get(`/agents/blackboard/${incidentId}/messages`);
        return response.data?.data || [];
    },
};

export default blackboardService;
