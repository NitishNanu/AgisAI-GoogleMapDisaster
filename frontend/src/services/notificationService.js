/**
 * AegisAI Notification Service
 * Manages incident and emergency alert broadcasts and user notifications.
 */

import api from "./api";

export const notificationService = {
  /**
   * Get alerts for the current user or operational role
   * GET /api/v1/notifications/alerts
   */
  async getMyAlerts(params = {}) {
    const response = await api.get("/notifications/alerts", { params });
    return response.data?.data?.items || response.data?.data || [];
  },

  /**
   * Mark alert notifications as read
   * POST /api/v1/notifications/alerts/mark-read
   */
  async markAlertsRead(alertIds) {
    const response = await api.post("/notifications/alerts/mark-read", {
      alert_ids: alertIds,
    });
    return response.data?.data || null;
  },

  /**
   * Create and broadcast an emergency alert (ADMIN/COMMANDER)
   * POST /api/v1/notifications/alerts
   */
  async createAlert(payload) {
    const response = await api.post("/notifications/alerts", payload);
    return response.data?.data || null;
  },
};

export default notificationService;
