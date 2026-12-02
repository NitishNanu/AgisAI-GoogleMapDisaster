import React, { useState, useEffect, useMemo, useCallback, useRef } from 'react';
import predictionService from '../../services/predictionService';
import wsManager from '../../services/websocketManager';
import TreeSHAPBarChart from '../Common/TreeSHAPBarChart';

/**
 * Custom Responsive SVG Line Chart for Casualty Horizon Projections.
 */
function CasualtyHorizonChart({ casualties, selectedHorizon }) {
  if (!casualties || !casualties.forecast || casualties.forecast.length === 0) {
    return <div className="pred-empty-chart">No casualty forecast data available.</div>;
  }

  const dataPoints = [
    {
      horizon: 0,
      label: 'Now',
      total: casualties.current_casualties,
      critical: casualties.current_critical,
      confidence: 1.0,
    },
    ...casualties.forecast.map((pt) => ({
      horizon: pt.horizon_minutes,
      label: `+${pt.horizon_minutes}m`,
      total: pt.expected_casualties,
      critical: pt.critical_patients,
      confidence: pt.confidence || 0.85,
    })),
  ];

  const maxVal = Math.max(...dataPoints.map((d) => d.total), 10) * 1.2;
  const width = 500;
  const height = 180;
  const padX = 40;
  const padY = 25;

  const getX = (idx) => padX + (idx / (dataPoints.length - 1)) * (width - 2 * padX);
  const getY = (val) => height - padY - (val / maxVal) * (height - 2 * padY);

  const totalPointsPath = dataPoints.map((d, i) => `${getX(i)},${getY(d.total)}`).join(' ');
  const criticalPointsPath = dataPoints.map((d, i) => `${getX(i)},${getY(d.critical)}`).join(' ');

  const totalAreaPath = `${getX(0)},${height - padY} ${totalPointsPath} ${getX(dataPoints.length - 1)},${height - padY}`;

  return (
    <div className="pred-chart-container">
      <div className="pred-chart-header">
        <div className="pred-chart-title">
          <span>Casualty & Critical Patient Projection</span>
          <span className="pred-confidence-tag">
            Confidence: {Math.round(dataPoints[dataPoints.length - 1].confidence * 100)}%
          </span>
        </div>
        <div className="pred-legend">
          <span className="legend-item"><span className="legend-dot total" /> Projected Total</span>
          <span className="legend-item"><span className="legend-dot critical" /> Critical / ALS</span>
        </div>
      </div>

      <svg viewBox={`0 0 ${width} ${height}`} className="pred-svg-chart">
        <defs>
          <linearGradient id="totalGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#ef4444" stopOpacity="0.4" />
            <stop offset="100%" stopColor="#ef4444" stopOpacity="0.0" />
          </linearGradient>
        </defs>

        {/* Grid lines */}
        {[0.25, 0.5, 0.75, 1.0].map((frac, idx) => {
          const y = height - padY - frac * (height - 2 * padY);
          return (
            <line
              key={idx}
              x1={padX}
              y1={y}
              x2={width - padX}
              y2={y}
              stroke="rgba(255,255,255,0.07)"
              strokeDasharray="3 3"
            />
          );
        })}

        {/* Area fill */}
        <polygon points={totalAreaPath} fill="url(#totalGrad)" />

        {/* Total line */}
        <polyline
          points={totalPointsPath}
          fill="none"
          stroke="#ef4444"
          strokeWidth="3"
          strokeLinecap="round"
          strokeLinejoin="round"
        />

        {/* Critical line */}
        <polyline
          points={criticalPointsPath}
          fill="none"
          stroke="#f59e0b"
          strokeWidth="2.5"
          strokeDasharray="4 2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />

        {/* Data points & labels */}
        {dataPoints.map((d, i) => {
          const cx = getX(i);
          const cyTotal = getY(d.total);
          const cyCrit = getY(d.critical);
          const isSelected = selectedHorizon === d.horizon;

          return (
            <g key={i}>
              <circle
                cx={cx}
                cy={cyTotal}
                r={isSelected ? 6 : 4.5}
                fill="#ef4444"
                stroke="#1e293b"
                strokeWidth="2"
              />
              <text x={cx} y={cyTotal - 10} textAnchor="middle" fill="#f87171" fontSize="11" fontWeight="bold">
                {d.total}
              </text>

              <circle
                cx={cx}
                cy={cyCrit}
                r={isSelected ? 5 : 3.5}
                fill="#f59e0b"
                stroke="#1e293b"
                strokeWidth="1.5"
              />

              <text x={cx} y={height - 8} textAnchor="middle" fill="#94a3b8" fontSize="10">
                {d.label}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

/**
 * Main Predictive Intelligence Command-Center Dashboard.
 */
export default function PredictiveDashboard({ onSelectIncident, simulationId }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [lastFetched, setLastFetched] = useState(() => Date.now());
  const [secondsAgo, setSecondsAgo] = useState(0);
  const [selectedHorizon, setSelectedHorizon] = useState(30);
  const [alertFilter, setAlertFilter] = useState('ALL');
  const [expandedAlertId, setExpandedAlertId] = useState(null);
  const [selectedShapIncidentId, setSelectedShapIncidentId] = useState('HORIZON');
  const hasDataRef = useRef(false);

  const fetchDashboard = useCallback(async (isBackground = false, forceRefresh = false) => {
    try {
      if (!isBackground) setLoading(true);
      const res = await predictionService.getPredictiveDashboard(simulationId, forceRefresh);
      if (res && res.data) {
        setData(res.data);
        hasDataRef.current = true;
        setLastFetched(Date.now());
        setError(null);
      }
    } catch (err) {
      console.error('Failed to fetch predictive dashboard:', err);
      if (err?.response?.status === 401 || err?.status === 401) {
        setError('Login required to access detailed predictive telemetry.');
      } else if (!hasDataRef.current) {
        setError('Predictive Intelligence engine currently unavailable.');
      }
    } finally {
      if (!isBackground) setLoading(false);
    }
  }, [simulationId]);

  useEffect(() => {
    fetchDashboard(false, false);

    // Real-time WebSocket prediction telemetry
    const unsubPred = wsManager.subscribe('prediction.updated', (eventData) => {
      if (eventData) {
        setData(eventData);
        hasDataRef.current = true;
        setLastFetched(Date.now());
        setError(null);
      }
    });

    const triggerLiveRefresh = () => fetchDashboard(true, true);
    const unsubSim = wsManager.subscribe('SIMULATION_TICK', triggerLiveRefresh);
    const unsubSimDelta = wsManager.subscribe('SIMULATION_TICK_DELTA', triggerLiveRefresh);
    const unsubIncCreated = wsManager.subscribe('INCIDENT_CREATED', triggerLiveRefresh);
    const unsubIncUpdated = wsManager.subscribe('INCIDENT_UPDATED', triggerLiveRefresh);
    const unsubMissionUpdated = wsManager.subscribe('MISSION_UPDATED', triggerLiveRefresh);

    const interval = setInterval(() => {
      fetchDashboard(true, true);
    }, 15000);

    return () => {
      if (typeof unsubPred === 'function') unsubPred();
      if (typeof unsubSim === 'function') unsubSim();
      if (typeof unsubSimDelta === 'function') unsubSimDelta();
      if (typeof unsubIncCreated === 'function') unsubIncCreated();
      if (typeof unsubIncUpdated === 'function') unsubIncUpdated();
      if (typeof unsubMissionUpdated === 'function') unsubMissionUpdated();
      clearInterval(interval);
    };
  }, [fetchDashboard]);

  // Live timer for stale indicator
  useEffect(() => {
    const timer = setInterval(() => {
      setSecondsAgo(Math.floor((Date.now() - lastFetched) / 1000));
    }, 1000);
    return () => clearInterval(timer);
  }, [lastFetched]);

  const filteredAlerts = useMemo(() => {
    if (!data || !data.alerts) return [];
    if (alertFilter === 'ALL') return data.alerts;
    return data.alerts.filter((a) => a.severity === alertFilter);
  }, [data, alertFilter]);

  const currentExplanation = useMemo(() => {
    if (!data) return null;
    if (selectedShapIncidentId === 'HORIZON') {
      return (
        data.horizon_explanations?.[String(selectedHorizon)] ||
        data.severity_explanation ||
        data.disaster_risk?.[0]?.severity_explanation
      );
    }
    if (selectedShapIncidentId === 'NOW') {
      return data.horizon_explanations?.['0'] || data.severity_explanation;
    }
    const incRisk = data.disaster_risk?.find(
      (r) => String(r.incident_id) === String(selectedShapIncidentId)
    );
    return incRisk?.severity_explanation || data.severity_explanation;
  }, [data, selectedHorizon, selectedShapIncidentId]);

  const toggleAlertExpand = (id) => {
    setExpandedAlertId((prev) => (prev === id ? null : id));
  };

  if (loading && !data) {
    return (
      <div className="pred-loading-state">
        <div className="pred-spinner" />
        <p>Synthesizing Predictive Disaster Forecasts (+5m, +15m, +30m, +60m)...</p>
      </div>
    );
  }

  if (error && !data) {
    return (
      <div className="pred-error-state">
        <div className="pred-error-icon">⚠️</div>
        <h3>Forecast Service Offline</h3>
        <p>{error}</p>
        <button onClick={() => fetchDashboard()} className="btn btn-primary">
          Retry Forecast Connection
        </button>
      </div>
    );
  }

  const casualties = data?.casualties;
  const hospitals = data?.hospitals || [];
  const resources = data?.resources || [];
  const disasterRisks = data?.disaster_risk || [];
  const fireSpreads = data?.fire_spread || [];
  const floodRisks = data?.flood_risk || [];
  const simCtx = data?.simulation_context || {};
  const meta = data?.model_metadata;

  const activeCasualtyPt =
    casualties?.forecast?.find((f) => f.horizon_minutes === selectedHorizon) ||
    casualties?.forecast?.[casualties.forecast.length - 1];
  const casGrowthPct = casualties?.current_casualties
    ? Math.round((((activeCasualtyPt?.expected_casualties || casualties.current_casualties) - casualties.current_casualties) / casualties.current_casualties) * 100)
    : 0;

  const overloadedHospitals = hospitals.filter((h) => {
    const pt = h.forecast?.find((f) => f.horizon_minutes === selectedHorizon);
    const st = pt?.status || h.status;
    return st === 'OVERLOAD' || st === 'CRITICAL' || pt?.is_overloaded;
  });
  const criticalShortages = resources.filter((r) => {
    const pt = r.forecast?.find((f) => f.horizon_minutes === selectedHorizon);
    if (pt) return (pt.projected_shortage || 0) > 0 || pt.urgency_level === 'CRITICAL' || pt.urgency_level === 'HIGH';
    return r.shortage_risk_level === 'CRITICAL' || r.shortage_risk_level === 'HIGH';
  });
  const avgRiskPct = disasterRisks.length
    ? Math.round((disasterRisks.reduce((acc, d) => acc + (d.risk_score || 0), 0) / disasterRisks.length) * 100)
    : 0;

  return (
    <div className="predictive-dashboard-wrapper">
      {/* Header & Control HUD */}
      <div className="pred-header">
        <div className="pred-header-left">
          <div className="pred-badge-live">
            <span className="live-pulse" /> PREDICTIVE INTELLIGENCE
          </div>
          <h2>Multi-Horizon Disaster Forecasting</h2>
          <div className="pred-meta-row">
            <span className="pred-meta-pill source">
              Source: {data?.prediction_source || 'SIMULATION + ML'}
            </span>
            <span className="pred-meta-pill model">
              Model: {meta?.model_name} (v{meta?.model_version})
            </span>
            {simCtx?.forecast_engine && (
              <span className="pred-meta-pill model">
                Engine: {simCtx.forecast_engine}
              </span>
            )}
            <span className={`pred-meta-pill stale ${secondsAgo > 30 ? 'warning' : ''}`}>
              Updated {secondsAgo}s ago
            </span>
          </div>
          {(simCtx.tick_count > 0 || simCtx.weather_condition) && (
            <div className="pred-meta-row" style={{ marginTop: '6px' }}>
              <span className="pred-meta-pill">Tick #{simCtx.tick_count ?? 0}</span>
              <span className="pred-meta-pill">
                Weather: {simCtx.weather_condition || 'CLEAR'} ({simCtx.wind_speed_kmh ?? 15} km/h)
              </span>
              <span className="pred-meta-pill">
                Traffic: {simCtx.traffic_congestion_factor ?? 1.0}x
              </span>
              <span className="pred-meta-pill">
                Deployed Units: {simCtx.deployed_teams_count ?? 0}
              </span>
            </div>
          )}
        </div>

        <div className="pred-header-controls">
          <div className="pred-horizon-selector">
            <span className="pred-horizon-label">Forecast Focus:</span>
            {[5, 15, 30, 60].map((h) => (
              <button
                key={h}
                className={`horizon-btn ${selectedHorizon === h ? 'active' : ''}`}
                onClick={() => setSelectedHorizon(h)}
              >
                +{h}m
              </button>
            ))}
          </div>
          <button
            className="pred-refresh-btn"
            onClick={() => fetchDashboard(false, true)}
            title="Refresh live telemetry"
          >
            ↻
          </button>
        </div>
      </div>

      {/* KPI Headline Cards */}
      <div className="pred-kpi-grid">
        <div className="pred-kpi-card danger">
          <div className="kpi-top">
            <span className="kpi-label">Projected Casualties (+{selectedHorizon}m)</span>
            <span className="kpi-badge growth">+{casGrowthPct}%</span>
          </div>
          <div className="kpi-value-row">
            <span className="kpi-num">{activeCasualtyPt?.expected_casualties ?? casualties?.current_casualties ?? 0}</span>
            <span className="kpi-sub">
              Current: {casualties?.current_casualties ?? 0} • Critical: {activeCasualtyPt?.critical_patients ?? casualties?.current_critical ?? 0}
            </span>
          </div>
          <div className="kpi-bar-bg">
            <div className="kpi-bar-fill danger" style={{ width: `${Math.min(100, (activeCasualtyPt?.expected_casualties || 1) * 1.5)}%` }} />
          </div>
        </div>

        <div className="pred-kpi-card warning">
          <div className="kpi-top">
            <span className="kpi-label">Hospitals at Risk</span>
            <span className={`kpi-badge ${hospitals.length === 0 ? 'stable' : overloadedHospitals.length > 0 ? 'critical' : 'stable'}`}>
              {hospitals.length === 0 ? 'LOGIN REQUIRED' : overloadedHospitals.length > 0 ? 'SATURATION RISK' : 'CAPACITY OK'}
            </span>
          </div>
          <div className="kpi-value-row">
            <span className="kpi-num">{hospitals.length === 0 ? '🔒' : overloadedHospitals.length}</span>
            <span className="kpi-sub">
              {hospitals.length === 0 ? 'Login to view ICU capacity' : `of ${hospitals.length} active facilities (+${selectedHorizon}m)`}
            </span>
          </div>
          <div className="kpi-bar-bg">
            <div
              className="kpi-bar-fill warning"
              style={{ width: `${hospitals.length === 0 ? 0 : (overloadedHospitals.length / Math.max(1, hospitals.length)) * 100}%` }}
            />
          </div>
        </div>

        <div className="pred-kpi-card primary">
          <div className="kpi-top">
            <span className="kpi-label">Resource Shortages</span>
            <span className="kpi-badge deficit">
              {resources.length === 0 ? 'LOGIN REQUIRED' : criticalShortages.length > 0 ? `${criticalShortages.length} FLEETS SHORT` : 'BALANCED'}
            </span>
          </div>
          <div className="kpi-value-row">
            <span className="kpi-num">{resources.length === 0 ? '🔒' : criticalShortages.length}</span>
            <span className="kpi-sub">
              {resources.length === 0 ? 'Login to view fleet demand' : `vehicle categories (+${selectedHorizon}m)`}
            </span>
          </div>
          <div className="kpi-bar-bg">
            <div
              className="kpi-bar-fill primary"
              style={{ width: `${resources.length === 0 ? 0 : (criticalShortages.length / Math.max(1, resources.length)) * 100}%` }}
            />
          </div>
        </div>

        <div className="pred-kpi-card secondary">
          <div className="kpi-top">
            <span className="kpi-label">Active Hazards Tracked</span>
            <span className="kpi-badge stable">{avgRiskPct > 0 ? `${avgRiskPct}% AVG RISK` : 'MONITORED'}</span>
          </div>
          <div className="kpi-value-row">
            <span className="kpi-num">{disasterRisks.length}</span>
            <span className="kpi-sub">epicenters evaluated</span>
          </div>
          <div className="kpi-bar-bg">
            <div className="kpi-bar-fill secondary" style={{ width: `${avgRiskPct || (disasterRisks.length ? 40 : 0)}%` }} />
          </div>
        </div>
      </div>

      {/* Plain-English Commander Summary */}
      <div
        className="pred-panel"
        style={{
          marginBottom: '16px',
          background: 'linear-gradient(135deg, rgba(15, 23, 42, 0.9), rgba(30, 41, 59, 0.75))',
          border: '1px solid rgba(56, 189, 248, 0.3)',
          padding: '14px 16px',
        }}
      >
        <div style={{ fontSize: '12px', fontWeight: 700, color: '#38bdf8', marginBottom: '6px', letterSpacing: '0.03em' }}>
          📋 PLAIN-ENGLISH SITUATION BRIEF (+{selectedHorizon}m OUTLOOK)
        </div>
        <div style={{ fontSize: '13px', color: '#e2e8f0', lineHeight: 1.55 }}>
          <div>
            • <strong>People Impact:</strong> Currently <strong>{casualties?.current_casualties ?? 0}</strong> injured/casualties across <strong>{disasterRisks.length}</strong> active disasters — projected to reach <strong>{activeCasualtyPt?.expected_casualties ?? casualties?.current_casualties ?? 0}</strong> ({casGrowthPct >= 0 ? `+${casGrowthPct}%` : `${casGrowthPct}%`}) in <strong>+{selectedHorizon} minutes</strong> if left uncontained.
          </div>
          {hospitals.length > 0 && (
            <div>
              • <strong>Hospitals:</strong>{' '}
              {overloadedHospitals.length > 0
                ? `${overloadedHospitals.length} hospital(s) (${overloadedHospitals.slice(0, 3).map((h) => h.name).join(', ')}) are at critical load by +${selectedHorizon}m — redirect ambulances to open facilities.`
                : (() => {
                    const watchList = hospitals.filter((h) => h.expected_overload_minutes);
                    return watchList.length > 0
                      ? `Manageable at +${selectedHorizon}m, but watch ${watchList.slice(0, 3).map((h) => h.name).join(', ')} (nearing ICU saturation in ~${Math.round(watchList[0].expected_overload_minutes)}m).`
                      : `All ${hospitals.length} hospitals have safe bed capacity at +${selectedHorizon}m.`;
                  })()}
            </div>
          )}
          {resources.length > 0 && (
            <div>
              • <strong>Backup Needed:</strong>{' '}
              {criticalShortages.length > 0
                ? `${criticalShortages.map((r) => {
                    const pt = r.forecast?.find((f) => f.horizon_minutes === selectedHorizon);
                    const sh = pt?.projected_shortage ?? 0;
                    return sh > 0 ? `${r.resource_type.replace('_', ' ')} (-${sh})` : r.resource_type.replace('_', ' ');
                  }).join(', ')} short of ideal demand — call mutual-aid backup early.`
                : `Current fleet meets projected +${selectedHorizon}m demand.`}
            </div>
          )}
        </div>
      </div>

      {/* Main Analysis Grid */}
      <div className="pred-main-grid">
        {/* Left Column: Casualty Chart & Hospital Forecasts */}
        <div className="pred-col-left">
          {/* Casualty Projection Chart */}
          <div className="pred-panel">
            <CasualtyHorizonChart casualties={casualties} selectedHorizon={selectedHorizon} />
          </div>

          {/* Hospital Saturation Forecast */}
          <div className="pred-panel">
            <div className="pred-panel-header">
              <div className="panel-title">
                <span>🏥 Hospital ER & ICU Saturation Forecast</span>
              </div>
              <span className="panel-sub">Focus Horizon: +{selectedHorizon}m</span>
            </div>

            <div className="pred-hospital-list">
              {hospitals.length === 0 ? (
                <div className="pred-login-required" data-testid="hospitals-login-required" style={{ padding: "28px 16px", textAlign: "center", color: "var(--text-muted, #94a3b8)" }}>
                  <div style={{ fontSize: "2rem", marginBottom: "8px" }}>🔒</div>
                  <div style={{ fontWeight: 600, color: "var(--text-primary, #f8fafc)", marginBottom: "4px" }}>Authentication Required</div>
                  <div style={{ fontSize: "0.85rem", maxWidth: "360px", margin: "0 auto" }}>
                    Hospital ER & ICU bed telemetry is restricted to authenticated emergency personnel. Please sign in to view facility saturation forecasts.
                  </div>
                </div>
              ) : (
                hospitals.map((h) => {
                  const targetForecast =
                    h.forecast.find((f) => f.horizon_minutes === selectedHorizon) || h.forecast[0];
                  const icuPct = targetForecast?.projected_icu_occupancy_percent ?? h.current_icu_occupancy_percent;
                  const bedPct = targetForecast?.projected_bed_occupancy_percent ?? h.current_bed_occupancy_percent;
                  const isOver = targetForecast?.is_overloaded || icuPct >= 100.0;

                  return (
                    <div key={h.hospital_id} className={`pred-hosp-row ${isOver ? 'overload' : ''}`}>
                      <div className="hosp-info">
                        <div className="hosp-name-row">
                          <span className="hosp-name">{h.name}</span>
                          <span className={`hosp-status-tag ${targetForecast?.status?.toLowerCase() || 'normal'}`}>
                            {targetForecast?.status || 'NORMAL'}
                          </span>
                        </div>
                        {h.expected_overload_minutes && (
                          <span className="hosp-overload-alert">
                            ⚠️ Projected ICU saturation in ~{Math.round(h.expected_overload_minutes)} min
                          </span>
                        )}
                      </div>

                      <div className="hosp-gauges">
                        <div className="gauge-item">
                          <div className="gauge-label">
                            <span>ICU Load</span>
                            <span className={icuPct >= 90 ? 'text-danger font-bold' : ''}>{icuPct}%</span>
                          </div>
                          <div className="gauge-track">
                            <div
                              className={`gauge-fill ${icuPct >= 100 ? 'overload' : icuPct >= 90 ? 'critical' : icuPct >= 75 ? 'warning' : 'normal'}`}
                              style={{ width: `${Math.min(100, icuPct)}%` }}
                            />
                          </div>
                        </div>

                        <div className="gauge-item">
                          <div className="gauge-label">
                            <span>General Beds</span>
                            <span>{bedPct}%</span>
                          </div>
                          <div className="gauge-track">
                            <div
                              className={`gauge-fill ${bedPct >= 90 ? 'critical' : 'normal'}`}
                              style={{ width: `${Math.min(100, bedPct)}%` }}
                            />
                          </div>
                        </div>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        </div>

        {/* Right Column: Fleet Demand & Predictive Alerts */}
        <div className="pred-col-right">
          {/* Resource Demand Horizon */}
          <div className="pred-panel">
            <div className="pred-panel-header">
              <div className="panel-title">
                <span>🚒 Fleet Demand & Shortage Analysis</span>
              </div>
              <span className="panel-sub">+{selectedHorizon}m Horizon</span>
            </div>

            <div className="pred-resource-grid">
              {resources.length === 0 ? (
                <div className="pred-login-required" data-testid="resources-login-required" style={{ padding: "28px 16px", textAlign: "center", color: "var(--text-muted, #94a3b8)", gridColumn: "1 / -1" }}>
                  <div style={{ fontSize: "2rem", marginBottom: "8px" }}>🔒</div>
                  <div style={{ fontWeight: 600, color: "var(--text-primary, #f8fafc)", marginBottom: "4px" }}>Authentication Required</div>
                  <div style={{ fontSize: "0.85rem", maxWidth: "360px", margin: "0 auto" }}>
                    Fleet demand and critical resource shortfall analysis requires an authenticated commander or dispatcher session. Please sign in to view resource forecasts.
                  </div>
                </div>
              ) : (
                resources.map((r) => {
                  const targetDemand =
                    r.forecast.find((f) => f.horizon_minutes === selectedHorizon) || r.forecast[0];
                  const shortage = targetDemand?.projected_shortage || 0;
                  const req = targetDemand?.required_count || 0;

                  return (
                    <div key={r.resource_type} className={`pred-res-card ${shortage > 0 ? 'shortage' : ''}`}>
                      <div className="res-header">
                        <span className="res-name">{r.resource_type.replace('_', ' ')}</span>
                        {shortage > 0 ? (
                          <span className="res-shortage-badge">-{shortage} SHORT</span>
                        ) : (
                          <span className="res-ok-badge">ADEQUATE</span>
                        )}
                      </div>
                      <div className="res-metrics">
                        <div className="res-metric-item">
                          <span className="m-label">Available:</span>
                          <span className="m-val">{r.current_available}</span>
                        </div>
                        <div className="res-metric-item">
                          <span className="m-label">Required:</span>
                          <span className="m-val highlight">{req}</span>
                        </div>
                      </div>
                      <div className="res-bar-bg">
                        <div
                          className={`res-bar-fill ${shortage > 0 ? 'danger' : 'normal'}`}
                          style={{ width: `${Math.min(100, (r.current_available / Math.max(1, req)) * 100)}%` }}
                        />
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>

          {/* Predictive Alerts HUD */}
          <div className="pred-panel alerts-panel">
            <div className="pred-panel-header">
              <div className="panel-title">
                <span>🚨 Predictive Operational Alerts</span>
                <span className="alert-count-pill">{filteredAlerts.length}</span>
              </div>
              <div className="pred-alert-filters">
                {['ALL', 'CRITICAL', 'HIGH', 'WARNING'].map((f) => (
                  <button
                    key={f}
                    className={`alert-filter-btn ${alertFilter === f ? 'active' : ''}`}
                    onClick={() => setAlertFilter(f)}
                  >
                    {f}
                  </button>
                ))}
              </div>
            </div>

            <div className="pred-alerts-list">
              {filteredAlerts.length === 0 ? (
                <div className="pred-no-alerts">
                  <span>✅</span> No predictive alerts triggered. All horizons within operational bounds.
                </div>
              ) : (
                filteredAlerts.map((alt) => {
                  const isExpanded = expandedAlertId === alt.id;
                  return (
                    <div
                      key={alt.id}
                      className={`pred-alert-card ${alt.severity.toLowerCase()}`}
                      onClick={() => toggleAlertExpand(alt.id)}
                    >
                      <div className="alert-card-top">
                        <span className={`alert-sev-badge ${alt.severity.toLowerCase()}`}>
                          {alt.severity}
                        </span>
                        <span className="alert-title">{alt.title}</span>
                      </div>
                      <p className="alert-msg">{alt.message}</p>

                      {isExpanded && (
                        <div className="alert-expanded-drawer">
                          <div className="drawer-item">
                            <span className="drawer-label">Factual XAI Explanation:</span>
                            <p className="drawer-text">{alt.explanation}</p>
                          </div>
                          <div className="drawer-item action">
                            <span className="drawer-label">Recommended Tactical Action:</span>
                            <p className="drawer-text action-highlight">{alt.recommended_action}</p>
                          </div>
                        </div>
                      )}
                    </div>
                  );
                })
              )}
            </div>
          </div>

          {/* TreeSHAP Feature Attributions Card (XGBoost Severity Model) */}
          <div className="pred-panel treeshap-panel" style={{ marginTop: '16px' }}>
            <div className="treeshap-control-bar" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '12px', flexWrap: 'wrap', gap: '8px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <span style={{ fontSize: '12px', color: '#94a3b8', fontWeight: 600 }}>Active Target:</span>
                <select
                  className="sd-select"
                  style={{ padding: '5px 10px', fontSize: '12px', background: '#1e293b', color: '#f8fafc', border: '1px solid #334155', borderRadius: '6px', cursor: 'pointer' }}
                  value={selectedShapIncidentId}
                  onChange={(e) => setSelectedShapIncidentId(e.target.value)}
                >
                  <option value="HORIZON">⏱️ Multi-Horizon Focus (+{selectedHorizon}m Forecast)</option>
                  <option value="NOW">🔴 Current Incident State (Ground Truth)</option>
                  {disasterRisks.map((dr) => (
                    <option key={dr.incident_id} value={dr.incident_id}>
                      🚨 Incident #{dr.incident_id} — {dr.disaster_type} ({dr.severity || dr.risk_level})
                    </option>
                  ))}
                </select>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                {[5, 15, 30, 60].map((h) => (
                  <button
                    key={h}
                    type="button"
                    aria-label={`SHAP +${h}m`}
                    title={`Switch TreeSHAP view to +${h}m horizon`}
                    onClick={() => {
                      setSelectedHorizon(h);
                      setSelectedShapIncidentId('HORIZON');
                    }}
                    style={{
                      padding: '3px 8px',
                      fontSize: '11px',
                      fontWeight: 600,
                      borderRadius: '4px',
                      border: selectedHorizon === h && selectedShapIncidentId === 'HORIZON' ? '1px solid #38bdf8' : '1px solid #334155',
                      background: selectedHorizon === h && selectedShapIncidentId === 'HORIZON' ? 'rgba(56, 189, 248, 0.15)' : '#0f172a',
                      color: selectedHorizon === h && selectedShapIncidentId === 'HORIZON' ? '#38bdf8' : '#94a3b8',
                      cursor: 'pointer',
                    }}
                  >
                    +{h}m
                  </button>
                ))}
              </div>
            </div>

            <TreeSHAPBarChart
              explanation={currentExplanation}
              title={`TreeSHAP feature contributions (${
                selectedShapIncidentId === 'HORIZON'
                  ? `+${selectedHorizon}m Horizon Forecast`
                  : selectedShapIncidentId === 'NOW'
                  ? 'Current Disaster State'
                  : `Incident #${selectedShapIncidentId}`
              })`}
            />
          </div>

          {/* Spatial Hazard & Propagation Forecast (+5m/+15m/+30m/+60m) */}
          {disasterRisks.length > 0 && (
            <div className="pred-panel" style={{ marginTop: '16px' }}>
              <div className="pred-panel-header">
                <div className="panel-title">
                  <span>🌪️ Active Hazard Propagation (+{selectedHorizon}m)</span>
                </div>
                <span className="panel-sub">Click to inspect TreeSHAP or map</span>
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                {disasterRisks.map((dr) => {
                  const spreadM = dr.spread_radius_forecast?.[`${selectedHorizon}m`];
                  const fireMatch = fireSpreads.find((fs) => fs.incident_id === dr.incident_id);
                  const fireZone = fireMatch?.zones?.find((z) => z.horizon_minutes === selectedHorizon);
                  const floodMatch = floodRisks.find((fl) => fl.incident_id === dr.incident_id);
                  const riskPct = Math.round((dr.risk_score || 0) * 100);
                  const isSelectedTarget = String(selectedShapIncidentId) === String(dr.incident_id);

                  return (
                    <div
                      key={dr.incident_id}
                      onClick={() => setSelectedShapIncidentId(String(dr.incident_id))}
                      style={{
                        padding: '10px 12px',
                        borderRadius: '8px',
                        background: isSelectedTarget ? 'rgba(56, 189, 248, 0.12)' : 'rgba(15, 23, 42, 0.65)',
                        border: isSelectedTarget ? '1px solid #38bdf8' : '1px solid #1e293b',
                        cursor: 'pointer',
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        gap: '10px',
                      }}
                    >
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '3px' }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '12px', fontWeight: 600 }}>
                          <span>#{dr.incident_id} {dr.disaster_type}</span>
                          <span className={`alert-sev-badge ${(dr.risk_level || 'moderate').toLowerCase()}`}>
                            {dr.risk_level || dr.severity} ({riskPct}%)
                          </span>
                        </div>
                        <div style={{ fontSize: '11px', color: '#94a3b8' }}>
                          {spreadM ? `Projected radius (+${selectedHorizon}m): ${Math.round(spreadM)}m` : `Severity: ${dr.severity}`}
                          {fireMatch && fireZone ? ` • Fire downwind ${fireMatch.spread_direction_degrees}° (${fireMatch.spread_velocity_kmh} km/h)` : ''}
                          {floodMatch ? ` • Water: ${floodMatch.water_level_meters}m (${floodMatch.evacuation_urgency})` : ''}
                        </div>
                      </div>
                      {typeof onSelectIncident === 'function' && (
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            onSelectIncident({
                              id: dr.incident_id,
                              disaster_type: dr.disaster_type,
                              severity: dr.severity,
                              latitude: dr.latitude,
                              longitude: dr.longitude,
                            });
                          }}
                          style={{
                            padding: '4px 8px',
                            fontSize: '11px',
                            borderRadius: '5px',
                            border: '1px solid #334155',
                            background: '#1e293b',
                            color: '#e2e8f0',
                            cursor: 'pointer',
                            flexShrink: 0,
                          }}
                        >
                          📍 Map
                        </button>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
