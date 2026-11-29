/**
 * AegisAI Analytics Dashboard
 * Operational metrics, response trends, resource utilization, hospital audit,
 * incident CSV export, and After-Action Review (AAR) modal.
 */

import React, { useEffect, useState, useCallback } from "react";
import analyticsService from "../../services/analyticsService";
import simulationService from "../../services/simulationService";
import incidentService from "../../services/incidentService";

export function AnalyticsDashboard({ cityState, disasters = [] }) {
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(null);

    // Backend Analytics Data
    const [dashboardMetrics, setDashboardMetrics] = useState(null);
    const [byType, setByType] = useState([]);
    const [bySeverity, setBySeverity] = useState([]);
    const [byStatus, setByStatus] = useState([]);
    const [utilization, setUtilization] = useState(null);
    const [hospitalAudit, setHospitalAudit] = useState(null);
    const [simEvents, setSimEvents] = useState([]);

    // Export & AAR States
    const [exporting, setExporting] = useState(false);
    const [exportingPdf, setExportingPdf] = useState(false);
    const [selectedAARIncidentId, setSelectedAARIncidentId] = useState(null);
    const [aarData, setAarData] = useState(null);
    const [loadingAAR, setLoadingAAR] = useState(false);
    const [aarError, setAarError] = useState(null);

    const loadAnalyticsData = useCallback(async () => {
        setLoading(true);
        setError(null);
        try {
            const [
                dashRes,
                typeRes,
                sevRes,
                statRes,
                utilRes,
                hospRes,
                eventsRes,
            ] = await Promise.allSettled([
                analyticsService.getDashboardMetrics(),
                analyticsService.getIncidentsByType(),
                analyticsService.getIncidentsBySeverity(),
                analyticsService.getIncidentsByStatus(),
                analyticsService.getResourceUtilization(),
                analyticsService.getHospitalAudit(),
                simulationService.getSimulationEvents(20),
            ]);

            if (dashRes.status === "fulfilled" && dashRes.value) {
                setDashboardMetrics(dashRes.value);
            }
            if (typeRes.status === "fulfilled" && Array.isArray(typeRes.value)) {
                setByType(typeRes.value);
            }
            if (sevRes.status === "fulfilled" && Array.isArray(sevRes.value)) {
                setBySeverity(sevRes.value);
            }
            if (statRes.status === "fulfilled" && Array.isArray(statRes.value)) {
                setByStatus(statRes.value);
            }
            if (utilRes.status === "fulfilled" && utilRes.value) {
                setUtilization(utilRes.value);
            }
            if (hospRes.status === "fulfilled" && hospRes.value) {
                setHospitalAudit(hospRes.value);
            }
            if (eventsRes.status === "fulfilled" && Array.isArray(eventsRes.value)) {
                setSimEvents(eventsRes.value);
            }

            // If primary telemetry failed, mark error
            if (dashRes.status === "rejected" && typeRes.status === "rejected") {
                setError("Unable to connect to Analytics Engine. Please verify server status.");
            }
        } catch (err) {
            console.error("[AnalyticsDashboard] Error loading metrics:", err);
            setError("Failed to load analytics data.");
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => {
        loadAnalyticsData();
    }, [loadAnalyticsData]);

    // Handle CSV Export
    const handleExportCSV = async () => {
        setExporting(true);
        try {
            const blob = await analyticsService.exportIncidentsCSV();
            const url = window.URL.createObjectURL(new Blob([blob], { type: "text/csv" }));
            const link = document.createElement("a");
            link.href = url;
            link.setAttribute("download", `aegis_incidents_${Date.now()}.csv`);
            document.body.appendChild(link);
            link.click();
            link.parentNode.removeChild(link);
            window.URL.revokeObjectURL(url);
        } catch (err) {
            console.error("[AnalyticsDashboard] CSV Export failed:", err);
            alert("Failed to export incidents CSV. Please ensure you have Commander or Admin clearance.");
        } finally {
            setExporting(false);
        }
    };

    // Handle AAR Modal
    const handleOpenAAR = async (incidentId) => {
        setSelectedAARIncidentId(incidentId);
        setLoadingAAR(true);
        setAarError(null);
        try {
            const aar = await analyticsService.getIncidentAAR(incidentId);
            setAarData(aar);
        } catch (err) {
            console.error("[AnalyticsDashboard] AAR fetch error:", err);
            setAarError("Failed to load After-Action Review for this incident.");
        } finally {
            setLoadingAAR(false);
        }
    };

    const handleCloseAAR = () => {
        setSelectedAARIncidentId(null);
        setAarData(null);
        setAarError(null);
    };

    const handleExportPdf = async (incidentId) => {
        if (!incidentId) return;
        try {
            setExportingPdf(true);
            await incidentService.downloadIncidentPdf(incidentId);
        } catch (err) {
            console.error("[AnalyticsDashboard] Failed to export PDF report:", err);
        } finally {
            setExportingPdf(false);
        }
    };

    const SEVERITY_COLORS = {
        CRITICAL: "#ef4444",
        HIGH: "#f97316",
        MEDIUM: "#f59e0b",
        LOW: "#22c55e",
    };

    const resolvedIncidents = disasters.filter((d) => d.status === "RESOLVED" || d.status === "COMPLETED");

    // Total incidents count from type breakdown or dashboard
    const totalIncidents =
        dashboardMetrics?.total_incidents ??
        byType.reduce((sum, item) => sum + (item.count || 0), 0);

    const hasData =
        Boolean(dashboardMetrics) ||
        byType.length > 0 ||
        bySeverity.length > 0 ||
        Boolean(utilization);

    if (loading) {
        return (
            <div className="analytics-panel" data-testid="analytics-loading">
                <div className="analytics-loading-state" style={{ padding: "40px", textAlign: "center", color: "#94a3b8" }}>
                    <div className="spinner" style={{ fontSize: "24px", marginBottom: "12px" }}>⏳</div>
                    <div>Loading operational analytics & telemetry...</div>
                </div>
            </div>
        );
    }

    if (error && !hasData) {
        return (
            <div className="analytics-panel" data-testid="analytics-error">
                <div className="analytics-error-state" style={{ padding: "30px", textAlign: "center" }}>
                    <span style={{ fontSize: "32px" }}>⚠️</span>
                    <h3 style={{ color: "#ef4444", marginTop: "10px" }}>Analytics Unavailable</h3>
                    <p style={{ color: "#94a3b8", fontSize: "13px" }}>{error}</p>
                    <button
                        type="button"
                        className="btn-primary"
                        onClick={loadAnalyticsData}
                        style={{ marginTop: "16px", padding: "8px 16px" }}
                    >
                        🔄 Retry Connection
                    </button>
                </div>
            </div>
        );
    }

    if (!hasData) {
        return (
            <div className="analytics-panel" data-testid="analytics-empty">
                <div className="analytics-empty-state" style={{ padding: "40px", textAlign: "center", color: "#94a3b8" }}>
                    <span style={{ fontSize: "32px" }}>📊</span>
                    <h3 style={{ color: "#f8fafc", marginTop: "10px" }}>No Operational Telemetry</h3>
                    <p style={{ fontSize: "13px" }}>No incident or resource data has been recorded in this session yet.</p>
                </div>
            </div>
        );
    }

    return (
        <div className="analytics-panel" data-testid="analytics-dashboard">
            <div className="panel-header" style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
                    <span className="panel-icon">📊</span>
                    <div>
                        <h2 className="panel-title">Operational Analytics</h2>
                        <p className="panel-subtitle">Real-time platform telemetry & after-action reporting</p>
                    </div>
                </div>

                <button
                    type="button"
                    className="btn-export-csv"
                    onClick={handleExportCSV}
                    disabled={exporting}
                    style={{
                        display: "flex",
                        alignItems: "center",
                        gap: "6px",
                        padding: "8px 14px",
                        backgroundColor: "#1e293b",
                        border: "1px solid #334155",
                        borderRadius: "6px",
                        color: "#38bdf8",
                        cursor: "pointer",
                        fontWeight: 600,
                        fontSize: "12px",
                    }}
                >
                    <span>{exporting ? "⏳ Exporting..." : "📥 Export CSV"}</span>
                </button>
            </div>

            {/* DASHBOARD SUMMARY KPI CARDS */}
            {dashboardMetrics && (
                <div className="analytics-section">
                    <h3 className="analytics-section-title">Platform KPIs</h3>
                    <div className="analytics-stat-grid">
                        <div className="analytics-stat">
                            <div className="analytics-stat-val text-primary">
                                {dashboardMetrics.active_incidents ?? 0}
                            </div>
                            <div className="analytics-stat-label">Active Incidents</div>
                        </div>
                        <div className="analytics-stat">
                            <div className="analytics-stat-val text-warning">
                                {dashboardMetrics.critical_incidents ?? 0}
                            </div>
                            <div className="analytics-stat-label">Critical Incidents</div>
                        </div>
                        <div className="analytics-stat">
                            <div className="analytics-stat-val text-success">
                                {dashboardMetrics.available_rescue_teams ?? 0}
                            </div>
                            <div className="analytics-stat-label">Teams Available</div>
                        </div>
                        <div className="analytics-stat">
                            <div className="analytics-stat-val">
                                {dashboardMetrics.available_hospital_beds ?? 0}
                            </div>
                            <div className="analytics-stat-label">Hospital Beds</div>
                        </div>
                    </div>
                </div>
            )}

            {/* RESOURCE UTILIZATION REPORT */}
            {utilization && (
                <div className="analytics-section">
                    <h3 className="analytics-section-title">Resource Utilization</h3>
                    <div className="fleet-bar-wrap">
                        <div className="fleet-bar-labels">
                            <span>Available: {utilization.available_teams ?? 0}</span>
                            <span>Dispatched: {utilization.dispatched_teams ?? 0}</span>
                            <span>Total Fleet: {utilization.total_teams ?? 0}</span>
                        </div>
                        <div className="fleet-bar-track">
                            <div
                                className="fleet-bar-fill available"
                                style={{
                                    width: utilization.total_teams > 0
                                        ? `${((utilization.available_teams || 0) / utilization.total_teams) * 100}%`
                                        : "0%",
                                }}
                            />
                            <div
                                className="fleet-bar-fill deployed"
                                style={{
                                    width: utilization.total_teams > 0
                                        ? `${((utilization.dispatched_teams || 0) / utilization.total_teams) * 100}%`
                                        : "0%",
                                }}
                            />
                        </div>
                        <div className="fleet-bar-legend">
                            <span><span className="legend-dot" style={{ background: "#22c55e" }} /> Available</span>
                            <span><span className="legend-dot" style={{ background: "#f97316" }} /> Deployed</span>
                            <span style={{ marginLeft: "auto", color: "#94a3b8" }}>
                                Dispatch Rate: {Math.round(utilization.fleet_dispatch_rate || 0)}%
                            </span>
                        </div>
                    </div>
                </div>
            )}

            {/* INCIDENT TYPE BREAKDOWN */}
            {byType.length > 0 && (
                <div className="analytics-section">
                    <h3 className="analytics-section-title">Incidents by Disaster Type</h3>
                    <div className="breakdown-list">
                        {byType.map((item) => {
                            const count = item.count || 0;
                            const pct = totalIncidents > 0 ? (count / totalIncidents) * 100 : 0;
                            const typeName = (item.disaster_type || item.type || "OTHER").replace(/_/g, " ");
                            return (
                                <div key={typeName} className="breakdown-item">
                                    <span className="breakdown-label">{typeName}</span>
                                    <div className="breakdown-bar-track">
                                        <div
                                            className="breakdown-bar-fill"
                                            style={{ width: `${pct}%`, backgroundColor: "#38bdf8" }}
                                        />
                                    </div>
                                    <span className="breakdown-count">{count}</span>
                                </div>
                            );
                        })}
                    </div>
                </div>
            )}

            {/* SEVERITY DISTRIBUTION */}
            {bySeverity.length > 0 && (
                <div className="analytics-section">
                    <h3 className="analytics-section-title">Severity Breakdown</h3>
                    <div className="severity-pills">
                        {bySeverity.map((item) => {
                            const sev = item.severity || "MEDIUM";
                            const count = item.count || 0;
                            const color = SEVERITY_COLORS[sev] || "#6b7280";
                            return (
                                <div
                                    key={sev}
                                    className="severity-pill"
                                    style={{
                                        background: `${color}22`,
                                        border: `1px solid ${color}55`,
                                        color,
                                    }}
                                >
                                    <strong>{count}</strong> {sev}
                                </div>
                            );
                        })}
                    </div>
                </div>
            )}

            {/* HOSPITAL AUDIT SNAPSHOT */}
            {hospitalAudit && (
                <div className="analytics-section">
                    <h3 className="analytics-section-title">Hospital Readiness Audit</h3>
                    <div className="hospital-audit-summary" style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: "10px" }}>
                        <div className="stat-card-mini" style={{ background: "#0f172a", padding: "10px", borderRadius: "6px" }}>
                            <div style={{ fontSize: "11px", color: "#94a3b8" }}>Operational Facilities</div>
                            <div style={{ fontSize: "18px", fontWeight: 700, color: "#38bdf8" }}>
                                {hospitalAudit.operational_hospitals ?? 0} / {hospitalAudit.total_hospitals ?? 0}
                            </div>
                        </div>
                        <div className="stat-card-mini" style={{ background: "#0f172a", padding: "10px", borderRadius: "6px" }}>
                            <div style={{ fontSize: "11px", color: "#94a3b8" }}>ICU Saturation</div>
                            <div style={{ fontSize: "18px", fontWeight: 700, color: (hospitalAudit.icu_occupancy_rate || 0) > 85 ? "#ef4444" : "#10b981" }}>
                                {Math.round(hospitalAudit.icu_occupancy_rate || 0)}%
                            </div>
                        </div>
                        <div className="stat-card-mini" style={{ background: "#0f172a", padding: "10px", borderRadius: "6px" }}>
                            <div style={{ fontSize: "11px", color: "#94a3b8" }}>Critical Overload Risk</div>
                            <div style={{ fontSize: "18px", fontWeight: 700, color: (hospitalAudit.overloaded_hospitals_count || 0) > 0 ? "#f97316" : "#22c55e" }}>
                                {hospitalAudit.overloaded_hospitals_count ?? 0}
                            </div>
                        </div>
                    </div>
                </div>
            )}

            {/* RESOLVED INCIDENTS FOR AFTER-ACTION REVIEW */}
            {resolvedIncidents.length > 0 && (
                <div className="analytics-section">
                    <h3 className="analytics-section-title">Resolved Incidents (After-Action Reviews)</h3>
                    <div className="aar-incident-list" style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
                        {resolvedIncidents.map((inc) => (
                            <div
                                key={inc.id}
                                className="aar-incident-card"
                                style={{
                                    display: "flex",
                                    justifyContent: "space-between",
                                    alignItems: "center",
                                    padding: "10px 14px",
                                    backgroundColor: "#1e293b",
                                    borderRadius: "6px",
                                    border: "1px solid #334155",
                                }}
                            >
                                <div>
                                    <div style={{ fontWeight: 600, color: "#f8fafc", fontSize: "13px" }}>
                                        #{inc.id} — {inc.title}
                                    </div>
                                    <div style={{ fontSize: "11px", color: "#94a3b8" }}>
                                        {inc.disaster_type} • Severity: {inc.severity}
                                    </div>
                                </div>
                                <button
                                    type="button"
                                    onClick={() => handleOpenAAR(inc.id)}
                                    style={{
                                        padding: "6px 12px",
                                        backgroundColor: "#3b82f6",
                                        color: "#ffffff",
                                        border: "none",
                                        borderRadius: "4px",
                                        fontSize: "11px",
                                        cursor: "pointer",
                                        fontWeight: 600,
                                    }}
                                >
                                    View AAR
                                </button>
                            </div>
                        ))}
                    </div>
                </div>
            )}

            {/* AFTER-ACTION REVIEW MODAL */}
            {selectedAARIncidentId && (
                <div className="modal-backdrop" style={{
                    position: "fixed",
                    top: 0,
                    left: 0,
                    right: 0,
                    bottom: 0,
                    backgroundColor: "rgba(0,0,0,0.75)",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    zIndex: 9999,
                }}>
                    <div className="modal-box" style={{
                        backgroundColor: "#0f172a",
                        border: "1px solid #334155",
                        borderRadius: "8px",
                        maxWidth: "600px",
                        width: "90%",
                        maxHeight: "85vh",
                        overflowY: "auto",
                        padding: "24px",
                        color: "#f8fafc",
                    }}>
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "16px" }}>
                            <h3 style={{ margin: 0, fontSize: "18px" }}>
                                📋 After-Action Review (Incident #{selectedAARIncidentId})
                            </h3>
                            <button
                                type="button"
                                onClick={handleCloseAAR}
                                style={{ background: "transparent", border: "none", color: "#94a3b8", fontSize: "18px", cursor: "pointer" }}
                            >
                                ✕
                            </button>
                        </div>

                        {loadingAAR && (
                            <div style={{ textAlign: "center", padding: "30px", color: "#94a3b8" }}>
                                ⏳ Generating After-Action Review...
                            </div>
                        )}

                        {aarError && (
                            <div style={{ padding: "16px", backgroundColor: "#ef444422", border: "1px solid #ef4444", borderRadius: "6px", color: "#ef4444", fontSize: "13px" }}>
                                {aarError}
                            </div>
                        )}

                        {aarData && (
                            <div style={{ display: "flex", flexDirection: "column", gap: "14px", fontSize: "13px" }}>
                                <div style={{ background: "#1e293b", padding: "12px", borderRadius: "6px" }}>
                                    <div style={{ fontWeight: 600, color: "#38bdf8", marginBottom: "4px" }}>Executive Summary</div>
                                    <div>{aarData.summary || "Incident resolved successfully with multi-agency coordination."}</div>
                                </div>

                                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "10px" }}>
                                    <div style={{ background: "#1e293b", padding: "10px", borderRadius: "6px" }}>
                                        <div style={{ color: "#94a3b8", fontSize: "11px" }}>Total Duration</div>
                                        <div style={{ fontSize: "15px", fontWeight: 600 }}>{aarData.duration_minutes ?? "N/A"} min</div>
                                    </div>
                                    <div style={{ background: "#1e293b", padding: "10px", borderRadius: "6px" }}>
                                        <div style={{ color: "#94a3b8", fontSize: "11px" }}>Total Casualties</div>
                                        <div style={{ fontSize: "15px", fontWeight: 600 }}>{aarData.total_casualties ?? 0}</div>
                                    </div>
                                </div>

                                {Array.isArray(aarData.key_events) && aarData.key_events.length > 0 && (
                                    <div>
                                        <div style={{ fontWeight: 600, marginBottom: "6px" }}>Timeline & Milestones</div>
                                        <div style={{ display: "flex", flexDirection: "column", gap: "6px" }}>
                                            {aarData.key_events.map((ev, i) => (
                                                <div key={i} style={{ display: "flex", gap: "8px", background: "#1e293b", padding: "8px", borderRadius: "4px" }}>
                                                    <span style={{ color: "#38bdf8", fontWeight: 600 }}>{ev.time || `+${i * 10}m`}</span>
                                                    <span>{ev.event || ev.description}</span>
                                                </div>
                                            ))}
                                        </div>
                                    </div>
                                )}
                            </div>
                        )}

                        <div style={{ display: "flex", justifyContent: "flex-end", gap: "10px", marginTop: "20px" }}>
                            <button
                                type="button"
                                className="btn-secondary"
                                onClick={() => handleExportPdf(selectedAARIncidentId)}
                                disabled={exportingPdf}
                                style={{ padding: "8px 16px", background: "#3b82f6", color: "white", borderRadius: "6px", border: "none", cursor: "pointer", fontWeight: 600 }}
                            >
                                {exportingPdf ? "Generating PDF..." : "📄 Export ICS Report (PDF)"}
                            </button>
                            <button
                                type="button"
                                className="btn-primary"
                                onClick={handleCloseAAR}
                                style={{ padding: "8px 16px" }}
                            >
                                Close AAR
                            </button>
                        </div>
                    </div>
                </div>
            )}
        </div>
    );
}

export default AnalyticsDashboard;
