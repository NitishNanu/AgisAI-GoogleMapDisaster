/**
 * AegisAI Multi-Agent Blackboard Modal
 * Displays shared blackboard deliberation between Dispatcher, Medical,
 * Geospatial, and Commander deterministic rule-based agents.
 */

import React, { useCallback, useEffect, useState } from "react";
import blackboardService from "../../services/blackboardService";

const AGENT_META = {
    DispatcherAgent: {
        avatar: "🚒",
        title: "Dispatcher Agent",
        subtitle: "Hungarian Bipartite Solver",
        color: "#0284c7",
        bgColor: "rgba(2, 132, 199, 0.12)",
        borderColor: "rgba(2, 132, 199, 0.35)",
    },
    MedicalAgent: {
        avatar: "🏥",
        title: "Medical Agent",
        subtitle: "Triage & ICU Capacity",
        color: "#059669",
        bgColor: "rgba(5, 150, 105, 0.12)",
        borderColor: "rgba(5, 150, 105, 0.35)",
    },
    GeospatialAgent: {
        avatar: "🗺️",
        title: "Geospatial Agent",
        subtitle: "Perimeter & Road Ingress",
        color: "#d97706",
        bgColor: "rgba(217, 119, 6, 0.12)",
        borderColor: "rgba(217, 119, 6, 0.35)",
    },
    CommanderAgent: {
        avatar: "🎖️",
        title: "Commander Agent",
        subtitle: "Synthesis & Conflict Resolution",
        color: "#7c3aed",
        bgColor: "rgba(124, 58, 237, 0.12)",
        borderColor: "rgba(124, 58, 237, 0.35)",
    },
    FieldIntelligenceFeed: {
        avatar: "📣",
        title: "Field Intelligence Feed",
        subtitle: "Live Citizen & Ground Reports",
        color: "#0ea5e9",
        bgColor: "rgba(14, 165, 233, 0.12)",
        borderColor: "rgba(14, 165, 233, 0.35)",
    },
};

export function BlackboardModal({ isOpen, onClose, incident, onReviewInDecisions }) {
    const [messages, setMessages] = useState([]);
    const [loading, setLoading] = useState(false);
    const [runningRound, setRunningRound] = useState(false);
    const [error, setError] = useState(null);

    const incidentId = incident?.id;

    const loadHistory = useCallback(async () => {
        if (!incidentId) return;
        setLoading(true);
        setError(null);
        try {
            const data = await blackboardService.getBlackboardMessages(incidentId);
            setMessages(data);
        } catch (err) {
            console.error("[Blackboard] Error fetching messages:", err);
            setError("Failed to load blackboard history.");
        } finally {
            setLoading(false);
        }
    }, [incidentId]);

    useEffect(() => {
        if (isOpen && incidentId) {
            loadHistory();
        } else {
            setMessages([]);
        }
    }, [isOpen, incidentId, loadHistory]);

    const handleRunRound = async () => {
        if (!incidentId) return;
        setRunningRound(true);
        setError(null);
        try {
            const result = await blackboardService.runBlackboardRound(incidentId);
            if (result?.messages) {
                setMessages((prev) => [...prev, ...result.messages]);
            } else {
                await loadHistory();
            }
        } catch (err) {
            console.error("[Blackboard] Error executing coordination round:", err);
            setError("Failed to execute coordination round.");
        } finally {
            setRunningRound(false);
        }
    };

    if (!isOpen || !incident) return null;

    // Group messages by round
    const groupedByRound = messages.reduce((acc, msg) => {
        const round = msg.round_number || 1;
        if (!acc[round]) acc[round] = [];
        acc[round].push(msg);
        return acc;
    }, {});

    return (
        <div className="modal-backdrop" onClick={onClose}>
            <div
                className="modal-box blackboard-modal"
                onClick={(e) => e.stopPropagation()}
                style={{ maxWidth: 840, width: "90%", maxHeight: "88vh", display: "flex", flexDirection: "column" }}
            >
                {/* Modal Header */}
                <div className="modal-header" style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                        <span style={{ fontSize: "1.5rem" }}>🤖</span>
                        <div>
                            <h3 style={{ margin: 0 }}>Multi-Agent Coordination Blackboard (Rule-Based)</h3>
                            <span style={{ fontSize: "0.85rem", color: "#94a3b8" }}>
                                Incident #{incident.id}: {incident.title} ({incident.disaster_type} — {incident.severity})
                            </span>
                        </div>
                    </div>
                    <button className="modal-close-btn" onClick={onClose} style={{ cursor: "pointer" }}>✕</button>
                </div>

                {/* Actions Bar */}
                <div
                    style={{
                        padding: "12px 20px",
                        background: "#0f172a",
                        borderBottom: "1px solid rgba(255,255,255,0.08)",
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                    }}
                >
                    <div style={{ fontSize: "0.85rem", color: "#94a3b8" }}>
                        Shared State: <strong>{messages.length} deliberation messages</strong> across{" "}
                        <strong>{Object.keys(groupedByRound).length} round(s)</strong>
                    </div>
                    <button
                        type="button"
                        data-testid="run-blackboard-btn"
                        onClick={handleRunRound}
                        disabled={runningRound}
                        style={{
                            padding: "8px 16px",
                            background: "linear-gradient(135deg, #6366f1, #4f46e5)",
                            color: "white",
                            border: "none",
                            borderRadius: "6px",
                            fontWeight: 600,
                            cursor: runningRound ? "not-allowed" : "pointer",
                            opacity: runningRound ? 0.7 : 1,
                        }}
                    >
                        <span>⚡</span>{" "}
                        {runningRound ? "Running Agents..." : "Run Rule-Based Coordination Round"}
                    </button>
                </div>

                {/* Deliberation Feed */}
                <div
                    className="blackboard-feed"
                    style={{
                        padding: "20px",
                        overflowY: "auto",
                        flex: 1,
                        display: "flex",
                        flexDirection: "column",
                        gap: 16,
                    }}
                >
                    {error && (
                        <div style={{ padding: "10px 14px", background: "rgba(239, 68, 68, 0.15)", color: "#f87171", borderRadius: 6, border: "1px solid rgba(239,68,68,0.3)" }}>
                            {error}
                        </div>
                    )}

                    {loading && messages.length === 0 ? (
                        <div style={{ textAlign: "center", padding: "40px 0", color: "#94a3b8" }}>
                            <div className="spinner" style={{ margin: "0 auto 12px" }} />
                            <p>Loading agent deliberation messages...</p>
                        </div>
                    ) : messages.length === 0 ? (
                        <div style={{ textAlign: "center", padding: "40px 0", color: "#94a3b8" }}>
                            <p style={{ fontSize: "1.1rem", margin: "0 0 8px" }}>No agent deliberation messages posted yet.</p>
                            <p style={{ fontSize: "0.85rem", margin: 0 }}>Click <strong>"Run Deliberation Round"</strong> to initiate cross-agent problem solving.</p>
                        </div>
                    ) : (
                        Object.entries(groupedByRound).map(([roundNum, roundMsgs]) => (
                            <div key={roundNum} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                                <div style={{ display: "flex", alignItems: "center", gap: 10, margin: "8px 0" }}>
                                    <div style={{ height: 1, flex: 1, background: "rgba(255,255,255,0.1)" }} />
                                    <span style={{ fontSize: "0.75rem", textTransform: "uppercase", letterSpacing: "1px", color: "#64748b", fontWeight: 700 }}>
                                        Coordination Round {roundNum}
                                    </span>
                                    <div style={{ height: 1, flex: 1, background: "rgba(255,255,255,0.1)" }} />
                                </div>

                                {roundMsgs.map((msg) => {
                                    const meta = AGENT_META[msg.agent_name] || {
                                        avatar: "🤖",
                                        title: msg.agent_name,
                                        subtitle: "Domain Agent",
                                        color: "#94a3b8",
                                        bgColor: "rgba(148, 163, 184, 0.1)",
                                        borderColor: "rgba(148, 163, 184, 0.3)",
                                    };
                                    const content = msg.content || {};

                                    return (
                                        <div
                                            key={msg.id}
                                            data-testid={`blackboard-message-${msg.id}`}
                                            style={{
                                                background: meta.bgColor,
                                                border: `1px solid ${meta.borderColor}`,
                                                borderRadius: 8,
                                                padding: "14px 16px",
                                                display: "flex",
                                                flexDirection: "column",
                                                gap: 8,
                                            }}
                                        >
                                            {/* Header */}
                                            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
                                                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                                                    <span style={{ fontSize: "1.2rem" }}>{meta.avatar}</span>
                                                    <div>
                                                        <strong style={{ color: meta.color, fontSize: "0.95rem" }}>{meta.title}</strong>
                                                        <span style={{ fontSize: "0.75rem", color: "#94a3b8", marginLeft: 8 }}>
                                                            ({meta.subtitle})
                                                        </span>
                                                    </div>
                                                </div>
                                                <span
                                                    style={{
                                                        padding: "2px 8px",
                                                        borderRadius: 4,
                                                        fontSize: "0.75rem",
                                                        fontWeight: 700,
                                                        background: "rgba(0,0,0,0.3)",
                                                        color: meta.color,
                                                        border: `1px solid ${meta.borderColor}`,
                                                    }}
                                                >
                                                    {msg.status}
                                                </span>
                                            </div>

                                            {/* Rationale text */}
                                            {content.rationale && (
                                                <p style={{ margin: 0, fontSize: "0.9rem", color: "#e2e8f0", lineHeight: 1.4 }}>
                                                    {content.rationale}
                                                </p>
                                            )}

                                            {/* Domain Specific Cards */}
                                            {msg.agent_name === "DispatcherAgent" && content.selected_team_id && (
                                                <div style={{ display: "flex", gap: 16, fontSize: "0.8rem", background: "rgba(0,0,0,0.2)", padding: "8px 12px", borderRadius: 6 }}>
                                                    <span>Fleet: <strong>{content.team_name}</strong></span>
                                                    <span>Type: <strong>{content.team_type}</strong></span>
                                                    <span>Distance: <strong>{content.distance_km} km</strong></span>
                                                    <span>ETA: <strong>{Math.round(content.estimated_eta_seconds / 60)} min</strong></span>
                                                    <span>Solver: <code>{content.solver_method}</code></span>
                                                </div>
                                            )}

                                            {msg.agent_name === "MedicalAgent" && content.recommended_hospital_id && (
                                                <div style={{ display: "flex", gap: 16, fontSize: "0.8rem", background: "rgba(0,0,0,0.2)", padding: "8px 12px", borderRadius: 6 }}>
                                                    <span>Hospital: <strong>{content.hospital_name}</strong></span>
                                                    <span>Avail Beds: <strong>{content.available_beds}</strong></span>
                                                    <span>Avail ICU: <strong>{content.available_icu}</strong></span>
                                                    <span>Capacity: <strong style={{ color: content.capacity_status === "OPTIMAL" ? "#34d399" : "#f87171" }}>{content.capacity_status}</strong></span>
                                                </div>
                                            )}

                                            {msg.agent_name === "GeospatialAgent" && (
                                                <div style={{ display: "flex", gap: 16, fontSize: "0.8rem", background: "rgba(0,0,0,0.2)", padding: "8px 12px", borderRadius: 6 }}>
                                                    <span>Perimeter: <strong>{content.hazard_radius_meters}m</strong></span>
                                                    <span>Blocked Roads: <strong>{content.blocked_roads_detected}</strong></span>
                                                    <span>Ingress: <strong>{content.safe_ingress_corridor}</strong></span>
                                                    <span>Detour: <strong>{content.detour_required ? "YES" : "NO"}</strong></span>
                                                </div>
                                            )}

                                            {msg.agent_name === "FieldIntelligenceFeed" && (
                                                <div style={{ display: "flex", flexWrap: "wrap", gap: 12, fontSize: "0.8rem", background: "rgba(0,0,0,0.2)", padding: "8px 12px", borderRadius: 6, color: "#e2e8f0" }}>
                                                    <span>Event: <strong>{msg.message_type}</strong></span>
                                                    {content.confidence != null && <span>Confidence: <strong>{Math.round(content.confidence * 100)}%</strong></span>}
                                                    {content.advisory_severity && <span>Advisory Severity: <strong>{content.advisory_severity}</strong></span>}
                                                    {content.proposed_severity && <span>Proposed Severity: <strong>{content.proposed_severity}</strong></span>}
                                                    {Array.isArray(content.hazards) && content.hazards.length > 0 && (
                                                        <span>Hazards: <strong>{content.hazards.join(", ")}</strong></span>
                                                    )}
                                                    {Array.isArray(content.blocked_roads) && content.blocked_roads.length > 0 && (
                                                        <span>Blocked Roads: <strong>{content.blocked_roads.join(", ")}</strong></span>
                                                    )}
                                                    {content.trigger_reason && <span>Reason: <strong>{content.trigger_reason}</strong></span>}
                                                </div>
                                            )}

                                            {msg.agent_name === "CommanderAgent" && (
                                                <div style={{ marginTop: 6, display: "flex", flexDirection: "column", gap: 8 }}>
                                                    {Array.isArray(content.conflict_resolutions) && content.conflict_resolutions.length > 0 && (
                                                        <div style={{ background: "rgba(0,0,0,0.25)", padding: "8px 12px", borderRadius: 6, fontSize: "0.85rem" }}>
                                                            <div style={{ fontWeight: 600, color: "#c084fc", marginBottom: 4 }}>
                                                                ⚖️ Cross-Agent Conflict Resolutions:
                                                            </div>
                                                            <ul style={{ margin: 0, paddingLeft: 18, color: "#cbd5e1" }}>
                                                                {content.conflict_resolutions.map((res, i) => (
                                                                    <li key={i}>{res}</li>
                                                                ))}
                                                            </ul>
                                                        </div>
                                                    )}

                                                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 4 }}>
                                                        <span style={{ fontSize: "0.8rem", color: "#94a3b8" }}>
                                                            Generated Decision #{content.proposed_decision_id} (Status: <code>{content.status}</code>)
                                                        </span>
                                                        {content.proposed_decision_id && onReviewInDecisions && (
                                                            <button
                                                                type="button"
                                                                data-testid="review-in-decisions-btn"
                                                                onClick={() => onReviewInDecisions(content.proposed_decision_id)}
                                                                style={{
                                                                    padding: "6px 14px",
                                                                    background: "#3b82f6",
                                                                    color: "white",
                                                                    border: "none",
                                                                    borderRadius: 6,
                                                                    fontWeight: 600,
                                                                    fontSize: "0.85rem",
                                                                    cursor: "pointer",
                                                                }}
                                                            >
                                                                🎯 Review in AI Decisions →
                                                            </button>
                                                        )}
                                                    </div>
                                                </div>
                                            )}
                                        </div>
                                    );
                                })}
                            </div>
                        ))
                    )}
                </div>

                {/* Footer */}
                <div style={{ padding: "14px 20px", background: "#0b0f19", borderTop: "1px solid rgba(255,255,255,0.08)", display: "flex", justifyContent: "flex-end" }}>
                    <button
                        type="button"
                        onClick={onClose}
                        style={{ padding: "8px 18px", background: "#334155", color: "white", border: "none", borderRadius: 6, cursor: "pointer", fontWeight: 600 }}
                    >
                        Close Blackboard
                    </button>
                </div>
            </div>
        </div>
    );
}

export default BlackboardModal;
