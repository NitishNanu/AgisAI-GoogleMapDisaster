# 06. Predictive AI (Sidebar: 🔮 Predictive AI)

## 📌 Role & Purpose
**Predictive AI** (`PredictiveDashboard.jsx`) multi-horizon forecasts (`+5m`, `+15m`, `+30m`, `+60m`) combine karta hai — casualty surge, hospital ER/ICU saturation, emergency fleet shortages, spatial fire/flood spread, proactive alerts, aur TreeSHAP Explainable AI.

---

## ⚙️ How It Works (Dynamic Backend + Frontend Pipeline)

### 1. Live Input Fusion (`backend/app/modules/prediction/service.py`)
`PredictionService.get_predictive_dashboard()` combine karta hai:
1. **Database Entities**: `ACTIVE`, `REPORTED`, `INVESTIGATING`, aur `RESPONDING` incidents, operational `Hospital` beds/ICU, aur `RescueTeam` statuses.
2. **Deployed Team Mitigation**: Actively dispatched/en-route/on-scene units (`DISPATCHED`, `ON_SCENE`, `DEPLOYED`, `EN_ROUTE`, `OPERATIONAL`) surge growth ko mitigate karte hain.
3. **Live Digital Twin Telemetry**: `DigitalTwinEngine` se `tick_count`, `weather.condition`, `wind_speed_kmh`, `wind_direction_degrees`, `traffic.road_congestion_factor`, `blocked_roads_count`, aur live citizen counts (`injured`, `endangered`, `rescued`) pull karta hai.
4. **Trained PyTorch LSTM Integration**: Agar `replay_manager` mein `>= 2` historical tick snapshots hain, toh `LSTMDisasterForecaster` (`weights/lstm_forecaster_weights.pt`, 2-layer `nn.LSTM` trained on 10,000 synthetic trajectories) `+5m/+15m/+30m/+60m` delta multipliers predict karta hai jo `TimeHorizonForecaster.forecast_casualties()` mein physics-based exponential progression ke saath blend hota hai.

### 2. Forecasting Modules (`backend/app/modules/prediction/forecaster.py`)
- **Casualties (`forecast_casualties`)**: Exponential spread weighted by `DISASTER_GROWTH_FACTORS`, `SEVERITY_FACTORS`, `weather_severity`, deployed `team_mitigation`, `traffic_congestion` penalty, live citizen injuries, aur LSTM ratio.
- **Hospital ER & ICU Saturation (`forecast_hospitals`)**: Operational facilities ke beds/ICU load ko incoming admissions ke hisaab se `+5m..+60m` horizons par project karta hai (`NORMAL | ELEVATED | WARNING | CRITICAL | OVERLOAD`) aur `expected_overload_minutes` flag karta hai.
- **Fleet Demand & Shortages (`forecast_resources`)**: DB vehicle types normalize karta hai (`BOAT` -> `RESCUE_BOAT`, `AMBULANCE`, `FIRE_TRUCK`, `RESCUE_VAN`, `HAZMAT_UNIT`, `HELICOPTER`) aur congestion-adjusted demand vs available fleet calculate karta hai.
- **Fire Spread & Flood Risk (`forecast_fire_spread`, `forecast_flood_risk`)**: Wind meteorological-to-downwind direction `(wind_from + 180) % 360`, spread velocity, concentric zones, aur rainfall-scaled inundation estimates compute karta hai.
- **Predictive Alerts (`alerts.py`)**: Cooldown-deduplicated (`COOLDOWN_SECONDS = 120` in Redis/memory) `HOSPITAL_OVERLOAD`, `RESOURCE_SHORTAGE`, `CASUALTY_SURGE`, aur `DISASTER_SPREAD` alerts.

### 3. XGBoost + TreeSHAP Explainability (`ml_intelligence/severity_model.py`, `xai.py`)
- **7 Exact Features**: `estimated_casualties`, `critical_patients`, `affected_radius_meters`, `wind_speed_kmh`, `rainfall_mm`, `disaster_type`, `priority`.
- **`shap.TreeExplainer`**: Exact log-odds margin Shapley contributions compute karta hai `0m` (`NOW`), `+5m`, `+15m`, `+30m`, `+60m` horizons ke liye (`horizon_explanations`) AND har tracked active hazard epicenter ke liye (`disaster_risk[i].severity_explanation`).

### 4. Dynamic Dashboard UI & RBAC (`PredictiveDashboard.jsx`)
- Clicking **`+5m`, `+15m`, `+30m`, `+60m`** dynamically updates: Casualty KPI card, Hospital Risk KPI card, Fleet Shortage KPI card, Hospital & Fleet rows, Spatial Hazard Propagation cards (`onSelectIncident` jumps to map), aur TreeSHAP Bar Chart.
- Live WebSocket subscriptions (`SIMULATION_TICK_DELTA`, `SIMULATION_TICK`, `INCIDENT_*`, `MISSION_UPDATED`, `prediction.updated`) aur manual `↻` button `?refresh=true` pass karke backend cache bypass karte hain.
- Unauthenticated sessions ke liye `/predictions/dashboard` hospitals, resources, aur `OVERLOAD`/`SHORTAGE` alerts strip karta hai (UI `🔒 Authentication Required` banners dikhata hai).
