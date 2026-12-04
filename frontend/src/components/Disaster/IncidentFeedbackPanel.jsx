/**
 * AegisAI Incident Live Ground Updates, Field Intelligence & Escalation Panel
 * - Allows citizens and responders to post repeated ground updates
 * - Displays derived FieldIntelligence snapshot (hazards, blocked roads, confidence)
 * - Lets ADMIN / COMMANDER verify/reject updates and approve/reject EscalationProposals
 */

import React, { useCallback, useEffect, useState } from "react";
import incidentService from "../../services/incidentService";
import wsManager from "../../services/websocketManager";

const UPDATE_TYPES = [
    { value: "SITUATION_UPDATE", label: "📝 Situation Update" },
    { value: "ESCALATION", label: "🔥 Getting Worse / Spreading" },
    { value: "HELP_NEEDED", label: "🆘 Urgent Help Needed" },
    { value: "MEDICAL_NEEDED", label: "🚑 Injuries / Medical Needed" },
    { value: "ROAD_BLOCKED", label: "🚧 Road / Access Blocked" },
    { value: "ALL_CLEAR", label: "✅ Stabilizing / Calming" },
];

const TYPE_COLORS = {
    SITUATION_UPDATE: "#60a5fa",
    ESCALATION: "#f97316",
    HELP_NEEDED: "#ef4444",
    MEDICAL_NEEDED: "#ec4899",
    ROAD_BLOCKED: "#eab308",
    ALL_CLEAR: "#22c55e",
};

const VERIFICATION_COLORS = {
    VERIFIED: { bg: "rgba(34, 197, 94, 0.18)", text: "#4ade80" },
    UNVERIFIED: { bg: "rgba(234, 179, 8, 0.16)", text: "#facc15" },
    REJECTED: { bg: "rgba(239, 68, 68, 0.16)", text: "#f87171" },
};

export function IncidentFeedbackPanel({
    incidentId,
    isAuthenticated,
    canVerify = false,
    canViewEscalations = false,
    onRequireAuth,
    onIncidentEscalated,
}) {
    const [updates, setUpdates] = useState([]);
    const [fieldIntel, setFieldIntel] = useState(null);
    const [proposals, setProposals] = useState([]);
    const [loading, setLoading] = useState(false);
    const [submitting, setSubmitting] = useState(false);
    const [busyItemId, setBusyItemId] = useState(null);
    const [updateType, setUpdateType] = useState("SITUATION_UPDATE");
    const [severityReport, setSeverityReport] = useState("");
    const [peopleCount, setPeopleCount] = useState("");
    const [message, setMessage] = useState("");
    const [error, setError] = useState(null);
    const [successMsg, setSuccessMsg] = useState(null);

    const loadAllFieldData = useCallback(async () => {
        if (!incidentId) return;
        setLoading(true);
        try {
            const promises = [
                incidentService.getIncidentUpdates
                    ? Promise.resolve(incidentService.getIncidentUpdates(incidentId))
                    : Promise.resolve([]),
                incidentService.getFieldIntelligence
                    ? Promise.resolve(incidentService.getFieldIntelligence(incidentId)).catch(() => null)
                    : Promise.resolve(null),
                canViewEscalations && incidentService.getEscalationProposals
                    ? Promise.resolve(incidentService.getEscalationProposals(incidentId)).catch(() => [])
                    : Promise.resolve([]),
            ];
            const [list, intel, escList] = await Promise.all(promises);
            setUpdates(Array.isArray(list) ? list : []);
            setFieldIntel(intel || null);
            setProposals(Array.isArray(escList) ? escList : []);
        } catch (err) {
            console.error("Failed to fetch ground updates:", err);
        } finally {
            setLoading(false);
        }
    }, [incidentId, canViewEscalations]);

    useEffect(() => {
        loadAllFieldData();
    }, [loadAllFieldData]);

    useEffect(() => {
        if (!incidentId || !wsManager?.subscribe) return undefined;

        const unsubFeedback = wsManager.subscribe("INCIDENT_FEEDBACK", (entry) => {
            if (!entry || entry.incident_id !== incidentId) return;
            setUpdates((prev) => (prev.some((u) => u.id === entry.id) ? prev : [entry, ...prev]));
        });

        const unsubIntel = wsManager.subscribe("FIELD_INTELLIGENCE_UPDATED", (snap) => {
            if (!snap || snap.incident_id !== incidentId) return;
            setFieldIntel(snap);
        });

        const unsubEscProposed = wsManager.subscribe("ESCALATION_PROPOSED", (prop) => {
            if (!prop || prop.incident_id !== incidentId) return;
            setProposals((prev) => (prev.some((p) => p.id === prop.id) ? prev.map((p) => (p.id === prop.id ? { ...p, ...prop } : p)) : [prop, ...prev]));
        });

        const unsubEscResolved = wsManager.subscribe("ESCALATION_RESOLVED", (prop) => {
            if (!prop || prop.incident_id !== incidentId) return;
            setProposals((prev) => prev.map((p) => (p.id === prop.id ? { ...p, ...prop } : p)));
            if (prop.status === "APPROVED" && onIncidentEscalated) {
                onIncidentEscalated();
            }
        });

        return () => {
            unsubFeedback();
            unsubIntel();
            unsubEscProposed();
            unsubEscResolved();
        };
    }, [incidentId, onIncidentEscalated]);

    const handleSubmit = async (e) => {
        e.preventDefault();
        if (!isAuthenticated) {
            onRequireAuth && onRequireAuth();
            return;
        }
        const trimmed = message.trim();
        if (trimmed.length < 3) {
            setError("Please describe what is happening (at least 3 characters).");
            return;
        }
        if (!incidentService.addIncidentUpdate) return;

        setSubmitting(true);
        setError(null);
        setSuccessMsg(null);
        try {
            const payload = {
                message: trimmed,
                update_type: updateType,
                severity_report: severityReport || null,
                people_affected_estimate: peopleCount !== "" ? Math.max(0, Number(peopleCount)) : null,
            };
            const created = await incidentService.addIncidentUpdate(incidentId, payload);
            if (created) {
                setUpdates((prev) => (prev.some((u) => u.id === created.id) ? prev : [created, ...prev]));
            }
            setMessage("");
            setPeopleCount("");
            setSeverityReport("");
            setSuccessMsg("Update sent! Field intelligence refreshing...");
            setTimeout(() => setSuccessMsg(null), 3000);
            setTimeout(() => { loadAllFieldData(); }, 450);
        } catch (err) {
            console.error("Failed to post ground update:", err);
            setError(err?.response?.data?.message || err?.response?.data?.detail || "Failed to post update.");
        } finally {
            setSubmitting(false);
        }
    };

    const handleVerifyUpdate = async (updateId, targetStatus) => {
        if (!incidentService.verifyIncidentUpdate) return;
        setBusyItemId(`upd-${updateId}`);
        setError(null);
        try {
            const updated = await incidentService.verifyIncidentUpdate(incidentId, updateId, targetStatus);
            if (updated) {
                setUpdates((prev) => prev.map((u) => (u.id === updateId ? updated : u)));
            }
            setTimeout(() => { loadAllFieldData(); }, 350);
        } catch (err) {
            setError(err?.response?.data?.message || "Verification action failed.");
        } finally {
            setBusyItemId(null);
        }
    };

    const handleResolveProposal = async (proposalId, action) => {
        if (!incidentService.resolveEscalationProposal) return;
        setBusyItemId(`prop-${proposalId}`);
        setError(null);
        try {
            const resolved = await incidentService.resolveEscalationProposal(incidentId, proposalId, action);
            if (resolved) {
                setProposals((prev) => prev.map((p) => (p.id === proposalId ? resolved : p)));
            }
            setSuccessMsg(action === "APPROVED" ? "Incident severity/impact upgraded!" : "Escalation proposal dismissed.");
            setTimeout(() => setSuccessMsg(null), 3500);
            await loadAllFieldData();
            if (action === "APPROVED" && onIncidentEscalated) {
                await onIncidentEscalated();
            }
        } catch (err) {
            setError(err?.response?.data?.message || "Failed to resolve escalation proposal.");
        } finally {
            setBusyItemId(null);
        }
    };

    const pendingProposals = proposals.filter((p) => p.status === "PENDING");

    return (
        <div
            data-testid="incident-feedback-panel"
            style={{
                marginTop: 14,
                padding: 12,
                borderRadius: 10,
                background: "rgba(15, 23, 42, 0.55)",
                border: "1px solid rgba(148, 163, 184, 0.2)",
            }}
        >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                <strong style={{ fontSize: 13, color: "#f8fafc" }}>
                    📣 Live Ground Updates &amp; Field Intelligence ({updates.length})
                </strong>
                <button
                    type="button"
                    onClick={loadAllFieldData}
                    style={{
                        background: "transparent",
                        border: "none",
                        color: "#94a3b8",
                        cursor: "pointer",
                        fontSize: 12,
                    }}
                    title="Refresh updates & field intelligence"
                >
                    🔄
                </button>
            </div>

            {/* Derived FieldIntelligence Snapshot Summary */}
            {fieldIntel && fieldIntel.total_updates_count > 0 && (
                <div
                    data-testid="field-intelligence-summary"
                    style={{
                        padding: "8px 10px",
                        marginBottom: 10,
                        borderRadius: 8,
                        background: "rgba(14, 165, 233, 0.1)",
                        border: "1px solid rgba(14, 165, 233, 0.28)",
                        fontSize: 11,
                        color: "#e2e8f0",
                        display: "flex",
                        flexDirection: "column",
                        gap: 4,
                    }}
                >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                        <strong style={{ color: "#38bdf8" }}>🛰️ Derived Field Intelligence</strong>
                        <span>
                            Confidence: <strong>{Math.round((fieldIntel.confidence || 0) * 100)}%</strong> •{" "}
                            <span style={{ color: "#4ade80" }}>{fieldIntel.verified_updates_count || 0} verified</span> /{" "}
                            <span style={{ color: "#facc15" }}>{fieldIntel.unverified_updates_count || 0} advisory</span>
                        </span>
                    </div>
                    <div style={{ display: "flex", flexWrap: "wrap", gap: 8, color: "#cbd5e1" }}>
                        {fieldIntel.advisory_severity && (
                            <span>Advisory Severity: <strong>{fieldIntel.advisory_severity}</strong></span>
                        )}
                        {fieldIntel.advisory_people_affected != null && (
                            <span>Est. Affected: <strong>{fieldIntel.advisory_people_affected}</strong></span>
                        )}
                        {fieldIntel.advisory_trapped_count > 0 && (
                            <span>Trapped: <strong>{fieldIntel.advisory_trapped_count}</strong></span>
                        )}
                        {Array.isArray(fieldIntel.hazards) && fieldIntel.hazards.length > 0 && (
                            <span>Hazards: <strong>{fieldIntel.hazards.join(", ")}</strong></span>
                        )}
                        {Array.isArray(fieldIntel.blocked_roads) && fieldIntel.blocked_roads.length > 0 && (
                            <span>🚧 Blocked: <strong>{fieldIntel.blocked_roads.join(", ")}</strong></span>
                        )}
                        {Array.isArray(fieldIntel.requested_vehicles) && fieldIntel.requested_vehicles.length > 0 && (
                            <span>🚑 Requested: <strong>{fieldIntel.requested_vehicles.join(", ")}</strong></span>
                        )}
                    </div>
                </div>
            )}

            {/* Pending Escalation Proposals (Human-in-the-Loop Upgrade) */}
            {canViewEscalations && pendingProposals.length > 0 && (
                <div
                    data-testid="escalation-proposals-box"
                    style={{
                        padding: "10px 12px",
                        marginBottom: 10,
                        borderRadius: 8,
                        background: "rgba(249, 115, 22, 0.14)",
                        border: "1px solid rgba(249, 115, 22, 0.45)",
                        fontSize: 12,
                        color: "#ffedd5",
                    }}
                >
                    <div style={{ fontWeight: 700, color: "#fb923c", marginBottom: 4 }}>
                        ⚠️ Escalation Proposed — Commander Review Required
                    </div>
                    {pendingProposals.map((prop) => (
                        <div key={prop.id} style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                            <div>{prop.trigger_reason}</div>
                            <div style={{ fontSize: 11, color: "#fed7aa" }}>
                                Proposed Severity: <strong>{prop.proposed_severity || "unchanged"}</strong>
                                {prop.proposed_estimated_affected_people != null && (
                                    <> • Proposed Affected: <strong>{prop.proposed_estimated_affected_people}</strong></>
                                )}
                            </div>
                            {canVerify && (
                                <div style={{ display: "flex", gap: 8, marginTop: 2 }}>
                                    <button
                                        type="button"
                                        disabled={busyItemId === `prop-${prop.id}`}
                                        onClick={() => handleResolveProposal(prop.id, "APPROVED")}
                                        style={{
                                            flex: 1,
                                            padding: "5px 10px",
                                            borderRadius: 6,
                                            border: "none",
                                            background: "#ea580c",
                                            color: "#ffffff",
                                            fontWeight: 600,
                                            fontSize: 11,
                                            cursor: "pointer",
                                        }}
                                    >
                                        ⬆️ Approve &amp; Upgrade Incident
                                    </button>
                                    <button
                                        type="button"
                                        disabled={busyItemId === `prop-${prop.id}`}
                                        onClick={() => handleResolveProposal(prop.id, "REJECTED")}
                                        style={{
                                            padding: "5px 10px",
                                            borderRadius: 6,
                                            border: "1px solid rgba(248, 113, 113, 0.45)",
                                            background: "transparent",
                                            color: "#fca5a5",
                                            fontWeight: 600,
                                            fontSize: 11,
                                            cursor: "pointer",
                                        }}
                                    >
                                        ✕ Dismiss
                                    </button>
                                </div>
                            )}
                        </div>
                    ))}
                </div>
            )}

            {isAuthenticated ? (
                <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 8, marginBottom: 12 }}>
                    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 6 }}>
                        <select
                            value={updateType}
                            onChange={(e) => setUpdateType(e.target.value)}
                            aria-label="Update category"
                            style={{
                                padding: "6px 8px",
                                borderRadius: 6,
                                background: "rgba(30, 41, 59, 0.9)",
                                color: "#f8fafc",
                                border: "1px solid rgba(148, 163, 184, 0.25)",
                                fontSize: 12,
                            }}
                        >
                            {UPDATE_TYPES.map((opt) => (
                                <option key={opt.value} value={opt.value}>{opt.label}</option>
                            ))}
                        </select>

                        <select
                            value={severityReport}
                            onChange={(e) => setSeverityReport(e.target.value)}
                            aria-label="Observed severity"
                            style={{
                                padding: "6px 8px",
                                borderRadius: 6,
                                background: "rgba(30, 41, 59, 0.9)",
                                color: "#f8fafc",
                                border: "1px solid rgba(148, 163, 184, 0.25)",
                                fontSize: 12,
                            }}
                        >
                            <option value="">Severity (unchanged)</option>
                            <option value="LOW">LOW</option>
                            <option value="MEDIUM">MEDIUM</option>
                            <option value="HIGH">HIGH</option>
                            <option value="CRITICAL">CRITICAL</option>
                        </select>
                    </div>

                    <textarea
                        rows={2}
                        value={message}
                        onChange={(e) => setMessage(e.target.value)}
                        placeholder="Share what is happening on the ground right now (you can post updates repeatedly)..."
                        maxLength={1500}
                        style={{
                            width: "100%",
                            padding: "7px 9px",
                            borderRadius: 6,
                            background: "rgba(30, 41, 59, 0.9)",
                            color: "#f8fafc",
                            border: "1px solid rgba(148, 163, 184, 0.25)",
                            fontSize: 12,
                            resize: "vertical",
                        }}
                    />

                    <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                        <input
                            type="number"
                            min="0"
                            value={peopleCount}
                            onChange={(e) => setPeopleCount(e.target.value)}
                            placeholder="People affected (opt.)"
                            style={{
                                width: 150,
                                padding: "6px 8px",
                                borderRadius: 6,
                                background: "rgba(30, 41, 59, 0.9)",
                                color: "#f8fafc",
                                border: "1px solid rgba(148, 163, 184, 0.25)",
                                fontSize: 12,
                            }}
                        />
                        <button
                            type="submit"
                            disabled={submitting}
                            style={{
                                flex: 1,
                                padding: "7px 12px",
                                borderRadius: 6,
                                border: "none",
                                background: "#2563eb",
                                color: "#ffffff",
                                fontWeight: 600,
                                fontSize: 12,
                                cursor: "pointer",
                            }}
                        >
                            {submitting ? "Sending..." : "📩 Send Live Update"}
                        </button>
                    </div>

                    {error && <div style={{ color: "#f87171", fontSize: 11 }}>⚠️ {error}</div>}
                    {successMsg && <div style={{ color: "#4ade80", fontSize: 11 }}>✓ {successMsg}</div>}
                </form>
            ) : (
                <button
                    type="button"
                    onClick={() => onRequireAuth && onRequireAuth()}
                    style={{
                        width: "100%",
                        padding: "7px 10px",
                        marginBottom: 10,
                        borderRadius: 6,
                        background: "rgba(59, 130, 246, 0.15)",
                        color: "#60a5fa",
                        border: "1px solid rgba(59, 130, 246, 0.35)",
                        fontSize: 12,
                        fontWeight: 600,
                        cursor: "pointer",
                    }}
                >
                    🔑 Sign In as Citizen to Post Live Updates
                </button>
            )}

            {loading && updates.length === 0 ? (
                <div style={{ fontSize: 12, color: "#94a3b8" }}>Loading live updates...</div>
            ) : updates.length === 0 ? (
                <div style={{ fontSize: 12, color: "#94a3b8" }}>
                    No ground updates yet. Citizens and responders can report live conditions here.
                </div>
            ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: 8, maxHeight: 260, overflowY: "auto" }}>
                    {updates.map((u) => {
                        const color = TYPE_COLORS[u.update_type] || "#60a5fa";
                        const vStatus = (u.verification_status || "UNVERIFIED").toUpperCase();
                        const vStyle = VERIFICATION_COLORS[vStatus] || VERIFICATION_COLORS.UNVERIFIED;
                        return (
                            <div
                                key={u.id}
                                style={{
                                    padding: "8px 10px",
                                    borderRadius: 8,
                                    background: "rgba(30, 41, 59, 0.7)",
                                    borderLeft: `3px solid ${color}`,
                                    fontSize: 12,
                                }}
                            >
                                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6, marginBottom: 4 }}>
                                    <span style={{ fontWeight: 600, color: "#f8fafc" }}>
                                        {u.author_name}{" "}
                                        <span style={{ fontSize: 10, color: "#94a3b8", fontWeight: 500 }}>
                                            ({u.author_role})
                                        </span>
                                    </span>
                                    <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                                        <span
                                            style={{
                                                fontSize: 9,
                                                padding: "1px 5px",
                                                borderRadius: 4,
                                                fontWeight: 700,
                                                background: vStyle.bg,
                                                color: vStyle.text,
                                            }}
                                        >
                                            {vStatus}
                                        </span>
                                        <span style={{ fontSize: 10, color, fontWeight: 700 }}>
                                            {u.update_type.replace(/_/g, " ")}
                                        </span>
                                    </div>
                                </div>
                                <div style={{ color: "#e2e8f0", lineHeight: 1.4 }}>{u.message}</div>
                                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 5, gap: 8 }}>
                                    <div style={{ display: "flex", gap: 10, fontSize: 10, color: "#94a3b8" }}>
                                        {u.created_at && <span>{new Date(u.created_at).toLocaleTimeString()}</span>}
                                        {u.severity_report && <span>Severity: {u.severity_report}</span>}
                                        {u.people_affected_estimate != null && (
                                            <span>Affected: ~{u.people_affected_estimate}</span>
                                        )}
                                    </div>
                                    {canVerify && vStatus === "UNVERIFIED" && (
                                        <div style={{ display: "flex", gap: 4 }}>
                                            <button
                                                type="button"
                                                disabled={busyItemId === `upd-${u.id}`}
                                                onClick={() => handleVerifyUpdate(u.id, "VERIFIED")}
                                                style={{
                                                    padding: "2px 6px",
                                                    borderRadius: 4,
                                                    border: "none",
                                                    background: "rgba(34, 197, 94, 0.2)",
                                                    color: "#4ade80",
                                                    fontSize: 10,
                                                    fontWeight: 600,
                                                    cursor: "pointer",
                                                }}
                                            >
                                                ✓ Verify
                                            </button>
                                            <button
                                                type="button"
                                                disabled={busyItemId === `upd-${u.id}`}
                                                onClick={() => handleVerifyUpdate(u.id, "REJECTED")}
                                                style={{
                                                    padding: "2px 6px",
                                                    borderRadius: 4,
                                                    border: "none",
                                                    background: "rgba(239, 68, 68, 0.2)",
                                                    color: "#f87171",
                                                    fontSize: 10,
                                                    fontWeight: 600,
                                                    cursor: "pointer",
                                                }}
                                            >
                                                ✕ Reject
                                            </button>
                                        </div>
                                    )}
                                </div>
                            </div>
                        );
                    })}
                </div>
            )}
        </div>
    );
}

export default IncidentFeedbackPanel;
