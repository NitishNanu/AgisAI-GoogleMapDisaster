# 02. Missions (Sidebar: 📡 Missions)

## 📌 Role & Purpose
**Missions** tab (`MissionControl.jsx`) active emergency deployments (`ResourceAssignment` records) ko track karta hai aur responders/commanders ko live status advance karne, AI SITREP generate karne, aur Hospital Medevac transfer calculate karne deta hai.

---

## ⚙️ How It Works (Technical Implementation)

### 1. Mission Lifecycle State Machine
- **Source Files**: `backend/app/services/assignment_service.py`, `backend/app/modules/resource/enums.py`, `backend/app/api/routes/missions.py`
- **`AssignmentStatus` Enum**: `ASSIGNED`, `DISPATCHED`, `EN_ROUTE`, `ARRIVED`, `ON_SCENE`, `OPERATIONAL`, `MEDEVAC`, `STAGED`, `COMPLETED`, `CANCELLED`.
- **Backend Enforced Transitions (`ALLOWED_TRANSITIONS`)**:
  - `ASSIGNED` &rarr; `{DISPATCHED, EN_ROUTE, CANCELLED}`
  - `DISPATCHED` &rarr; `{EN_ROUTE, ARRIVED, CANCELLED}`
  - `EN_ROUTE` &rarr; `{ARRIVED, ON_SCENE, CANCELLED}`
  - `ARRIVED` &rarr; `{ON_SCENE, OPERATIONAL, MEDEVAC, COMPLETED, CANCELLED}`
  - `ON_SCENE` &rarr; `{OPERATIONAL, MEDEVAC, COMPLETED, CANCELLED}`
  - `OPERATIONAL` &rarr; `{MEDEVAC, COMPLETED, CANCELLED}`
  - `MEDEVAC` &rarr; `{COMPLETED, CANCELLED}`
  - `COMPLETED`, `CANCELLED` &rarr; terminal.
- **Row-Level Locking, WebSocket Sync & Auto-Cleanup**:
  - `AssignmentService` PostgreSQL `SELECT ... FOR UPDATE` locks ke saath double-dispatch (`409 Conflict`) block karta hai (`ACTIVE_MISSION_STATUSES`).
  - Dispatch ya AI decision execution par backend `MISSION_CREATED` + `AI_DECISION_EXECUTED` broadcast karta hai (`missions` / `ai`), aur `Dashboard.jsx` auto-refresh karke duplicate dispatch button ki jagah active mission status badge dikhata hai.
  - Mission `COMPLETED`/`CANCELLED` hone par rescue team wapas `AVAILABLE` ho jati hai; agar incident par koi aur active mission na ho toh `COMPLETED` case mein incident `RESOLVED` hota hai **aur saath hi `AIDecisionRepository.expire_pending_for_incident()` us incident ki bachi hui `REVIEW_REQUIRED` AI recommendations ko `EXPIRED` kar deta hai**.
- **Frontend Stepper (`MissionControl.jsx`)**: UI progress stepper `DISPATCHED -> EN_ROUTE -> ARRIVED -> OPERATIONAL -> MEDEVAC -> COMPLETED` render karta hai (direct `MEDEVAC` from `ARRIVED`/`ON_SCENE`/`OPERATIONAL` included) aur **`Focus Route`** click karne par map `activeRoute` `<Polyline>` focus karta hai. (Historical city replay scrubber **Digital Twin** tab mein hai, Missions tab mein nahi.)

### 2. Autonomous Mission Agent (`MissionOperationsAgent`)
- **Source File**: `backend/app/modules/ai/agents/mission_agent.py`
- **Anomaly Detection (`monitor_all_missions` / `GET /api/v1/agents/mission/monitor-all`)**:
  - **ETA Slippage**: `EN_ROUTE`/`DISPATCHED` missions jahan elapsed time `> est_eta * 1.5` (with fallback threshold) ho gaya ho.
  - **Medical Mismatch**: `critical_patients > 5` par non-`AMBULANCE`/`HELICOPTER` unit assigned ho.
  - **Light Crew Warning**: High/Critical incident par `members < 4`.
  *(Note: Fuel/Battery `<15%` check static `EnergyLevelConstraint` mein hai jo AI Decision Engine candidates filter karta hai.)*
- **SITREP Synthesis (`POST /api/v1/agents/mission/{assignment_id}/sitrep` ya `/api/v1/missions/{id}/sitrep`)**: Mission telemetry, anomalies, aur prompt-isolated `FieldIntelligence` updates (`<<<BEGIN_FIELD_REPORTS_DATA>>>` with `[Update #ID]` citations) combine karke tactical SITREP aur next steps return karta hai (Ollama LLM + deterministic template fallback).

### 3. Dynamic Medevac Allocation & Road Routing
- **Source Routes**: `POST /api/v1/missions/{assignment_id}/medevac` aur `POST /api/v1/agents/mission/{assignment_id}/medevac`
- `MissionOperationsAgent.generate_medevac_recommendation` concurrently (`OSRMService.get_route` + Haversine fallback) operational hospitals evaluate karta hai based on distance, available ICU beds, general beds, aur trauma level, aur best + alternative hospitals + route geometry return karta hai.
