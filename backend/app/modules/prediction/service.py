"""
AegisAI Prediction Module — Domain Service.

Provides complete AI/ML forecasting, risk assessment, and predictive intelligence:
1. `get_predictive_dashboard` — Consolidated command-center predictive dashboard payload.
2. `get_casualty_forecast`     — Multi-horizon casualty growth forecasting (+5m, +15m, +30m, +60m).
3. `get_hospital_forecast`     — Hospital ER & ICU saturation projection.
4. `get_resource_forecast`     — Fleet requirement & shortage analysis.
5. `get_risk_forecast`         — Multi-hazard spatial risk scoring.
6. `get_fire_spread_forecast`  — Spatial fire propagation envelopes.
7. `get_flood_risk_forecast`   — Flood inundation and evacuation urgency.
8. `predict_spread`            — Physics-based disaster radius growth + Ollama XAI narrative.
9. `optimize_allocation`       — Greedy priority-weighted resource allocation optimizer.
10. `get_rl_recommendation`    — Heuristic Reinforcement Learning policy.
11. `explain_decision`         — Standalone XAI endpoint calling Ollama.
12. `record_prediction_outcome`— Prediction telemetry error tracking.

Compatible with Python 3.10.
"""

import math
import time
from datetime import datetime, timezone
from typing import Any

import structlog
from sqlalchemy.orm import Session

from app.core.cache.redis_client import get_redis
from app.core.common.exceptions import EntityNotFoundException
from app.modules.hospital.models import Hospital
from app.modules.incident.models import Incident
from app.modules.incident.repository import IncidentRepository
from app.modules.prediction.ai_client import OllamaClient
from app.modules.prediction.alerts import PredictiveAlertEngine
from app.modules.prediction.forecaster import TimeHorizonForecaster
from app.modules.prediction.models import PredictionRecord
from app.modules.prediction.schemas import (
    AffectedZone,
    CasualtyForecastDTO,
    DisasterPredictionRequest,
    DisasterRiskForecastDTO,
    DisasterSpreadPredictionRequest,
    DisasterSpreadPredictionResponse,
    ExplainabilityRequest,
    ExplainabilityResponse,
    FireSpreadForecastDTO,
    FloodRiskForecastDTO,
    HospitalLoadForecastDTO,
    ModelMetadataDTO,
    OptimizedAssignment,
    PredictionOutcomeRecordRequest,
    PredictionRecordResponse,
    PredictionResponse,
    PredictiveDashboardResponse,
    ResourceDemandForecastDTO,
    ResourceOptimizationRequest,
    ResourceOptimizationResponse,
    RLAction,
    RLRecommendationRequest,
    RLRecommendationResponse,
)
from app.modules.resource.models import RescueTeam
from app.modules.simulation.engine import DigitalTwinEngine

_log = structlog.get_logger("aegis_ai.prediction")


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in km between two WGS84 points."""
    r = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    )
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


class PredictionService:
    """
    AI & Prediction Domain Service.

    Orchestrates time-horizon forecasting models, predictive alerts,
    caching, telemetry, and legacy ML algorithms.
    """

    # In-memory cache buffer (5s TTL) + scoped per-incident cache
    _cached_dashboard: dict[str, Any] = {}
    _cache_timestamp: float = 0.0
    _scoped_dashboard_cache: dict[str, tuple[float, dict[str, Any]]] = {}

    @classmethod
    def invalidate_cache(cls, incident_id: int | None = None) -> None:
        """
        Invalidate predictive dashboard cache.
        When `incident_id` is provided, invalidates keys scoped to that incident
        while preserving unrelated per-incident/simulation cache entries.
        """
        if incident_id is None:
            cls._cached_dashboard = {}
            cls._cache_timestamp = 0.0
            cls._scoped_dashboard_cache.clear()
        else:
            inc_token = f":inc:{incident_id}"
            for key in list(cls._scoped_dashboard_cache.keys()):
                if inc_token in key or key.endswith(":all"):
                    cls._scoped_dashboard_cache.pop(key, None)
            cls._cached_dashboard = {}
            cls._cache_timestamp = 0.0

        try:
            r = get_redis()
            if r:
                if incident_id is None:
                    r.delete("aegis:cache:predictive_dashboard")
                else:
                    r.delete(f"aegis:cache:predictive_dashboard:inc:{incident_id}")
                    r.delete("aegis:cache:predictive_dashboard")
        except Exception:
            pass

    @classmethod
    def get_scoped_dashboard(
        cls,
        db: Session,
        incident_id: int,
        simulation_id: str | None = None,
        use_cache: bool = True,
    ) -> PredictiveDashboardResponse:
        """Return predictive dashboard cached under a per-incident scoped key."""
        cache_key = f"{simulation_id or 'live'}:inc:{incident_id}"
        now_t = time.time()
        if use_cache and cache_key in cls._scoped_dashboard_cache:
            ts, payload = cls._scoped_dashboard_cache[cache_key]
            if (now_t - ts) < 5.0:
                return PredictiveDashboardResponse(**payload)

        resp = cls.get_predictive_dashboard(
            db=db,
            simulation_id=simulation_id,
            use_cache=False,
        )
        cls._scoped_dashboard_cache[cache_key] = (now_t, resp.model_dump(mode="json"))
        return resp

    # --- Predictive Intelligence Dashboard ----------------------------------

    @classmethod
    def get_predictive_dashboard(
        cls,
        db: Session,
        simulation_id: str | None = None,
        use_cache: bool = True,
    ) -> PredictiveDashboardResponse:
        """
        Consolidates all predictive intelligence into a single command-center payload.
        """
        now_t = time.time()
        if use_cache:
            r = get_redis()
            if r:
                try:
                    import json
                    cached_val = r.get("aegis:cache:predictive_dashboard")
                    if cached_val:
                        return PredictiveDashboardResponse(**json.loads(cached_val))
                except Exception as exc:
                    _log.debug("redis_cache_read_error", error=str(exc))
            if cls._cached_dashboard and (now_t - cls._cache_timestamp) < 5.0:
                return PredictiveDashboardResponse(**cls._cached_dashboard)

        now_dt = datetime.now(timezone.utc)

        # 1. Gather live state from DB and Digital Twin
        raw_incidents = (
            db.query(Incident)
            .filter(Incident.status.in_(["ACTIVE", "REPORTED", "INVESTIGATING", "RESPONDING"]))
            .all()
        )
        from app.modules.incident.field_intelligence import (
            SEVERITY_RANK,
            FieldIntelligenceService,
        )

        snapshots_by_inc = FieldIntelligenceService.get_snapshots_map(
            db, [i.id for i in raw_incidents if getattr(i, "id", None) is not None]
        )

        class _AdvisoryIncidentProxy:
            """Non-persisted advisory view blending FieldIntelligence without mutating DB Incident."""

            def __init__(self, base: Any, snap: Any | None) -> None:
                self._base = base
                self.id = base.id
                self.title = getattr(base, "title", "")
                self.disaster_type = getattr(base, "disaster_type", "OTHER")
                self.status = getattr(base, "status", "ACTIVE")
                self.latitude = getattr(base, "latitude", 0.0)
                self.longitude = getattr(base, "longitude", 0.0)
                self.priority = getattr(base, "priority", "MEDIUM")

                base_sev = str(getattr(base, "severity", "MEDIUM") or "MEDIUM").upper()
                base_cas = int(getattr(base, "estimated_casualties", 0) or 0)
                base_crit = int(getattr(base, "critical_patients", 0) or 0)
                base_ppl = int(getattr(base, "estimated_affected_people", 0) or 0)
                base_rad = float(getattr(base, "affected_radius_meters", 500.0) or 500.0)

                self.severity = base_sev
                self.estimated_casualties = base_cas
                self.critical_patients = base_crit
                self.estimated_affected_people = base_ppl
                self.affected_radius_meters = base_rad
                self.field_snapshot = snap
                self.field_delta_casualties = 0

                if snap and (snap.confidence or 0.0) > 0:
                    conf = float(snap.confidence)
                    adv_cas = max(int(snap.advisory_casualties or 0), int(snap.advisory_trapped_count or 0))
                    if adv_cas > base_cas:
                        delta = int(math.ceil((adv_cas - base_cas) * conf))
                        self.estimated_casualties = base_cas + delta
                        self.field_delta_casualties = delta
                        if snap.advisory_trapped_count:
                            self.critical_patients = base_crit + max(1, int(round(delta * 0.4)))
                    adv_ppl = int(snap.advisory_people_affected or 0)
                    if adv_ppl > base_ppl:
                        self.estimated_affected_people = base_ppl + int(math.ceil((adv_ppl - base_ppl) * conf))
                    if snap.advisory_severity and conf >= 0.35:
                        adv_rank = SEVERITY_RANK.get(snap.advisory_severity.upper(), 0)
                        if adv_rank > SEVERITY_RANK.get(base_sev, 1):
                            self.severity = snap.advisory_severity.upper()
                    if snap.hazards:
                        self.affected_radius_meters = round(base_rad * (1.0 + 0.15 * conf), 1)

        incidents = [
            _AdvisoryIncidentProxy(inc, snapshots_by_inc.get(getattr(inc, "id", None)))
            for inc in raw_incidents
        ]
        hospitals = db.query(Hospital).filter(Hospital.is_operational.is_(True)).all()
        resources = db.query(RescueTeam).all()

        # Digital twin environmental & citizen context
        twin = DigitalTwinEngine()
        weather_sev = 1.0
        weather_cond = "CLEAR"
        wind_spd = 15.0
        wind_dir = 45.0
        rain_mm = 0.0
        traffic_congestion = 1.0
        blocked_roads_count = 0
        sim_tick = 0
        live_injured = 0
        live_endangered = 0
        live_rescued = 0

        if twin:
            sim_tick = getattr(twin, "tick_count", 0) or 0
            if getattr(twin, "weather", None):
                w = twin.weather
                weather_cond = str(getattr(w, "condition", "CLEAR") or "CLEAR").upper()
                wind_spd = getattr(w, "wind_speed_kmh", 15.0) or 15.0
                wind_dir = getattr(w, "wind_direction_degrees", 45.0) or 45.0
                rain_mm = getattr(w, "rainfall_mm", 0.0) or 0.0
                if rain_mm == 0.0:
                    if weather_cond in ("STORM", "THUNDERSTORM"):
                        rain_mm = 45.0
                    elif weather_cond in ("RAIN", "HEAVY_RAIN"):
                        rain_mm = 18.0
                if weather_cond in ("THUNDERSTORM", "HEAVY_RAIN", "STORM") or wind_spd >= 45.0:
                    weather_sev = 1.5
                elif weather_cond == "RAIN" or wind_spd >= 28.0:
                    weather_sev = 1.2

            if getattr(twin, "traffic", None):
                traffic_congestion = float(getattr(twin.traffic, "road_congestion_factor", 1.0) or 1.0)
                blocked_roads_count = int(getattr(twin.traffic, "blocked_roads_count", 0) or 0)

        field_blocked_roads_count = sum(
            len(getattr(s, "blocked_roads", None) or [])
            for s in snapshots_by_inc.values()
        )
        if field_blocked_roads_count > 0:
            blocked_roads_count += field_blocked_roads_count
            traffic_congestion = min(2.5, traffic_congestion + 0.08 * field_blocked_roads_count)

            citizens = getattr(twin, "citizens", None) or []
            if citizens and sim_tick > 0:
                for c in citizens:
                    st = str(getattr(getattr(c, "status", ""), "value", getattr(c, "status", ""))).upper()
                    if st == "INJURED":
                        live_injured += 1
                    elif st == "ENDANGERED":
                        live_endangered += 1
                    elif st == "RESCUED":
                        live_rescued += 1

        # 2. Run Forecasting Engines (incorporating deployed units & PyTorch LSTM trajectory)
        active_teams_cnt = len([
            r for r in resources
            if str(getattr(r, "status", "")).upper() in ("DISPATCHED", "ON_SCENE", "DEPLOYED", "EN_ROUTE", "OPERATIONAL")
        ])

        lstm_forecast = None
        forecast_method = "analytic"
        try:
            from app.modules.ml_intelligence.lstm_forecaster import LSTMDisasterForecaster
            from app.modules.simulation.replay import replay_manager

            history_snaps = replay_manager.get_history(limit=6)
            base_rad = max([float(getattr(i, "affected_radius_meters", 500.0) or 500.0) for i in incidents], default=500.0)
            db_cas_total = sum(getattr(i, "estimated_casualties", 0) or 0 for i in incidents)
            db_crit_total = sum(getattr(i, "critical_patients", 0) or 0 for i in incidents)

            lstm_history = []
            for snap in history_snaps:
                inj_c = getattr(snap, "injured_citizens", 0) or 0
                end_c = getattr(snap, "endangered_citizens", 0) or 0
                lstm_history.append({
                    "casualties": db_cas_total + inj_c + round(end_c * 0.25),
                    "critical": db_crit_total + round(inj_c * 0.35),
                    "radius_meters": base_rad,
                    "active_teams": active_teams_cnt,
                })
            if len(lstm_history) >= 2:
                lstm_forecast = LSTMDisasterForecaster.get_instance().forecast_trajectory(
                    history=lstm_history,
                    baseline_casualties=float(db_cas_total + live_injured),
                    baseline_radius=base_rad,
                )
                forecast_method = lstm_forecast.get("method", "analytic")
        except Exception as lstm_err:
            _log.debug("lstm_dashboard_integration_skipped", error=str(lstm_err))

        casualties = TimeHorizonForecaster.forecast_casualties(
            incidents=incidents,
            weather_severity=weather_sev,
            active_teams_count=active_teams_cnt,
            live_injured=live_injured,
            live_endangered=live_endangered,
            live_rescued=live_rescued,
            traffic_congestion=traffic_congestion,
            lstm_forecast=lstm_forecast,
        )
        hosp_forecasts = TimeHorizonForecaster.forecast_hospitals(
            hospitals=hospitals,
            casualty_forecast=casualties,
        )
        res_forecasts = TimeHorizonForecaster.forecast_resources(
            resources=resources,
            incidents=incidents,
            traffic_congestion=traffic_congestion,
        )
        risk_forecasts = TimeHorizonForecaster.forecast_disaster_risk(
            incidents=incidents,
            weather_severity=weather_sev,
            traffic_congestion=traffic_congestion,
            deployed_teams_count=active_teams_cnt,
        )
        fire_forecasts = TimeHorizonForecaster.forecast_fire_spread(
            incidents=incidents,
            wind_speed_kmh=wind_spd,
            wind_direction_degrees=wind_dir,
        )
        flood_forecasts = TimeHorizonForecaster.forecast_flood_risk(
            incidents=incidents,
            rainfall_mm=rain_mm,
        )

        # 3. Generate Predictive Alerts
        alerts = PredictiveAlertEngine.generate_alerts(
            casualties=casualties,
            hospitals=hosp_forecasts,
            resources=res_forecasts,
            disaster_risks=risk_forecasts,
        )

        # 4. Generate Explainable AI (TreeSHAP) Severity Attributions dynamically
        severity_explanation = None
        horizon_explanations: dict[str, Any] = {}
        try:
            from app.modules.ml_intelligence.xai import DisasterXAIExplainer
            xai = DisasterXAIExplainer.get_instance()

            dominant_dtype = "FIRE"
            base_radius = 500.0
            if incidents:
                primary_inc = max(
                    incidents,
                    key=lambda x: ((x.critical_patients or 0) * 3 + (x.estimated_casualties or 0) + (x.affected_radius_meters or 0) * 0.01),
                )
                dominant_dtype = getattr(primary_inc, "disaster_type", "FIRE") or "FIRE"
                base_radius = float(primary_inc.affected_radius_meters or 500.0)

            # A. Dynamic Multi-Horizon Explanations (Now, +5m, +15m, +30m, +60m)
            curr_c = casualties.current_casualties if casualties.current_casualties > 0 else (
                sum(getattr(i, "estimated_casualties", 0) or 0 for i in incidents) or 10
            )
            curr_crit = casualties.current_critical if casualties.current_critical > 0 else (
                sum(getattr(i, "critical_patients", 0) or 0 for i in incidents) or 2
            )
            now_feat = {
                "estimated_casualties": curr_c,
                "critical_patients": curr_crit,
                "affected_radius_meters": base_radius,
                "wind_speed_kmh": wind_spd,
                "rainfall_mm": rain_mm,
                "disaster_type": dominant_dtype,
                "priority": 4.0 if curr_crit > 5 else 3.0,
            }
            horizon_explanations["0"] = xai.explain_prediction(now_feat)

            # Forecast Horizons (+5m, +15m, +30m, +60m)
            for pt in casualties.forecast:
                h_min = str(pt.horizon_minutes)
                expanded_rad = base_radius * (1.0 + (pt.horizon_minutes / 60.0) * 0.5)
                h_feat = {
                    "estimated_casualties": pt.expected_casualties,
                    "critical_patients": pt.critical_patients,
                    "affected_radius_meters": round(expanded_rad, 1),
                    "wind_speed_kmh": wind_spd,
                    "rainfall_mm": rain_mm,
                    "disaster_type": dominant_dtype,
                    "priority": 4.0 if pt.critical_patients > 10 else 3.0,
                }
                horizon_explanations[h_min] = xai.explain_prediction(h_feat)

            # Default active explanation is +30m or Now
            severity_explanation = horizon_explanations.get("30", horizon_explanations.get("0"))
            total_field_delta_cas = sum(getattr(i, "field_delta_casualties", 0) for i in incidents)
            active_snaps = [s for s in snapshots_by_inc.values() if (s.confidence or 0.0) > 0]
            if severity_explanation and active_snaps:
                avg_conf = round(sum(s.confidence for s in active_snaps) / len(active_snaps), 3)
                field_attr = {
                    "snapshots_used": len(active_snaps),
                    "verified_updates": sum(s.verified_updates_count or 0 for s in active_snaps),
                    "unverified_updates": sum(s.unverified_updates_count or 0 for s in active_snaps),
                    "mean_confidence": avg_conf,
                    "advisory_casualty_delta": total_field_delta_cas,
                    "blocked_roads_reported": field_blocked_roads_count,
                }
                severity_explanation["field_report_contributions"] = field_attr
                if severity_explanation.get("narrative_summary"):
                    severity_explanation["narrative_summary"] += (
                        f" Field reports ({field_attr['verified_updates']} verified, "
                        f"{field_attr['unverified_updates']} advisory) adjusted inputs "
                        f"with confidence {avg_conf}."
                    )

            # B. Dynamic Per-Incident Explanations for all tracked epicenters
            inc_map = {getattr(i, "id", None): i for i in incidents if getattr(i, "id", None) is not None}
            for dr in risk_forecasts:
                inc_obj = inc_map.get(dr.incident_id)
                inc_cas = getattr(inc_obj, "estimated_casualties", 0) or 0
                inc_crit = getattr(inc_obj, "critical_patients", 0) or 0
                if inc_cas == 0 and casualties.current_casualties > 0:
                    inc_cas = max(1, int(math.ceil(casualties.current_casualties / max(1, len(risk_forecasts)))))
                    inc_crit = max(0, int(math.ceil(casualties.current_critical / max(1, len(risk_forecasts)))))

                rad_30m = dr.spread_radius_forecast.get("30m", getattr(inc_obj, "affected_radius_meters", 500.0) or 500.0)
                inc_feat = {
                    "estimated_casualties": inc_cas,
                    "critical_patients": inc_crit,
                    "affected_radius_meters": float(rad_30m),
                    "wind_speed_kmh": wind_spd,
                    "rainfall_mm": rain_mm if str(dr.disaster_type).upper() in ["FLOOD", "STORM"] else 0.0,
                    "disaster_type": dr.disaster_type,
                    "priority": 4.0 if dr.severity in ["CRITICAL", "SEVERE"] else 3.0,
                }
                inc_exp = xai.explain_prediction(inc_feat)
                field_snap = snapshots_by_inc.get(dr.incident_id)
                if inc_exp and field_snap and (field_snap.confidence or 0.0) > 0:
                    inc_exp["field_report_contributions"] = {
                        "confidence": field_snap.confidence,
                        "verified_updates": field_snap.verified_updates_count,
                        "unverified_updates": field_snap.unverified_updates_count,
                        "advisory_casualty_delta": getattr(inc_obj, "field_delta_casualties", 0),
                        "hazards": field_snap.hazards or [],
                        "blocked_roads": field_snap.blocked_roads or [],
                    }
                    if inc_exp.get("narrative_summary"):
                        inc_exp["narrative_summary"] += (
                            f" Advisory field intelligence (conf={field_snap.confidence}) contributed to input features."
                        )
                dr.severity_explanation = inc_exp

        except Exception as xai_err:
            _log.warning("shap_dashboard_explanation_failed", error=str(xai_err))
            severity_explanation = None

        # 5. Model Metadata
        meta = ModelMetadataDTO(
            model_name="AegisAI-PredictiveEngine-v1",
            model_version="1.2.0",
            prediction_timestamp=now_dt,
            data_timestamp=now_dt,
            prediction_source="SIMULATION+ML",
            confidence_calibrated=True,
        )

        response = PredictiveDashboardResponse(
            generated_at=now_dt,
            simulation_id=simulation_id,
            prediction_source="SIMULATION+ML",
            casualties=casualties,
            hospitals=hosp_forecasts,
            resources=res_forecasts,
            disaster_risk=risk_forecasts,
            fire_spread=fire_forecasts,
            flood_risk=flood_forecasts,
            alerts=alerts,
            model_metadata=meta,
            severity_explanation=severity_explanation,
            horizon_explanations=horizon_explanations,
            simulation_context={
                "tick_count": sim_tick,
                "weather_condition": weather_cond,
                "wind_speed_kmh": round(float(wind_spd), 1),
                "wind_direction_degrees": round(float(wind_dir), 1),
                "weather_severity_multiplier": weather_sev,
                "traffic_congestion_factor": round(traffic_congestion, 2),
                "blocked_roads_count": blocked_roads_count,
                "deployed_teams_count": active_teams_cnt,
                "live_injured_citizens": live_injured,
                "live_endangered_citizens": live_endangered,
                "live_rescued_citizens": live_rescued,
                "field_intelligence_active_incidents": len([s for s in snapshots_by_inc.values() if (s.confidence or 0.0) > 0]),
                "field_blocked_roads_count": field_blocked_roads_count,
                "forecast_engine": forecast_method.upper(),
            },
        )

        dumped_dashboard = response.model_dump(mode="json")
        cls._cached_dashboard = dumped_dashboard
        cls._cache_timestamp = now_t
        if r := get_redis():
            try:
                import json
                r.set("aegis:cache:predictive_dashboard", json.dumps(dumped_dashboard), ex=5)
            except Exception as exc:
                _log.debug("redis_cache_write_error", error=str(exc))

        # C4 FIX: Persist a combined forecast record so prediction_records is
        # actually populated for MAE/MAPE tracking. Fire-and-forget; errors
        # are logged but must not fail the dashboard response.
        try:
            cls.save_prediction_record(
                db=db,
                prediction_type="COMBINED_FORECAST",
                simulation_id=simulation_id,
                forecast_horizon_minutes=60,
                confidence=casualties.confidence_score if hasattr(casualties, "confidence_score") else 0.8,
                prediction_source="SIMULATION+ML",
                predicted_value={
                    "casualties_30m": getattr(casualties, "forecast_30m", None),
                    "casualties_60m": getattr(casualties, "forecast_60m", None),
                    "hospital_saturation_count": len(hosp_forecasts),
                    "resource_shortage_count": sum(
                        1 for r in res_forecasts if getattr(r, "shortage_risk", "LOW") in ("HIGH", "CRITICAL")
                    ),
                    "active_alerts": len(alerts),
                },
                input_snapshot={
                    "active_incidents": len(incidents),
                    "operational_hospitals": len(hospitals),
                    "total_resources": len(resources),
                    "weather_severity": weather_sev,
                },
            )
        except Exception as persist_err:
            _log.warning("prediction_record_persist_failed", error=str(persist_err))

        return response

    @classmethod
    def _active_incidents(cls, db: Session) -> list[Incident]:
        return (
            db.query(Incident)
            .filter(Incident.status.in_(["ACTIVE", "REPORTED", "INVESTIGATING", "RESPONDING"]))
            .all()
        )

    @classmethod
    def get_casualty_forecast(cls, db: Session) -> CasualtyForecastDTO:
        """Returns dedicated casualty & patient forecast."""
        incidents = cls._active_incidents(db)
        return TimeHorizonForecaster.forecast_casualties(incidents)

    @classmethod
    def get_hospital_forecast(cls, db: Session) -> list[HospitalLoadForecastDTO]:
        """Returns dedicated hospital saturation forecast."""
        incidents = cls._active_incidents(db)
        hospitals = db.query(Hospital).filter(Hospital.is_operational.is_(True)).all()
        cas = TimeHorizonForecaster.forecast_casualties(incidents)
        return TimeHorizonForecaster.forecast_hospitals(hospitals, cas)

    @classmethod
    def get_resource_forecast(cls, db: Session) -> list[ResourceDemandForecastDTO]:
        """Returns dedicated resource demand forecast."""
        incidents = cls._active_incidents(db)
        resources = db.query(RescueTeam).all()
        return TimeHorizonForecaster.forecast_resources(resources, incidents)

    @classmethod
    def get_risk_forecast(cls, db: Session) -> list[DisasterRiskForecastDTO]:
        """Returns dedicated disaster risk forecast."""
        incidents = cls._active_incidents(db)
        return TimeHorizonForecaster.forecast_disaster_risk(incidents)

    @classmethod
    def get_fire_spread_forecast(
        cls,
        db: Session,
        wind_direction_degrees: float | None = None,
        wind_speed_kmh: float | None = None,
    ) -> list[FireSpreadForecastDTO]:
        """Returns spatial fire spread zones."""
        incidents = cls._active_incidents(db)
        twin = DigitalTwinEngine()
        if wind_speed_kmh is None:
            wind_speed_kmh = 15.0
            if twin and hasattr(twin, "weather") and twin.weather:
                wind_speed_kmh = getattr(twin.weather, "wind_speed_kmh", 15.0) or 15.0
        if wind_direction_degrees is None:
            wind_direction_degrees = 45.0
            if twin and hasattr(twin, "weather") and twin.weather:
                wind_direction_degrees = getattr(twin.weather, "wind_direction_degrees", 45.0) or 45.0
        return TimeHorizonForecaster.forecast_fire_spread(
            incidents,
            wind_speed_kmh=wind_speed_kmh,
            wind_direction_degrees=wind_direction_degrees,
        )

    @classmethod
    def get_flood_risk_forecast(cls, db: Session) -> list[FloodRiskForecastDTO]:
        """Returns flood inundation risk."""
        incidents = cls._active_incidents(db)
        return TimeHorizonForecaster.forecast_flood_risk(incidents)

    # --- Prediction Persistence & Outcomes -----------------------------------

    @classmethod
    def save_prediction_record(
        cls,
        db: Session,
        prediction_type: str,
        predicted_value: dict[str, Any],
        forecast_horizon_minutes: int = 15,
        simulation_id: str | None = None,
        incident_id: int | None = None,
        confidence: float | None = None,
        prediction_source: str = "SIMULATION",
        input_snapshot: dict[str, Any] | None = None,
    ) -> PredictionRecord:
        """Persists a prediction record for accuracy tracking."""
        record = PredictionRecord(
            prediction_type=prediction_type,
            simulation_id=simulation_id,
            incident_id=incident_id,
            forecast_horizon_minutes=forecast_horizon_minutes,
            predicted_value=predicted_value,
            confidence=confidence,
            prediction_source=prediction_source,
            input_snapshot=input_snapshot,
            created_at=datetime.now(timezone.utc),
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return record

    @classmethod
    def record_outcome(
        cls,
        db: Session,
        record_id: int,
        payload: PredictionOutcomeRecordRequest,
    ) -> PredictionRecordResponse:
        """Records actual observed outcome against a previous prediction."""
        record = db.query(PredictionRecord).filter(PredictionRecord.id == record_id).first()
        if not record:
            raise EntityNotFoundException("PredictionRecord", record_id)

        record.actual_value = payload.actual_value
        if payload.error_rate is not None:
            record.error_rate = payload.error_rate
        db.commit()
        db.refresh(record)
        return PredictionRecordResponse.model_validate(record)

    @classmethod
    def list_prediction_history(
        cls,
        db: Session,
        prediction_type: str | None = None,
        simulation_id: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> tuple[list[PredictionRecordResponse], int]:
        """Retrieves prediction history with filters and pagination."""
        query = db.query(PredictionRecord)
        if prediction_type:
            query = query.filter(PredictionRecord.prediction_type == prediction_type)
        if simulation_id:
            query = query.filter(PredictionRecord.simulation_id == simulation_id)

        total = query.count()
        items = query.order_by(PredictionRecord.created_at.desc()).offset(skip).limit(limit).all()
        return [PredictionRecordResponse.model_validate(item) for item in items], total

    # --- Spread Prediction (Existing & Maintained) ---------------------------

    @staticmethod
    async def predict_spread(db: Session, payload: DisasterPredictionRequest) -> PredictionResponse:
        """Calculate disaster spread radius and generate an LLM XAI explanation."""
        repo = IncidentRepository(db)
        incident = repo.get_by_id(payload.incident_id)
        if incident is None:
            raise EntityNotFoundException("Incident", payload.incident_id)

        base_rate: dict[str, float] = {
            "FIRE": 150.0,
            "WILDFIRE": 500.0,
            "FLOOD": 200.0,
            "GAS_LEAK": 100.0,
            "EARTHQUAKE": 0.0,
            "BUILDING_COLLAPSE": 0.0,
            "LANDSLIDE": 80.0,
            "TSUNAMI": 400.0,
            "ACCIDENT": 0.0,
        }
        type_rate = base_rate.get(incident.disaster_type, 50.0)

        severity_mult: dict[str, float] = {
            "LOW": 0.5,
            "MEDIUM": 1.0,
            "HIGH": 2.0,
            "CRITICAL": 4.0,
        }
        sev_mult = severity_mult.get(incident.severity, 1.0)

        expansion = type_rate * sev_mult * payload.weather_multiplier * payload.time_horizon_hours
        predicted_radius = payload.current_affected_radius_meters + expansion

        area_sq_m = math.pi * (predicted_radius**2)
        population_density = 0.005
        estimated_casualties = int(area_sq_m * population_density * (sev_mult / 4.0))

        confidence = max(0.35, 0.95 - (payload.time_horizon_hours * 0.005))

        ai_client = OllamaClient()
        explanation = await ai_client.generate_explanation(
            incident_type=incident.disaster_type,
            severity=incident.severity,
            radius=payload.current_affected_radius_meters,
            time_horizon=payload.time_horizon_hours,
            predicted_radius=round(predicted_radius, 2),
        )

        return PredictionResponse(
            incident_id=incident.id,
            time_horizon_hours=payload.time_horizon_hours,
            predicted_radius_meters=round(predicted_radius, 2),
            estimated_casualties=estimated_casualties,
            confidence_score=round(confidence, 3),
            explanation=explanation,
            ai_metadata={"model": ai_client.model, "type": "spread_prediction"},
        )

    # --- Resource Optimization (Existing & Maintained) ----------------------

    @staticmethod
    def optimize_allocation(
        db: Session, request: ResourceOptimizationRequest
    ) -> ResourceOptimizationResponse:
        """Greedy priority-weighted resource allocation optimizer."""
        incident_repo = IncidentRepository(db)

        severity_score = {"CRITICAL": 100, "HIGH": 70, "MEDIUM": 40, "LOW": 10}
        status_score = {"REPORTED": 50, "INVESTIGATING": 30, "RESPONDING": 10, "MONITORING": 5}

        scored_incidents = []
        for inc_id in request.incident_ids:
            inc = incident_repo.get_by_id(inc_id)
            if inc is None:
                continue
            urgency = severity_score.get(inc.severity, 10) + status_score.get(inc.status, 0)
            scored_incidents.append((inc, urgency))

        scored_incidents.sort(key=lambda x: x[1], reverse=True)

        available_teams = db.query(RescueTeam).filter(RescueTeam.status == "AVAILABLE").all()
        assigned_team_ids: set[int] = set()
        assignments: list[OptimizedAssignment] = []
        unassigned: list[int] = []

        for incident, urgency_score in scored_incidents:
            teams_for_incident = 0
            teams_with_dist = [
                (
                    team,
                    _haversine_km(
                        team.latitude,
                        team.longitude,
                        incident.latitude,
                        incident.longitude,
                    ),
                )
                for team in available_teams
                if team.id not in assigned_team_ids
            ]
            teams_with_dist.sort(key=lambda x: x[1])

            for team, dist_km in teams_with_dist:
                if teams_for_incident >= request.max_teams_per_incident:
                    break

                eta_min = round(max(1.0, (dist_km / 40.0) * 60.0), 1)
                priority_score = round(urgency_score - (eta_min * 0.5) + (team.members * 1.5), 2)

                assignments.append(
                    OptimizedAssignment(
                        incident_id=incident.id,
                        team_id=team.id,
                        team_name=team.team_name,
                        priority_score=max(0.0, priority_score),
                        distance_km=round(dist_km, 2),
                        eta_minutes=eta_min,
                        rationale=(
                            f"{team.team_name} ({team.vehicle_type}, {team.members} members) "
                            f"is {dist_km:.1f} km away with {eta_min:.0f} min ETA. "
                            f"Assigned to {incident.disaster_type} incident "
                            f"(severity: {incident.severity})."
                        ),
                    )
                )
                assigned_team_ids.add(team.id)
                teams_for_incident += 1

            if teams_for_incident == 0:
                unassigned.append(incident.id)

        coverage_rate = len(scored_incidents) / max(1, len(request.incident_ids))
        avg_priority = sum(a.priority_score for a in assignments) / max(1, len(assignments))
        optimization_score = round(min(100.0, coverage_rate * 50 + avg_priority * 0.5), 2)

        return ResourceOptimizationResponse(
            total_incidents_covered=len(scored_incidents) - len(unassigned),
            total_teams_allocated=len(assigned_team_ids),
            unassigned_incidents=unassigned,
            assignments=assignments,
            optimization_score=optimization_score,
            ai_metadata={"algorithm": "greedy_priority_weighted", "version": "1.0"},
        )

    # --- RL Recommendation (Existing & Maintained) --------------------------

    @staticmethod
    def get_rl_recommendation(
        db: Session, request: RLRecommendationRequest
    ) -> RLRecommendationResponse:
        """Heuristic Reinforcement Learning policy — state to action mapping."""
        incident_repo = IncidentRepository(db)
        incident = incident_repo.get_by_id(request.incident_id)
        if incident is None:
            raise EntityNotFoundException("Incident", request.incident_id)

        severity_value = {"LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}
        severity_val = severity_value.get(incident.severity, 2)
        team_deficit = request.active_incident_count - request.available_team_count
        shelter_pressure = request.shelter_capacity_percent > 80.0

        recommended_actions: list[RLAction] = []

        if severity_val >= 3:
            # Trivial incident guard: If casualties <= 2 and zero critical patients, dispatch single unit rather than multi-team taskforce
            raw_cas = getattr(incident, "estimated_casualties", None)
            raw_crit = getattr(incident, "critical_patients", None)
            is_trivial = (
                isinstance(raw_cas, (int, float))
                and isinstance(raw_crit, (int, float))
                and raw_cas <= 2
                and raw_crit == 0
            )
            team_count = 1 if is_trivial else 2
            recommended_actions.append(
                RLAction(
                    action_type="DISPATCH_TEAM",
                    priority=1,
                    confidence=0.95,
                    parameters={"incident_id": request.incident_id, "count": team_count},
                    rationale=(
                        f"Incident severity is {incident.severity} (dispatched {team_count} unit{'s' if team_count > 1 else ''}). "
                        "Immediate team dispatch is the highest-priority action."
                    ),
                )
            )

        if severity_val >= 4 and not shelter_pressure:
            recommended_actions.append(
                RLAction(
                    action_type="EVACUATE_CITIZENS",
                    priority=2,
                    confidence=0.88,
                    parameters={
                        "incident_id": request.incident_id,
                        "radius_meters": incident.affected_radius_meters or 1000,
                    },
                    rationale=(
                        "CRITICAL severity with available shelter capacity. "
                        "Immediate citizen evacuation will reduce casualties."
                    ),
                )
            )

        if shelter_pressure:
            recommended_actions.append(
                RLAction(
                    action_type="OPEN_SHELTER",
                    priority=2,
                    confidence=0.82,
                    parameters={"target_capacity_increase": 200},
                    rationale=(
                        f"Shelter system is at {request.shelter_capacity_percent:.0f}% capacity. "
                        "Opening additional shelter space is critical."
                    ),
                )
            )

        if team_deficit > 0:
            recommended_actions.append(
                RLAction(
                    action_type="REQUEST_REINFORCEMENT",
                    priority=3,
                    confidence=0.75,
                    parameters={"requested_teams": min(5, team_deficit + 2)},
                    rationale=(
                        f"Team deficit: {team_deficit} more incidents than available teams. "
                        "Requesting mutual aid reinforcement."
                    ),
                )
            )

        if request.active_incident_count >= 5 and severity_val < 4:
            recommended_actions.append(
                RLAction(
                    action_type="ESCALATE_SEVERITY",
                    priority=4,
                    confidence=0.70,
                    parameters={"incident_id": request.incident_id, "new_severity": "HIGH"},
                    rationale=(
                        f"Load high ({request.active_incident_count} incidents). "
                        "Escalating severity for resource prioritization."
                    ),
                )
            )

        if not recommended_actions or severity_val <= 2:
            recommended_actions.append(
                RLAction(
                    action_type="MONITOR",
                    priority=len(recommended_actions) + 1,
                    confidence=0.60,
                    parameters={"interval_minutes": 15},
                    rationale="Situation is stable. Continue active monitoring.",
                )
            )

        state_vector: dict[str, Any] = {
            "incident_id": request.incident_id,
            "severity_encoded": severity_val,
            "active_incidents": request.active_incident_count,
            "available_teams": request.available_team_count,
            "team_deficit": team_deficit,
            "shelter_pressure": shelter_pressure,
            "simulation_tick": request.simulation_tick,
        }

        # Experimental opt-in: If caller explicitly requests policy="ppo", run trained PPO agent
        policy_choice = getattr(request, "policy", "rule_based")
        if policy_choice == "ppo":
            from app.modules.ml_intelligence.rl_env import TrainedPPODispatchPolicy

            ppo_state = {
                "estimated_casualties": incident.estimated_casualties or 0,
                "critical_patients": getattr(incident, "critical_patients", 0) or 0,
                "affected_radius_meters": incident.affected_radius_meters or 100.0,
                "disaster_type": incident.disaster_type,
            }
            ppo_result = TrainedPPODispatchPolicy.select_action(ppo_state)
            recommended_actions.insert(
                0,
                RLAction(
                    action_type=ppo_result["recommended_action"],
                    priority=1,
                    confidence=ppo_result.get("confidence", 0.90),
                    parameters={
                        "action_index": ppo_result["action_index"],
                        "guard_triggered": ppo_result.get("guard_triggered"),
                    },
                    rationale=ppo_result.get("rationale", "PPO experimental dispatch recommendation."),
                ),
            )
            policy_version = "ppo-experimental-v1"
            ai_metadata = {
                "type": "ppo_experimental",
                "incident_severity": incident.severity,
                "ppo_action": ppo_result,
            }
        else:
            # Default operational policy: rule-based heuristic
            policy_version = "heuristic-v1"
            ai_metadata = {"type": "heuristic_rl", "incident_severity": incident.severity}

        return RLRecommendationResponse(
            incident_id=request.incident_id,
            state_vector=state_vector,
            recommended_actions=recommended_actions,
            policy_version=policy_version,
            ai_metadata=ai_metadata,
        )

    # --- XAI Explainability (Existing & Maintained) -------------------------

    @staticmethod
    async def explain_decision(
        request: ExplainabilityRequest,
    ) -> ExplainabilityResponse:
        """Generate a plain-language explanation for any system decision."""
        ai_client = OllamaClient()

        context_str = "\n".join(f"  - {k}: {v}" for k, v in request.context.items())
        audience_note = (
            "Use tactical, precise language for a field commander."
            if request.target_audience == "commander"
            else "Use plain, accessible language for a general audience."
        )

        prompt = (
            f"You are an AI assistant for an emergency management platform.\n"
            f"Explain the following {request.decision_type} decision in clear terms.\n"
            f"Audience: {request.target_audience}. {audience_note}\n\n"
            f"Decision context:\n{context_str}\n\n"
            f"Provide:\n"
            f"1. A 2-3 sentence explanation of WHY this decision was made.\n"
            f"2. The top 3 contributing factors as bullet points.\n"
            f"Keep the total response under 150 words."
        )

        explanation_text = await ai_client.raw_generate(prompt)

        key_factors = [
            line.lstrip("•-* ").strip()
            for line in explanation_text.split("\n")
            if line.strip().startswith(("•", "-", "*", "1.", "2.", "3."))
        ][:3]

        if not key_factors:
            key_factors = [
                f"Decision type: {request.decision_type}",
                f"Context parameters: {len(request.context)} factors considered",
                "Optimization based on current system state",
            ]

        return ExplainabilityResponse(
            decision_type=request.decision_type,
            explanation=explanation_text,
            key_factors=key_factors,
            confidence=0.85,
            ai_metadata={"model": ai_client.model, "type": "xai_explanation"},
        )

    # --- Legacy Compatibility ------------------------------------------------

    @staticmethod
    def predict_disaster_spread(
        request: DisasterSpreadPredictionRequest,
    ) -> DisasterSpreadPredictionResponse:
        """Legacy disaster spread prediction — kept for backward compatibility."""
        velocity = round(
            request.wind_speed_kmh * 0.2 + (2.0 if request.severity == "CRITICAL" else 1.0),
            2,
        )
        direction = 45.0

        inner_radius = velocity * request.forecast_hours * 200.0
        outer_radius = inner_radius * 2.5

        zones = [
            AffectedZone(
                radius_meters=round(inner_radius, 2),
                risk_level="HIGH",
                estimated_impacted_population=int(inner_radius * 1.5),
                recommended_action="Immediate evacuation mandatory. Deploy fire & rescue assets.",
            ),
            AffectedZone(
                radius_meters=round(outer_radius, 2),
                risk_level="MEDIUM",
                estimated_impacted_population=int(outer_radius * 2.0),
                recommended_action="Prepare secondary perimeter reserves.",
            ),
        ]

        return DisasterSpreadPredictionResponse(
            disaster_id=request.disaster_id,
            disaster_type=request.disaster_type,
            forecast_hours=request.forecast_hours,
            spread_direction_degrees=direction,
            spread_velocity_kmh=velocity,
            confidence_score=0.92,
            zones=zones,
        )
