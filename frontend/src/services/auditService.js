/**
 * AegisAI Audit Service
 * Interfaces with the cryptographic hash-chained audit log system.
 */

import api from "./api";

export const auditService = {
  /**
   * Get paginated audit logs with optional filters (ADMIN only)
   * GET /api/v1/audit/logs
   */
  async getAuditLogs(params = {}) {
    const response = await api.get("/audit/logs", { params });
    return response.data?.data || null;
  },

  /**
   * Cryptographically verify the integrity of the audit hash chain (ADMIN only)
   * GET /api/v1/audit/verify
   */
  async verifyChainIntegrity() {
    const response = await api.get("/audit/verify");
    return response.data?.data || null;
  },
};

export default auditService;
