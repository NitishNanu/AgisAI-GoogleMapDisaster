/**
 * AegisAI Replay Timeline Scrubber (Flight Recorder)
 *
 * Implements:
 * - Timeline slider across available simulation ticks
 * - Named checkpoint markers on slider track with jump-to-tick
 * - Play/Pause playback with speed controls (0.5x, 1x, 2x, 4x)
 * - Step forward (+1) and step backward (-1)
 * - Debounced backend requests and client-side snapshot caching
 * - Loading and error states (including 404 out-of-range display)
 * - "Return to live" button to resume real-time digital twin tracking
 * - Role-gating to COMMANDER and ADMIN
 */

import React, { useState, useEffect, useRef, useCallback } from "react";
import simulationService from "../../services/simulationService";
import { useAuth } from "../../context/AuthContext";

export function ReplayScrubberPanel({
    currentTick = 0,
    isReplayMode = false,
    onSelectSnapshot,
    onReturnToLive,
    maxCacheEntries = 100,
}) {
    const { user, hasRole } = useAuth();
    const canAccessReplay = hasRole
        ? hasRole(["ADMIN", "COMMANDER"])
        : user?.role === "ADMIN" || user?.role === "COMMANDER";

    const [history, setHistory] = useState([]);
    const [checkpoints, setCheckpoints] = useState([]);
    const [selectedTick, setSelectedTick] = useState(currentTick);
    const [currentSnapshot, setCurrentSnapshot] = useState(null);
    const [isPlaying, setIsPlaying] = useState(false);
    const [speedMultiplier, setSpeedMultiplier] = useState(1);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState(null);
    const [checkpointName, setCheckpointName] = useState("");
    const [savingCheckpoint, setSavingCheckpoint] = useState(false);

    // In-memory LRU snapshot cache: tick -> snapshot
    const snapshotCache = useRef(new Map());
    const playTimerRef = useRef(null);
    const debounceTimerRef = useRef(null);

    const getCachedSnapshot = useCallback((tick) => {
        if (!snapshotCache.current.has(tick)) return null;
        const val = snapshotCache.current.get(tick);
        // Refresh LRU order by deleting and re-inserting
        snapshotCache.current.delete(tick);
        snapshotCache.current.set(tick, val);
        return val;
    }, []);

    const setCachedSnapshot = useCallback((tick, snapshot) => {
        if (snapshotCache.current.has(tick)) {
            snapshotCache.current.delete(tick);
        } else if (snapshotCache.current.size >= maxCacheEntries) {
            // Evict oldest (first key in Map insertion order)
            const oldestKey = snapshotCache.current.keys().next().value;
            snapshotCache.current.delete(oldestKey);
        }
        snapshotCache.current.set(tick, snapshot);
    }, [maxCacheEntries]);

    // Min and max tick available
    const minTick = history.length > 0 ? Math.min(...history.map((h) => h.tick)) : 0;
    const maxTick = Math.max(
        currentTick,
        history.length > 0 ? Math.max(...history.map((h) => h.tick)) : 0
    );

    // Fetch replay history and checkpoints
    const fetchHistoryAndCheckpoints = useCallback(async () => {
        try {
            const [histData, cpData] = await Promise.all([
                simulationService.getReplayHistory(100),
                simulationService.getCheckpoints().catch(() => []),
            ]);
            setHistory(histData || []);
            setCheckpoints(cpData || []);
        } catch (err) {
            console.error("Failed to load replay history:", err);
        }
    }, []);

    useEffect(() => {
        if (canAccessReplay) {
            fetchHistoryAndCheckpoints();
        }
    }, [canAccessReplay, fetchHistoryAndCheckpoints]);

    // Keep selectedTick in sync with currentTick when not in replay mode
    useEffect(() => {
        if (!isReplayMode) {
            setSelectedTick(currentTick);
        }
    }, [currentTick, isReplayMode]);

    // Fetch snapshot for a specific tick (with LRU cache check)
    const loadSnapshotForTick = useCallback(async (tick) => {
        const cached = getCachedSnapshot(tick);
        if (cached) {
            setCurrentSnapshot(cached);
            setError(null);
            if (onSelectSnapshot) {
                onSelectSnapshot(cached);
            }
            return;
        }

        setLoading(true);
        setError(null);
        try {
            const snapshot = await simulationService.seekReplayTick(tick);
            if (snapshot) {
                setCachedSnapshot(tick, snapshot);
                setCurrentSnapshot(snapshot);
                if (onSelectSnapshot) {
                    onSelectSnapshot(snapshot);
                }
            } else {
                setError(`No snapshot data returned for tick ${tick}.`);
            }
        } catch (err) {
            console.error(`Error seeking tick ${tick}:`, err);
            const msg =
                err?.response?.data?.detail ||
                err?.response?.data?.message ||
                `Failed to seek tick ${tick}.`;
            setError(msg);
        } finally {
            setLoading(false);
        }
    }, [getCachedSnapshot, setCachedSnapshot, onSelectSnapshot]);

    // Debounced seek for slider dragging
    const handleSliderChange = (e) => {
        const tick = parseInt(e.target.value, 10);
        setSelectedTick(tick);
        if (isPlaying) {
            setIsPlaying(false);
        }

        if (debounceTimerRef.current) {
            clearTimeout(debounceTimerRef.current);
        }

        debounceTimerRef.current = setTimeout(() => {
            loadSnapshotForTick(tick);
        }, 120);
    };

    // Step backward
    const handleStepBack = () => {
        if (isPlaying) setIsPlaying(false);
        const nextTick = Math.max(minTick, selectedTick - 1);
        setSelectedTick(nextTick);
        loadSnapshotForTick(nextTick);
    };

    // Step forward
    const handleStepForward = () => {
        if (isPlaying) setIsPlaying(false);
        const nextTick = Math.min(maxTick, selectedTick + 1);
        setSelectedTick(nextTick);
        loadSnapshotForTick(nextTick);
    };

    // Jump to specific checkpoint
    const handleJumpToCheckpoint = (tick) => {
        if (isPlaying) setIsPlaying(false);
        setSelectedTick(tick);
        loadSnapshotForTick(tick);
    };

    // Save checkpoint
    const handleCreateCheckpoint = async (e) => {
        e.preventDefault();
        if (!checkpointName.trim()) return;

        setSavingCheckpoint(true);
        try {
            const res = await simulationService.createCheckpoint(checkpointName.trim());
            setCheckpoints((prev) => [
                ...prev,
                {
                    name: checkpointName.trim(),
                    tick: selectedTick,
                    timestamp: new Date().toISOString(),
                },
            ]);
            setCheckpointName("");
            fetchHistoryAndCheckpoints();
        } catch (err) {
            console.error("Failed to create checkpoint:", err);
            setError("Failed to create named checkpoint.");
        } finally {
            setSavingCheckpoint(false);
        }
    };

    // Playback loop
    useEffect(() => {
        if (!isPlaying) {
            if (playTimerRef.current) {
                clearInterval(playTimerRef.current);
                playTimerRef.current = null;
            }
            return;
        }

        const intervalMs = Math.round(1000 / speedMultiplier);
        playTimerRef.current = setInterval(() => {
            setSelectedTick((prevTick) => {
                if (prevTick >= maxTick) {
                    setIsPlaying(false);
                    return prevTick;
                }
                const nextTick = prevTick + 1;
                loadSnapshotForTick(nextTick);
                return nextTick;
            });
        }, intervalMs);

        return () => {
            if (playTimerRef.current) {
                clearInterval(playTimerRef.current);
            }
        };
    }, [isPlaying, speedMultiplier, maxTick, loadSnapshotForTick]);

    // Handle Return to Live
    const handleReturnToLiveClick = () => {
        setIsPlaying(false);
        setCurrentSnapshot(null);
        setError(null);
        setSelectedTick(currentTick);
        if (onReturnToLive) {
            onReturnToLive();
        }
    };

    // Role gate fallback
    if (!canAccessReplay) {
        return (
            <div className="simulation-timeline-card replay-locked-card" data-testid="replay-locked-notice">
                <div className="timeline-header">
                    <div className="timeline-title">
                        <span>⏱️</span>
                        <h4>Flight Recorder Replay</h4>
                    </div>
                    <span className="timeline-badge">Tick #{currentTick}</span>
                </div>
                <div className="replay-locked-msg" style={{ padding: "12px", background: "#1e293b", borderRadius: "6px", color: "#94a3b8", fontSize: "12px" }}>
                    🔒 <strong>Clearance Required:</strong> The Simulation Replay Timeline Scrubber is restricted to <strong>COMMANDER</strong> or <strong>ADMIN</strong> roles. Your role: <em>{user?.role || "GUEST"}</em>.
                </div>
            </div>
        );
    }

    const trackSpan = Math.max(1, maxTick - minTick);
    const progressPercent = Math.min(100, Math.max(0, ((selectedTick - minTick) / trackSpan) * 100));

    return (
        <div className="simulation-timeline-card replay-scrubber-panel" data-testid="replay-scrubber-panel">
            {/* REPLAY ACTIVE BANNER */}
            {isReplayMode && (
                <div className="replay-active-banner" role="alert" data-testid="replay-active-banner" style={{
                    background: "linear-gradient(90deg, #b91c1c, #dc2626)",
                    color: "#ffffff",
                    padding: "8px 12px",
                    borderRadius: "6px",
                    marginBottom: "10px",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    fontWeight: 600,
                    fontSize: "12px",
                    boxShadow: "0 2px 8px rgba(220, 38, 38, 0.4)",
                }}>
                    <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                        <span className="replay-pulse-indicator" style={{
                            width: "10px",
                            height: "10px",
                            borderRadius: "50%",
                            background: "#fee2e2",
                            display: "inline-block",
                            animation: "pulse 1.5s infinite",
                        }} />
                        <span>⚠️ REPLAY — not live (Tick #{selectedTick})</span>
                    </div>
                    <button
                        type="button"
                        className="btn-return-live"
                        data-testid="return-to-live-btn"
                        onClick={handleReturnToLiveClick}
                        style={{
                            background: "#ffffff",
                            color: "#991b1b",
                            border: "none",
                            padding: "4px 10px",
                            borderRadius: "4px",
                            cursor: "pointer",
                            fontWeight: 700,
                            fontSize: "11px",
                        }}
                    >
                        Return to live 🔴
                    </button>
                </div>
            )}

            {/* HEADER */}
            <div className="timeline-header">
                <div className="timeline-title">
                    <span>⏱️</span>
                    <h4>Simulation Timeline Scrubber</h4>
                </div>
                <div style={{ display: "flex", gap: "6px", alignItems: "center" }}>
                    <span className="timeline-badge">
                        Tick #{selectedTick} / {maxTick}
                    </span>
                    {isReplayMode && (
                        <span style={{ fontSize: "10px", background: "#f59e0b", color: "#000", padding: "2px 6px", borderRadius: "4px", fontWeight: "bold" }}>
                            REPLAY
                        </span>
                    )}
                </div>
            </div>

            {/* ERROR / LOADING NOTICES */}
            {loading && (
                <div className="replay-status-loading" data-testid="replay-loading" style={{ color: "#38bdf8", fontSize: "11px", margin: "4px 0" }}>
                    ⏳ Seeking historical tick #{selectedTick}...
                </div>
            )}
            {error && (
                <div className="replay-status-error" role="alert" data-testid="replay-error" style={{
                    color: "#fca5a5",
                    background: "rgba(239, 68, 68, 0.15)",
                    border: "1px solid #ef4444",
                    borderRadius: "4px",
                    padding: "6px 8px",
                    fontSize: "11px",
                    margin: "6px 0",
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                }}>
                    <span>{error}</span>
                    <button
                        type="button"
                        onClick={() => setError(null)}
                        style={{ background: "transparent", border: "none", color: "#fca5a5", cursor: "pointer", fontWeight: "bold" }}
                    >
                        ✕
                    </button>
                </div>
            )}

            {/* SLIDER WITH CHECKPOINTS */}
            <div className="timeline-bar-container" style={{ position: "relative", margin: "14px 0 10px 0" }}>
                <input
                    type="range"
                    min={minTick}
                    max={maxTick}
                    value={selectedTick}
                    onChange={handleSliderChange}
                    className="replay-slider"
                    data-testid="replay-slider"
                    aria-label="Simulation Tick Scrubber"
                    style={{
                        width: "100%",
                        cursor: "pointer",
                        accentColor: isReplayMode ? "#ef4444" : "#38bdf8",
                    }}
                />

                {/* Checkpoint Markers on the Slider */}
                {checkpoints.length > 0 && (
                    <div className="checkpoint-markers-overlay" style={{
                        position: "relative",
                        width: "100%",
                        height: "12px",
                        marginTop: "-4px",
                    }}>
                        {checkpoints.map((cp, idx) => {
                            const cpPercent = Math.min(
                                100,
                                Math.max(0, ((cp.tick - minTick) / trackSpan) * 100)
                            );
                            return (
                                <button
                                    key={`marker-${idx}`}
                                    type="button"
                                    className="checkpoint-marker-pin"
                                    data-testid={`checkpoint-pin-${cp.name}`}
                                    title={`Checkpoint: ${cp.name} (Tick ${cp.tick})`}
                                    onClick={() => handleJumpToCheckpoint(cp.tick)}
                                    style={{
                                        position: "absolute",
                                        left: `${cpPercent}%`,
                                        top: 0,
                                        transform: "translateX(-50%)",
                                        width: "10px",
                                        height: "10px",
                                        borderRadius: "50%",
                                        background: "#f59e0b",
                                        border: "1px solid #fff",
                                        cursor: "pointer",
                                        padding: 0,
                                    }}
                                />
                            );
                        })}
                    </div>
                )}

                <div className="timeline-ticks-labels" style={{ display: "flex", justifyContent: "space-between", fontSize: "10px", color: "#64748b", marginTop: "4px" }}>
                    <span>Tick {minTick}</span>
                    <span>Tick {Math.round(minTick + trackSpan * 0.5)}</span>
                    <span>Tick {maxTick}</span>
                </div>
            </div>

            {/* CONTROLS ROW: Play/Pause, Step Back/Forward, Speed, Return to Live */}
            <div className="replay-controls-toolbar" style={{
                display: "flex",
                flexWrap: "wrap",
                gap: "6px",
                alignItems: "center",
                justifyContent: "space-between",
                padding: "8px 0",
                borderTop: "1px solid #1e293b",
                borderBottom: "1px solid #1e293b",
                marginBottom: "10px",
            }}>
                <div style={{ display: "flex", gap: "4px", alignItems: "center" }}>
                    <button
                        type="button"
                        onClick={handleStepBack}
                        disabled={selectedTick <= minTick}
                        className="btn-replay-step"
                        data-testid="replay-step-back"
                        title="Step Backward 1 Tick"
                        style={{
                            background: "#1e293b",
                            color: "#f8fafc",
                            border: "1px solid #334155",
                            borderRadius: "4px",
                            padding: "4px 8px",
                            cursor: selectedTick <= minTick ? "not-allowed" : "pointer",
                            fontSize: "11px",
                        }}
                    >
                        ⏮ -1
                    </button>
                    <button
                        type="button"
                        onClick={() => setIsPlaying(!isPlaying)}
                        className="btn-replay-play"
                        data-testid="replay-play-pause"
                        style={{
                            background: isPlaying ? "#f59e0b" : "#2563eb",
                            color: "#ffffff",
                            border: "none",
                            borderRadius: "4px",
                            padding: "4px 12px",
                            cursor: "pointer",
                            fontWeight: 700,
                            fontSize: "11px",
                        }}
                    >
                        {isPlaying ? "⏸ Pause" : "▶ Play"}
                    </button>
                    <button
                        type="button"
                        onClick={handleStepForward}
                        disabled={selectedTick >= maxTick}
                        className="btn-replay-step"
                        data-testid="replay-step-forward"
                        title="Step Forward 1 Tick"
                        style={{
                            background: "#1e293b",
                            color: "#f8fafc",
                            border: "1px solid #334155",
                            borderRadius: "4px",
                            padding: "4px 8px",
                            cursor: selectedTick >= maxTick ? "not-allowed" : "pointer",
                            fontSize: "11px",
                        }}
                    >
                        +1 ⏭
                    </button>
                </div>

                {/* Speed Multipliers */}
                <div style={{ display: "flex", gap: "2px", alignItems: "center" }}>
                    <span style={{ fontSize: "10px", color: "#64748b", marginRight: "2px" }}>Speed:</span>
                    {[0.5, 1, 2, 4].map((spd) => (
                        <button
                            key={spd}
                            type="button"
                            onClick={() => setSpeedMultiplier(spd)}
                            className={`btn-replay-speed ${speedMultiplier === spd ? "active" : ""}`}
                            data-testid={`speed-${spd}x`}
                            style={{
                                background: speedMultiplier === spd ? "#0284c7" : "#1e293b",
                                color: speedMultiplier === spd ? "#ffffff" : "#94a3b8",
                                border: "1px solid #334155",
                                borderRadius: "3px",
                                padding: "2px 5px",
                                fontSize: "10px",
                                cursor: "pointer",
                            }}
                        >
                            {spd}x
                        </button>
                    ))}
                </div>

                {/* Return to Live Button (when in replay) */}
                {isReplayMode && (
                    <button
                        type="button"
                        onClick={handleReturnToLiveClick}
                        className="btn-return-live-secondary"
                        data-testid="return-to-live-secondary"
                        style={{
                            background: "transparent",
                            color: "#ef4444",
                            border: "1px solid #ef4444",
                            borderRadius: "4px",
                            padding: "3px 8px",
                            cursor: "pointer",
                            fontSize: "10px",
                            fontWeight: 700,
                        }}
                    >
                        Live Mode
                    </button>
                )}
            </div>

            {/* SNAPSHOT QUICK STATS (if tick snapshot active) */}
            {currentSnapshot && (
                <div className="replay-snapshot-kpis" data-testid="replay-kpi-summary" style={{
                    display: "grid",
                    gridTemplateColumns: "repeat(3, 1fr)",
                    gap: "6px",
                    background: "#1e293b",
                    padding: "8px",
                    borderRadius: "6px",
                    marginBottom: "10px",
                    fontSize: "11px",
                }}>
                    <div>
                        <span style={{ color: "#94a3b8" }}>Safe:</span>{" "}
                        <strong style={{ color: "#22c55e" }}>{currentSnapshot.safe_citizens}</strong>
                    </div>
                    <div>
                        <span style={{ color: "#94a3b8" }}>Endangered:</span>{" "}
                        <strong style={{ color: "#f59e0b" }}>{currentSnapshot.endangered_citizens}</strong>
                    </div>
                    <div>
                        <span style={{ color: "#94a3b8" }}>Injured:</span>{" "}
                        <strong style={{ color: "#ef4444" }}>{currentSnapshot.injured_citizens}</strong>
                    </div>
                    <div>
                        <span style={{ color: "#94a3b8" }}>Damaged Bldgs:</span>{" "}
                        <strong style={{ color: "#cbd5e1" }}>{currentSnapshot.damaged_buildings || 0}</strong>
                    </div>
                    <div>
                        <span style={{ color: "#94a3b8" }}>Incidents:</span>{" "}
                        <strong style={{ color: "#38bdf8" }}>{currentSnapshot.active_incidents || 0}</strong>
                    </div>
                    <div>
                        <span style={{ color: "#94a3b8" }}>Evacuating:</span>{" "}
                        <strong style={{ color: "#60a5fa" }}>{currentSnapshot.evacuating_citizens || 0}</strong>
                    </div>
                </div>
            )}

            {/* CHECKPOINTS CREATION & LIST */}
            <div className="timeline-checkpoint-form-row">
                <form onSubmit={handleCreateCheckpoint} style={{ display: "flex", gap: "6px", width: "100%", marginBottom: "6px" }}>
                    <input
                        type="text"
                        placeholder="Checkpoint Name (e.g. Surge Peak)..."
                        value={checkpointName}
                        onChange={(e) => setCheckpointName(e.target.value)}
                        className="checkpoint-input"
                        data-testid="checkpoint-name-input"
                        style={{
                            flex: 1,
                            background: "#1e293b",
                            border: "1px solid #334155",
                            color: "#f8fafc",
                            padding: "4px 8px",
                            borderRadius: "4px",
                            fontSize: "11px",
                        }}
                    />
                    <button
                        type="submit"
                        disabled={savingCheckpoint || !checkpointName.trim()}
                        className="btn-checkpoint-save"
                        data-testid="checkpoint-save-btn"
                        style={{
                            background: "#059669",
                            color: "#ffffff",
                            border: "none",
                            borderRadius: "4px",
                            padding: "4px 8px",
                            cursor: savingCheckpoint || !checkpointName.trim() ? "not-allowed" : "pointer",
                            fontSize: "11px",
                            fontWeight: 600,
                        }}
                    >
                        {savingCheckpoint ? "Saving..." : "💾 Save"}
                    </button>
                </form>

                {checkpoints.length > 0 && (
                    <div className="checkpoints-chips-row" style={{ display: "flex", flexWrap: "wrap", gap: "4px" }}>
                        {checkpoints.map((cp, idx) => (
                            <button
                                key={`chip-${idx}`}
                                type="button"
                                className={`checkpoint-chip ${selectedTick === cp.tick ? "active" : ""}`}
                                data-testid={`checkpoint-chip-${cp.name}`}
                                onClick={() => handleJumpToCheckpoint(cp.tick)}
                                style={{
                                    background: selectedTick === cp.tick ? "#f59e0b" : "#334155",
                                    color: selectedTick === cp.tick ? "#000" : "#cbd5e1",
                                    border: "none",
                                    borderRadius: "12px",
                                    padding: "2px 8px",
                                    fontSize: "10px",
                                    cursor: "pointer",
                                    display: "flex",
                                    alignItems: "center",
                                    gap: "3px",
                                }}
                            >
                                <span>📍</span> {cp.name} (#{cp.tick})
                            </button>
                        ))}
                    </div>
                )}
            </div>
        </div>
    );
}

export default ReplayScrubberPanel;
