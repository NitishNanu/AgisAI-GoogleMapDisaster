# 07. Analytics (Sidebar: 📊 Analytics)

## 📌 Role & Purpose
**Analytics** (`AnalyticsDashboard.jsx`) command headquarters ke operational KPIs, incident distributions (type/severity/status), fleet & shelter utilization, hospital bed audits, CSV exports, aur incident After-Action Reviews (AAR) provide karta hai.

---

## ⚙️ How It Works (Actual Backend & Frontend Implementation)

### 1. Operational KPIs & Breakdowns (`backend/app/modules/analytics/`)
- **Endpoints (`router.py`)**:
  - `GET /api/v1/analytics/dashboard` — Active incidents, critical active incidents, total/operational hospitals, available shelter capacity, and `AVAILABLE` / `DISPATCHED` rescue teams.
  - `GET /api/v1/analytics/incidents/by-type`, `/by-severity`, `/by-status` — Aggregated database counts.
  - `GET /api/v1/analytics/resources/utilization` (`ADMIN|COMMANDER|DISPATCHER`) — Team utilization (`dispatched / total * 100`), shelter occupancy %, hospital summary, aur 10 most recent assignments.
  - `GET /api/v1/analytics/audit/hospitals` (`ADMIN|COMMANDER|MEDIC`) — Facility-wise bed/ICU capacity, oxygen readiness %, aur blood bank readiness %.
  - `GET|POST /api/v1/analytics/reports` (`ADMIN|COMMANDER`) — Persists `AnalyticsReport` snapshot (`avg_response_time_minutes` over completed assignments, `system_health_score`).

### 2. After-Action Review (AAR) & Exports (`reports_engine.py`)
- **Incident AAR (`GET /api/v1/analytics/aar/incident/{incident_id}`)**: Compiles assigned unit details, completed assignment duration minutes, operational hospitals, estimated casualties prevented (`0.85 * affected` if `RESOLVED`/`CONTAINED`, else `0.40 * affected`), operational efficiency score (`50..100`), and executive lessons learned.
  - Frontend modal mein **`Export ICS Report (PDF)`** button direct `GET /api/v1/incidents/{id}/report.pdf` trigger karta hai.
  - `Dashboard.jsx` ab `allDisasters` (resolved incidents samet) `AnalyticsDashboard` ko pass karta hai taaki resolved incidents AAR list mein dikhein.
- **CSV Export (`GET /api/v1/analytics/export/incidents/csv`)**: Streams all `Incident` records as `incidents_export.csv`.

*(Honesty Note: `Analytics` module mein K-Means/DBSCAN clustering, geographic heatmaps, ya dedicated MTTD/MTTA metrics implemented nahi hain.)*
