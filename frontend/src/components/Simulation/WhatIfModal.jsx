/**
 * AegisAI What-If Scenario Analyzer Modal
 * Clones simulation state into isolated sandbox instances and tests policy interventions.
 */

import React, { useState } from "react";
import simulationService from "../../services/simulationService";

export function WhatIfModal({ isOpen, onClose }) {
    const [strategy, setStrategy] = useState("AI_DYNAMIC_EVACUATION");
    const [name, setName] = useState("Dynamic Evacuation & Shelter Surge");
    const [ticks, setTicks] = useState(15);
    const [evacMultiplier, setEvacMultiplier] = useState(1.5);
    const [panicReduction, setPanicReduction] = useState(0.6);
    const [shelterMultiplier, setShelterMultiplier] = useState(1.3);
    const [loading, setLoading] = useState(false);
    const [result, setResult] = useState(null);
    const [error, setError] = useState(null);

    if (!isOpen) return null;

    const handleRunAnalysis = async (e) => {
        e.preventDefault();
        setLoading(true);
        setError(null);

        try {
            const payload = {
                name,
                strategy,
                ticks: Number(ticks),
                evacuation_speed_multiplier: Number(evacMultiplier),
                panic_reduction_factor: Number(panicReduction),
                shelter_capacity_multiplier: Number(shelterMultiplier),
            };

            const data = await simulationService.runWhatIf(payload);
            setResult(data);
        } catch (err) {
            console.error("What-If simulation failed:", err);
            setError(err?.response?.data?.message || err?.message || "Failed to execute What-If scenario.");
        } finally {
            setLoading(false);
        }
    };

    return (
        <div className="modal-overlay" onClick={onClose}>
            <div className="whatif-modal-card" onClick={(e) => e.stopPropagation()}>
                {/* HEADER */}
                <div className="auth-modal-header">
                    <div>
                        <h2>🧠 What-If AI Strategy & Scenario Lab</h2>
                        <p>Simulate predictive intervention policies in an isolated Digital Twin sandbox.</p>
                    </div>
                    <button className="modal-close-btn" onClick={onClose}>✕</button>
                </div>

                <div className="whatif-body">
                    {/* CONFIGURATION FORM */}
                    <form className="whatif-form" onSubmit={handleRunAnalysis}>
                        <div className="form-group">
                            <label>Scenario Name</label>
                            <input
                                type="text"
                                value={name}
                                onChange={(e) => setName(e.target.value)}
                                placeholder="e.g. Rapid Route Clearance"
                                required
                            />
                        </div>

                        <div className="form-group">
                            <label>Intervention Policy Strategy</label>
                            <select value={strategy} onChange={(e) => setStrategy(e.target.value)}>
                                <option value="AI_DYNAMIC_EVACUATION">🏃 AI Dynamic Evacuation (Proactive route re-routing)</option>
                                <option value="SHELTER_CAPACITY_SURGE">⛺ Shelter Capacity Surge (Open secondary emergency sites)</option>
                                <option value="RAPID_CONGESTION_CLEARING">🚦 Rapid Road Clearing (Prioritize emergency corridors)</option>
                                <option value="MAXIMUM_RESCUE_PRIORITY">🚑 Maximum Rescue Priority (Immediate multi-unit dispatch)</option>
                            </select>
                        </div>

                        <div className="whatif-sliders-grid">
                            <div className="slider-group">
                                <label>Evacuation Speed: {evacMultiplier}x</label>
                                <input
                                    type="range"
                                    min="1.0"
                                    max="3.0"
                                    step="0.1"
                                    value={evacMultiplier}
                                    onChange={(e) => setEvacMultiplier(e.target.value)}
                                />
                            </div>

                            <div className="slider-group">
                                <label>Panic Reduction: {panicReduction}x</label>
                                <input
                                    type="range"
                                    min="0.1"
                                    max="1.0"
                                    step="0.1"
                                    value={panicReduction}
                                    onChange={(e) => setPanicReduction(e.target.value)}
                                />
                            </div>

                            <div className="slider-group">
                                <label>Shelter Capacity Surge: {shelterMultiplier}x</label>
                                <input
                                    type="range"
                                    min="1.0"
                                    max="2.5"
                                    step="0.1"
                                    value={shelterMultiplier}
                                    onChange={(e) => setShelterMultiplier(e.target.value)}
                                />
                            </div>

                            <div className="slider-group">
                                <label>Simulated Ticks: {ticks}</label>
                                <input
                                    type="range"
                                    min="5"
                                    max="30"
                                    step="5"
                                    value={ticks}
                                    onChange={(e) => setTicks(e.target.value)}
                                />
                            </div>
                        </div>

                        <button
                            type="submit"
                            className="auth-submit-btn"
                            disabled={loading}
                        >
                            {loading ? "Running Sandbox Simulation..." : "🚀 Execute Comparative Sandbox"}
                        </button>
                    </form>

                    {error && (
                        <div className="auth-error-alert" style={{ margin: "16px 0" }}>
                            ⚠️ {error}
                        </div>
                    )}

                    {/* COMPARATIVE RESULTS */}
                    {result && (
                        <div className="whatif-results-section" data-testid="whatif-results">
                            <h3>📊 Comparative Analysis Outcome</h3>

                            {(() => {
                                const baseline = result.baseline_scenario || result.baseline_outcome || null;
                                const intervened = result.intervened_scenario || result.intervened_outcome || null;

                                if (!baseline && !intervened) {
                                    return (
                                        <div className="whatif-empty-state" data-testid="whatif-no-data" style={{ padding: "20px", textAlign: "center", color: "var(--text-muted, #94a3b8)" }}>
                                            ⚠️ Comparative simulation outcome data unavailable from backend engine.
                                        </div>
                                    );
                                }

                                const getSafe = (o) => o?.final_safe_citizens ?? o?.safe_citizens ?? "—";
                                const getInjured = (o) => o?.final_casualties ?? o?.injured_citizens ?? "—";
                                const getEndangered = (o) => o?.endangered_citizens ?? (o?.timeline?.[o?.timeline?.length - 1]?.endangered_citizens) ?? "—";

                                return (
                                    <>
                                        <div className="comparison-cards-grid">
                                            <div className="result-card baseline">
                                                <h4>📍 Baseline (No Intervention)</h4>
                                                <div className="metric-row">
                                                    <span>Safe Citizens:</span>
                                                    <strong>{getSafe(baseline)}</strong>
                                                </div>
                                                <div className="metric-row">
                                                    <span>Injured Citizens:</span>
                                                    <strong className="text-danger">{getInjured(baseline)}</strong>
                                                </div>
                                                <div className="metric-row">
                                                    <span>Endangered:</span>
                                                    <strong>{getEndangered(baseline)}</strong>
                                                </div>
                                            </div>

                                            <div className="result-card intervened">
                                                <h4>✨ With {strategy.replace(/_/g, " ")}</h4>
                                                <div className="metric-row">
                                                    <span>Safe Citizens:</span>
                                                    <strong className="text-success">{getSafe(intervened)}</strong>
                                                </div>
                                                <div className="metric-row">
                                                    <span>Injured Citizens:</span>
                                                    <strong className="text-success">{getInjured(intervened)}</strong>
                                                </div>
                                                <div className="metric-row">
                                                    <span>Endangered:</span>
                                                    <strong>{getEndangered(intervened)}</strong>
                                                </div>
                                            </div>
                                        </div>

                                        <div className="whatif-recommendation-box">
                                            <strong>💡 AI Strategy Assessment:</strong>
                                            {result.executive_recommendation ? (
                                                <p>{result.executive_recommendation}</p>
                                            ) : result.casualty_reduction_percentage !== undefined ? (
                                                <p>
                                                    Implementing this intervention is projected to reduce civilian casualties by{" "}
                                                    <strong>{typeof result.casualty_reduction_percentage === "number" ? result.casualty_reduction_percentage.toFixed(1) : result.casualty_reduction_percentage}%</strong>
                                                    {result.casualty_reduction_count != null ? ` (saving ${result.casualty_reduction_count} citizens)` : ""}.
                                                </p>
                                            ) : (
                                                <p style={{ color: "var(--text-muted, #94a3b8)", marginTop: "4px" }}>
                                                    Simulation completed. Review individual scenario metrics above.
                                                </p>
                                            )}
                                        </div>
                                    </>
                                );
                            })()}
                        </div>
                    )}
                </div>
            </div>
        </div>
    );
}

export default WhatIfModal;
