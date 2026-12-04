/**
 * AegisAI Public / Citizen Disaster Reporting Modal
 * Calls POST /api/v1/incidents (accessible to CITIZEN and all authenticated roles).
 */

import React, { useState } from "react";
import incidentService from "../../services/incidentService";

const QUICK_LOCATIONS = [
    { label: "Sector 17 Commercial Hub", lat: 30.7399, lon: 76.7830 },
    { label: "Sector 22 Residential Core", lat: 30.7339, lon: 76.7727 },
    { label: "PGI Medical Corridor", lat: 30.7646, lon: 76.7754 },
    { label: "Mohali Gateway", lat: 30.7046, lon: 76.7179 },
];

export function ReportIncidentModal({ isOpen, onClose, onIncidentReported }) {
    const [title, setTitle] = useState("");
    const [disasterType, setDisasterType] = useState("FIRE");
    const [severity, setSeverity] = useState("HIGH");
    const [description, setDescription] = useState("");
    const [latitude, setLatitude] = useState(30.7399);
    const [longitude, setLongitude] = useState(76.7830);
    const [peopleAffected, setPeopleAffected] = useState("");
    const [loading, setLoading] = useState(false);
    const [locating, setLocating] = useState(false);
    const [error, setError] = useState(null);

    if (!isOpen) return null;

    const handleUseMyLocation = () => {
        if (!navigator?.geolocation) {
            setError("Browser geolocation is unavailable. Enter coordinates or pick a preset.");
            return;
        }
        setLocating(true);
        setError(null);
        navigator.geolocation.getCurrentPosition(
            (pos) => {
                setLatitude(Number(pos.coords.latitude.toFixed(6)));
                setLongitude(Number(pos.coords.longitude.toFixed(6)));
                setLocating(false);
            },
            () => {
                setError("Could not access GPS location. Please choose a preset or enter coordinates.");
                setLocating(false);
            },
            { timeout: 8000 }
        );
    };

    const handleSubmit = async (e) => {
        e.preventDefault();
        const trimmedTitle = title.trim();
        if (trimmedTitle.length < 5) {
            setError("Please enter a short incident title (at least 5 characters).");
            return;
        }

        setLoading(true);
        setError(null);

        try {
            const payload = {
                title: trimmedTitle,
                description: description.trim() || null,
                disaster_type: disasterType,
                severity,
                latitude: Number(latitude),
                longitude: Number(longitude),
                estimated_affected_people: peopleAffected !== "" ? Math.max(0, Number(peopleAffected)) : null,
            };

            const created = await incidentService.createIncident(payload);
            setTitle("");
            setDescription("");
            setPeopleAffected("");
            if (onIncidentReported) {
                await onIncidentReported(created);
            }
            onClose();
        } catch (err) {
            console.error("Failed to report incident:", err);
            const detail = err?.response?.data?.message || err?.response?.data?.detail || err?.message;
            setError(detail || "Failed to submit emergency report.");
        } finally {
            setLoading(false);
        }
    };

    return (
        <div className="modal-overlay" onClick={onClose}>
            <div className="auth-modal-card" onClick={(e) => e.stopPropagation()} style={{ maxWidth: 520 }}>
                <div className="auth-modal-header">
                    <div>
                        <h2>📢 Report Emergency / Disaster</h2>
                        <p>Send a live incident report to AegisAI dispatchers and nearby rescue teams.</p>
                    </div>
                    <button className="modal-close-btn" onClick={onClose} type="button">✕</button>
                </div>

                <div className="quick-personas-section">
                    <div className="section-label" style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                        <span>📍 Quick Location Preset:</span>
                        <button
                            type="button"
                            onClick={handleUseMyLocation}
                            disabled={locating}
                            style={{
                                background: "rgba(59, 130, 246, 0.15)",
                                color: "#60a5fa",
                                border: "1px solid rgba(59, 130, 246, 0.35)",
                                borderRadius: 6,
                                padding: "3px 8px",
                                fontSize: 11,
                                cursor: "pointer",
                            }}
                        >
                            {locating ? "Locating..." : "📡 Use My GPS"}
                        </button>
                    </div>
                    <div className="personas-grid">
                        {QUICK_LOCATIONS.map((loc) => (
                            <button
                                key={loc.label}
                                type="button"
                                className="persona-chip"
                                onClick={() => {
                                    setLatitude(loc.lat);
                                    setLongitude(loc.lon);
                                }}
                            >
                                <span className="persona-icon">🎯</span>
                                <div className="persona-meta">
                                    <strong>{loc.label}</strong>
                                    <span className="badge-mini">{loc.lat.toFixed(3)}, {loc.lon.toFixed(3)}</span>
                                </div>
                            </button>
                        ))}
                    </div>
                </div>

                {error && <div className="auth-error-alert">⚠️ {error}</div>}

                <form className="auth-form" onSubmit={handleSubmit}>
                    <div className="form-group">
                        <label>What is happening? (Title)</label>
                        <input
                            type="text"
                            value={title}
                            onChange={(e) => setTitle(e.target.value)}
                            placeholder="e.g., Fire broke out on 2nd floor near Sector 17 market"
                            minLength={5}
                            maxLength={200}
                            required
                        />
                    </div>

                    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                        <div className="form-group">
                            <label>Disaster Type</label>
                            <select value={disasterType} onChange={(e) => setDisasterType(e.target.value)}>
                                <option value="FIRE">🔥 Fire</option>
                                <option value="FLOOD">🌊 Flood</option>
                                <option value="ACCIDENT">🚗 Road Accident</option>
                                <option value="BUILDING_COLLAPSE">🏚️ Building Collapse</option>
                                <option value="GAS_LEAK">☣️ Gas Leak</option>
                                <option value="HAZMAT">🧪 Chemical / Hazmat</option>
                                <option value="EARTHQUAKE">🌋 Earthquake</option>
                                <option value="LANDSLIDE">⛰️ Landslide</option>
                            </select>
                        </div>

                        <div className="form-group">
                            <label>Urgency / Severity</label>
                            <select value={severity} onChange={(e) => setSeverity(e.target.value)}>
                                <option value="LOW">🟡 LOW</option>
                                <option value="MEDIUM">🟠 MEDIUM</option>
                                <option value="HIGH">🔴 HIGH</option>
                                <option value="CRITICAL">🟣 CRITICAL</option>
                            </select>
                        </div>
                    </div>

                    <div className="form-group">
                        <label>Ground Details & Immediate Needs</label>
                        <textarea
                            rows={3}
                            value={description}
                            onChange={(e) => setDescription(e.target.value)}
                            placeholder="Describe injuries, blocked roads, smoke/water level, or people needing help..."
                            maxLength={2000}
                            style={{
                                width: "100%",
                                padding: "8px 10px",
                                borderRadius: 8,
                                background: "rgba(15, 23, 42, 0.7)",
                                color: "#f8fafc",
                                border: "1px solid rgba(148, 163, 184, 0.25)",
                                resize: "vertical",
                            }}
                        />
                    </div>

                    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 10 }}>
                        <div className="form-group">
                            <label>Latitude</label>
                            <input
                                type="number"
                                step="any"
                                value={latitude}
                                onChange={(e) => setLatitude(e.target.value)}
                                required
                            />
                        </div>
                        <div className="form-group">
                            <label>Longitude</label>
                            <input
                                type="number"
                                step="any"
                                value={longitude}
                                onChange={(e) => setLongitude(e.target.value)}
                                required
                            />
                        </div>
                        <div className="form-group">
                            <label>People Affected</label>
                            <input
                                type="number"
                                min="0"
                                value={peopleAffected}
                                onChange={(e) => setPeopleAffected(e.target.value)}
                                placeholder="Optional"
                            />
                        </div>
                    </div>

                    <button type="submit" className="auth-submit-btn" disabled={loading}>
                        {loading ? "Submitting Report..." : "🚨 Submit Emergency Report"}
                    </button>
                </form>
            </div>
        </div>
    );
}

export default ReportIncidentModal;
