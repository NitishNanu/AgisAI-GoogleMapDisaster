/**
 * AegisAI External Feeds Service
 * Connects to USGS, GDACS, OpenWeather, and Copernicus live emergency data feeds.
 */

import api from "./api";

export const feedsService = {
  /**
   * Get all registered external feed sources
   * GET /api/v1/feeds/sources
   */
  async getSources() {
    const response = await api.get("/feeds/sources");
    return response.data?.data || [];
  },

  /**
   * Get active live alerts from external providers
   * GET /api/v1/feeds/live
   */
  async getLiveAlerts(params = {}) {
    const response = await api.get("/feeds/live", { params });
    return response.data?.data || [];
  },

  /**
   * Trigger on-demand sync of external feeds (ADMIN/COMMANDER)
   * POST /api/v1/feeds/sync
   */
  async syncFeeds(persist = true) {
    const response = await api.post("/feeds/sync", null, {
      params: { persist },
    });
    return response.data?.data || null;
  },
};

export default feedsService;
