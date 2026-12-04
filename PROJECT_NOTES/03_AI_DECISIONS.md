# 03. AI Decisions (Sidebar: 🧠 AI Decisions)

## 📌 Role & Purpose
**AI Tactical Decision Review** (`DecisionReviewPanel.jsx`) AegisAI ka **Human-in-the-Loop (HITL)** optimization engine hai. Jab multiple disasters ek saath chal rahe hon, toh yeh constrained global mathematical optimization solve karke fleet assignments recommend karta hai jinhe Commander **Approve & Dispatch**, **Execute**, ya **Reject** kar sakta hai.

---

## ⚙️ How It Works (Technical Implementation)

### 1. Decision Engine Pipeline (`backend/app/modules/ai/decision_engine/`)
1. **State Aggregation (`state.py` — `StateAggregator`)**:
   - DB se `ACTIVE`/`RESPONDING` incidents, unke **`FieldIntelligence` snapshots** (`advisory_severity`, `blocked_roads`, `requested_vehicles`, `escalation_recommended`, `confidence`), `RescueTeam`, `Hospital` (`is_operational=True`), aur `Shelter` fetch karta hai; `DigitalTwinEngine` se `weather`, `traffic`, aur `roads` leta hai.
   - *(Note: DB-mode mein hospital capacity baseline heuristic `75%` general / `70%` ICU occupancy assume karta hai agar simulation state override na ho.)*
2. **Candidate Generation (`candidates.py` — `CandidateGenerator`)**:
   - Available & capable units ke liye concurrently `OSRMService.get_route` (with `_route_cache`) run karta hai, jabki incompatible/unavailable units ke liye fast Haversine fallback use karta hai.
   - **Live Road Blockage Detour**: Agar `FieldIntelligence.blocked_roads` mein `N` blocked roads hain (cap `4`), ground units ka ETA `× (1 + 0.15 × N)` aur distance `× (1 + 0.08 × N)` hota hai; `HELICOPTER` aerial bypass karta hai.
3. **Hard Constraints (`constraints.py` — `ConstraintEngine`)**:
   - `ResourceAvailableConstraint`: status must be `AVAILABLE`.
   - `ResourceCapabilityConstraint`: `DISASTER_PRIMARY_VEHICLES` mapping (e.g. `FIRE -> {FIRE_TRUCK, HELICOPTER}`, `FLOOD -> {RESCUE_BOAT, HELICOPTER, AMBULANCE}`, `HAZMAT -> {HAZMAT_UNIT, FIRE_TRUCK}`, `MEDICAL -> {AMBULANCE, HELICOPTER}`).
   - `HospitalCapacityConstraint`: applied for `AMBULANCE`/`HELICOPTER` (operational, beds > 0, ICU > 0 if critical patients > 0).
   - `EnergyLevelConstraint`: `fuel_level_percent >= 15.0` and `battery_level_percent >= 15.0`.
4. **Multi-Criteria Scoring (`scoring.py` — `ScoringEngine`)**:
   - Default weights (`DispatchScoringPolicyConfig`): `eta_weight=0.30`, `distance_weight=0.20`, `capability_weight=0.20`, `availability_weight=0.15`, `hospital_capacity_weight=0.10`, `risk_weight=0.05`.
   - **Live Feedback Adjustments**: Ground units on blocked roads get weather/risk penalty (`+min(0.30, 0.08 × N)`), `requested_vehicles` matches get `+0.08 × confidence`, aur active escalation raises score by `+0.04 × confidence`.
5. **Dispatch Policies (`policies.py` & `optimizer.py`)**:
   - `BASELINE` (`NearestResourcePolicy`): Independent nearest-unit greedy dispatch.
   - `HEURISTIC` (`WeightedDispatchPolicy`): Max suitability score per incident.
   - `OPTIMIZED` (`OptimizationPolicy`, default): Global bipartite matching via **`scipy.optimize.linear_sum_assignment`** (`GlobalAssignmentOptimizer`, minimizing `100.0 - cand.suitability * PRIORITY_WEIGHTS[severity]`, boosted by `× (1 + 0.25 × confidence)` when `escalation_recommended=True`; greedy fallback if SciPy fails).
   - `ML_ASSISTED` (`MLAssistedPolicy`): Runs `DisasterSeverityModel` (XGBoost) first to update severity/radius multipliers, then runs `OptimizationPolicy`.
   - Automatic fallback hierarchy in `DecisionEngine`: `OPTIMIZED/ML_ASSISTED` &rarr; `HEURISTIC` &rarr; `BASELINE`.

### 2. Explainability, Active-Incident Filtering & HITL Lifecycle (`ai/service.py`, `ai/repository.py`, `DecisionReviewPanel.jsx`)
- Har generated decision **`REVIEW_REQUIRED`** status mein DB (`ai_decisions`) mein save hoti hai (UI duplicates ko `(policy_name, incident_id, resource_id)` key se `×N` badge ke saath collapse karta hai).
- **Stale Decision Auto-Cleanup (`repository.py`)**:
  - `AIDecisionRepository.list_decisions()` `incidents` par `outerjoin` karke un `REVIEW_REQUIRED` cards ko automatically hide karta hai jinke incident pehle hi `RESOLVED`, `COMPLETED`, ya `CANCELLED` ho chuke hain.
  - Incident resolve hone ya aakhri mission `COMPLETED` hone par `expire_pending_for_incident()` bachi hui `REVIEW_REQUIRED` rows ko `DecisionStatus.EXPIRED` (`"EXPIRED"`) mein move kar deta hai.
- **UI Actions in `DecisionReviewPanel.jsx`**:
  - **Narrative Summary**: Calls `GET /api/v1/ai/decisions/{id}/explanation` (Ollama LLM ya deterministic fallback + feature attributions bar chart).
  - **Approve & Dispatch (`ADMIN|COMMANDER`)**: Calls `POST /api/v1/ai/decisions/{id}/approve` with `{ auto_execute: true }`, jo nested savepoint (`db.begin_nested()`) + atomic status check (`APPROVED` or `MODIFIED`) ke saath `AssignmentService.create_assignment` execute karta hai, `AI_DECISION_EXECUTED` + `MISSION_CREATED` broadcast karta hai, aur `Dashboard.jsx` mein Missions list immediately refresh karta hai.
  - **Reject (`ADMIN|COMMANDER`)**: Calls `POST /api/v1/ai/decisions/{id}/reject` with reason aur `AIDecisionFeedback` save karta hai.
  *(Note: Backend par `POST /ai/decisions/{id}/modify` aur `aiDecisionService.modifyDecision()` maujood hain, par current React panel mein separate Modify form UI render nahi hota.)*
