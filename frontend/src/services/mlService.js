/**
 * AegisAI Machine Learning & Assistant Intelligence Service
 * Interfaces with severity prediction, forecast series, and tactical disaster assistant.
 */

import api from "./api";

export const mlService = {
  /**
   * Predict incident severity from feature payload
   * POST /api/v1/ml/severity/predict
   */
  async predictSeverity(features) {
    const response = await api.post("/ml/severity/predict", features);
    return response.data?.data || null;
  },

  /**
   * Get historical or predicted metric forecast series
   * GET /api/v1/ml/forecast/series
   */
  async getForecastSeries(params = {}) {
    const response = await api.get("/ml/forecast/series", { params });
    return response.data?.data || [];
  },

  /**
   * Query the tactical disaster AI assistant
   * POST /api/v1/assistant/query
   */
  async queryAssistant(query, context = {}) {
    const response = await api.post("/assistant/query", {
      query,
      context,
    });
    return response.data?.data || null;
  },
};

export default mlService;
