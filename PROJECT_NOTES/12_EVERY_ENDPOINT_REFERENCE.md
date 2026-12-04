# 12. Every Endpoint & System Capability Reference (Why, How & What)

> **Verified Live Count (from `backend/app/main.py` & `backend/app/api/router.py`):**
> **167 OpenAPI HTTP routes** (`153` canonical endpoints + `14` `/api/v1/prediction/predictions/*` legacy aliases) **+ 1 `/metrics` endpoint + 1 WebSocket stream (`/ws/v1/stream`) = 169 total mounted endpoints.**

---

## 0. System Layers — The Big Picture ("Why, How & What")

| Layer | Why It Exists | How It Works | Key Implementation |
| :--- | :--- | :--- | :--- |
| **PostgreSQL 17.10 + PostGIS 3.6.2** | Single source of truth for users, incidents, updates, missions, hospitals, shelters, AI decisions, and SHA-256 audit logs. | SQLAlchemy 2.0 ORM (`SessionLocal`) + `Geography(POINT, srid=4326)` spatial queries, plus explicit session safety timeouts (`lock_timeout=5000ms`, `idle_in_transaction_session_timeout=30000ms`, `statement_timeout=20000ms`). | `backend/app/core/database/session.py` |
| **WebSocket Pub/Sub (`/ws/v1/stream`)** | Push live map updates, missions, citizen feedback, escalations, and AI recalculations to dashboards without polling. | Channel-based async `ConnectionManager` (`all`, `incidents`, `missions`, `resources`, `simulation`, `ai`, `alerts`) with JWT token verification. | `backend/app/api/routes/websocket.py`, `core/events/websocket.py` |
| **Redis / In-Memory Fallback** | Low-latency prediction caching (5s TTL), API idempotency (`24h` TTL), alert cooldowns (`120s`), and SlowAPI rate limiting. | Connects to `REDIS_URL`; automatically degrades to thread-safe in-memory `OrderedDict` / memory counters if Redis is offline. | `backend/app/core/cache/`, `core/middleware/rate_limiter.py` |
| **RabbitMQ / Circuit Breaker** | Durable async fan-out for alert notifications across workers. | `aio_pika` topic exchange (`aegisai.events`); automatically skipped for 30s if broker is unreachable so API requests never stall. | `backend/app/core/events/rabbitmq.py` |
| **Hybrid AI Stack** | Combine deterministic OR guarantees with ML/XAI/NLP/CV/LLM without trusting raw LLMs to dispatch units blindly. | SciPy LSA optimizer + XGBoost (`4-class` severity) + `shap.TreeExplainer` + PyTorch 2-layer LSTM + TF-IDF NLP + MobileNetV3 SSD + Ollama (`llama3.2:3b` with deterministic template fallbacks). | `backend/app/modules/ai/`, `ml_intelligence/`, `prediction/` |
| **Frontend Command SPA** | Unified command center, tactical map, citizen reporting/feedback, and HITL AI review. | React 19 + Vite 8 + React-Leaflet + IndexedDB offline queue (`OfflineQueueManager`) + in-memory JWT access token (`AuthContext`). | `frontend/src/` |

---

## 1. Infrastructure, Health & Real-Time Streaming (4 Endpoints)

| Method & Path | Auth / Role | Why It Exists | How It Works |
| :--- | :--- | :--- | :--- |
| `GET /` | Public | Quick smoke check that FastAPI service is up. | Returns service name, version, environment, and `/docs` link (`backend/app/main.py`). |
| `GET /api/v1/health` | Public | Live readiness probe across all downstream dependencies. | Probes PostgreSQL (`SELECT 1`), PostGIS (`PostGIS_Version()`), Redis (`PING`), RabbitMQ status, and Digital Twin engine (`backend/app/api/routes/health.py`). |
| `GET /metrics` | Public | Prometheus scraping endpoint (excluded from OpenAPI schema). | Exposes `HTTP_REQUESTS_TOTAL` and `HTTP_REQUEST_DURATION` histograms collected by HTTP middleware (`backend/app/main.py`). |
| `WS /ws/v1/stream` | Optional JWT (`?token=...`) | Real-time bidirectional event push to React dashboards. | Authenticates JWT when provided (or degraded anonymous subscription), subscribes client to channels, and streams JSON event envelopes (`backend/app/api/routes/websocket.py`). |

### Key WebSocket Event Types Broadcasted
- `INCIDENT_CREATED`, `INCIDENT_UPDATED` (`incidents`)
- `INCIDENT_FEEDBACK`, `FIELD_INTELLIGENCE_UPDATED` (`incidents`)
- `ESCALATION_PROPOSED`, `ESCALATION_RESOLVED` (`incidents`)
- `MISSION_CREATED`, `MISSION_UPDATED` (`missions`)
- `AI_DECISION_CREATED`, `AI_DECISION_EXECUTED`, `AI_RECALCULATED` (`ai` / `incidents`)
- `SIMULATION_TICK_DELTA`, `SIMULATION_TICK`, `SCENARIO_LAUNCHED` (`simulation`)

---

## 2. Authentication & User Management (11 Endpoints)

| Method & Path | Auth / Role | Why It Exists | How It Works |
| :--- | :--- | :--- | :--- |
| `POST /api/v1/auth/register` | Public | Self-service signup (creates `CITIZEN` by default). | Hashes password (`bcrypt`), creates `User`, issues JWT token pair (`modules/auth/router.py`). |
| `POST /api/v1/auth/login` | Public | Authenticate user and receive access + refresh tokens. | Verifies credentials via `AuthService`, issues 60m access token (held in browser memory) + 7d refresh token (`localStorage`). |
| `POST /api/v1/auth/refresh` | Public (Refresh JWT) | Keep active session alive silently without re-login. | Validates & rotates refresh token, revoking old token (`auth/service.py`). |
| `POST /api/v1/auth/logout` | Authenticated (Any) | Terminate session safely. | Revokes refresh token in DB/store so it cannot be reused. |
| `GET /api/v1/auth/me` | Authenticated (Any) | Load logged-in user's profile and RBAC role (`ADMIN`, `COMMANDER`, `DISPATCHER`, `MEDIC`, `RESPONDER`, `CITIZEN`). | Returns current `User` schema from JWT bearer identity. |
| `PATCH /api/v1/auth/me/password` | Authenticated (Any) | Let any signed-in user rotate their own password. | Verifies old password hash, writes new bcrypt hash. |
| `GET /api/v1/users` | `ADMIN` | User directory administration. | Paginated query of `users` table. |
| `GET /api/v1/users/{user_id}` | `ADMIN \| COMMANDER` | Inspect operator/citizen account metadata. | Fetches single `User` by primary key. |
| `PATCH /api/v1/users/{user_id}/role` | `ADMIN` | Promote/change operational clearance role. | Validates `UserRole` enum and updates `user.role`. |
| `PATCH /api/v1/users/{user_id}/deactivate` | `ADMIN` | Revoke compromised or inactive account access. | Sets `is_active = False` without deleting historical audit trail. |
| `PATCH /api/v1/users/{user_id}/reactivate` | `ADMIN` | Restore access for deactivated user. | Sets `is_active = True`. |

---

## 3. Incidents, Citizen Feedback, Field Intelligence & Escalations (17 Endpoints)

Source: `backend/app/modules/incident/router.py`, `service.py`, `field_intelligence.py`, `pdf_report.py`.

| Method & Path | Auth / Role | Why It Exists | How It Works |
| :--- | :--- | :--- | :--- |
| `POST /api/v1/incidents` | Authenticated (Any, incl. `CITIZEN`) | Report a new emergency incident (UI "Report Disaster" / API). | Idempotency-checked (`24h` key), stores PostGIS `POINT(lon lat)`, broadcasts `INCIDENT_CREATED`, invalidates prediction cache. |
| `GET /api/v1/incidents` | Public | List/filter active or historical incidents. | Filters by `status`, `severity`, `disaster_type` with pagination. |
| `GET /api/v1/incidents/{incident_id}` | Public | Retrieve full incident state. | Fetches `Incident` + spatial fields by ID. |
| `PUT /api/v1/incidents/{incident_id}` | `ADMIN \| COMMANDER \| DISPATCHER` | Update severity, status (`RESOLVED`, etc.), radius, or coordinates. | Persists partial updates; **if status moves to `RESOLVED`/`COMPLETED`/`CANCELLED`, automatically calls `AIDecisionRepository.expire_pending_for_incident()`** so stale AI cards disappear. |
| `DELETE /api/v1/incidents/{incident_id}` | `ADMIN \| COMMANDER` | Remove duplicate or erroneous test incident. | Hard-deletes `Incident` row and logs event. |
| `GET /api/v1/incidents/{incident_id}/nearest-rescue-team` | Public | Find single closest `AVAILABLE` fleet unit. | PostGIS `ST_Distance` query (Haversine fallback). |
| `GET /api/v1/incidents/{incident_id}/nearby-hospitals` | Public | Locate operational hospitals near disaster perimeter. | PostGIS `ST_DWithin` / `ST_Distance` radius filter. |
| `GET /api/v1/incidents/{incident_id}/nearby-shelters` | Public | Locate shelters with capacity near incident. | PostGIS spatial filter + occupancy metadata. |
| `GET /api/v1/incidents/{incident_id}/recommended-teams` | Public | Rank best dispatch candidates for UI "Top Dispatch Units". | `SmartDispatchService` + `ResponseScoringService`: `0.40` vehicle suitability + `0.25` distance + `0.25` OSRM ETA + `0.10` availability. |
| `POST /api/v1/incidents/auto-discover` | Authenticated (Any) | One-step unstructured text triage + geocoding + nearby asset discovery. | Runs TF-IDF 9-class classifier + NER/Ollama extractor + Nominatim/Sector geocoder; optionally saves `Incident`. |
| `GET /api/v1/incidents/{incident_id}/report.pdf` | `ADMIN \| COMMANDER \| DISPATCHER` | Export official ICS-201 / ICS-204 Situation Briefing PDF. | ReportLab vector PDF (`pdf_report.py`) with perimeter sketch, unit assignments, Field Intelligence summary, & SHA-256 audit log `INCIDENT_REPORT_EXPORTED`. |
| `GET /api/v1/incidents/{incident_id}/updates` | Public | Read chronological citizen & responder ground updates. | Queries `incident_updates` ordered newest-first with verification status & NLP metadata. |
| `POST /api/v1/incidents/{incident_id}/updates` | Authenticated (Any, incl. `CITIZEN`) | Let citizens/responders repeatedly post live ground truth (`ESCALATION`, `MEDICAL_NEEDED`, `ROAD_BLOCKED`, etc.). | Rate-limited `(user, incident)`; runs NLP extraction (`reconcile_with_structured`), stores `UNVERIFIED` log, triggers `BackgroundTasks` → `FieldIntelligenceService.recompute()`, prediction cache invalidation, & escalation threshold check. **Never mutates official `Incident` columns directly.** |
| `GET /api/v1/incidents/{incident_id}/intelligence` | Public | Read derived `FieldIntelligence` snapshot for an incident. | Returns confidence, counts, weighted `advisory_severity`, `blocked_roads`, `requested_vehicles`, hazards, and active `PENDING` escalation count (`field_intelligence`). |
| `POST /api/v1/incidents/{incident_id}/updates/{update_id}/verify` | `ADMIN \| COMMANDER` | Human-in-the-loop verification/rejection of a field report. | Sets `VERIFIED` (`weight=1.0`) or `REJECTED` (`weight=0.0`), recomputes `FieldIntelligence`, invalidates prediction cache, triggers debounced (`15s`) AI IAP refresh, and broadcasts WS update. |
| `GET /api/v1/incidents/{incident_id}/escalations` | `ADMIN \| COMMANDER \| DISPATCHER` | View pending/resolved AI escalation proposals triggered by live feedback bursts. | Queries `escalation_proposals` sorted newest-first. |
| `POST /api/v1/incidents/{incident_id}/escalations/{proposal_id}/resolve` | `ADMIN \| COMMANDER` | Official HITL decision to accept or dismiss a proposed severity/casualty upgrade. | If `APPROVE`, applies proposed severity/people updates to `Incident`, clears cache, runs debounced IAP regen, and broadcasts `ESCALATION_RESOLVED` + `INCIDENT_UPDATED`. |

---

## 4. Legacy Disasters & Hazard-Aware Route Aliases (11 Endpoints)

Source: `backend/app/api/routes/disasters.py`. Kept for backward compatibility plus specialized hazard-aware detour routing.

| Method & Path | Auth / Role | Why It Exists | How It Works |
| :--- | :--- | :--- | :--- |
| `POST /api/v1/disasters` | Authenticated (Any) | Alias to report an incident. | Delegates to `IncidentService.report_incident`. |
| `GET /api/v1/disasters` | Public | Alias to list incidents (used by `Dashboard.jsx` & `AnalyticsDashboard.jsx`). | Queries active/all incidents with filters. |
| `GET /api/v1/disasters/{disaster_id}` | Public | Alias to get incident by ID. | Delegates to `IncidentService`. |
| `PUT /api/v1/disasters/{disaster_id}` | `ADMIN \| COMMANDER \| DISPATCHER` | Alias to update incident. | Delegates to `IncidentService.update_incident`. |
| `DELETE /api/v1/disasters/{disaster_id}` | `ADMIN \| COMMANDER` | Alias to delete incident. | Delegates to `IncidentService.delete_incident`. |
| `GET /api/v1/disasters/{disaster_id}/nearest-rescue-team` | Public | Alias for nearest available unit. | PostGIS distance query. |
| `GET /api/v1/disasters/{disaster_id}/recommended-rescue-teams` | Public | Alias for ranked dispatch candidates. | `SmartDispatchService`. |
| `GET /api/v1/disasters/{disaster_id}/nearby-hospitals` | Public | Alias for nearby operational hospitals. | PostGIS radius filter. |
| `GET /api/v1/disasters/{disaster_id}/nearby-shelters` | Public | Alias for nearby shelters. | PostGIS radius filter. |
| `GET /api/v1/disasters/{disaster_id}/report.pdf` | `ADMIN \| COMMANDER \| DISPATCHER` | Alias for ICS-201/204 PDF download. | Calls same `generate_incident_pdf`. |
| `GET /api/v1/disasters/{disaster_id}/route-to-rescue-team/{team_id}` | Authenticated (Any) | **Hazard-Aware Detour Routing** avoiding hazard zones & blocked roads. | Uses `OSRMService` + Shapely polygon/circle intersection (`app/routing/geometry.py`, `hazard_router.py`); attempts `1.5x` lateral `compute_detour_waypoint` if direct path intersects hazards (`clear \| rerouted \| no_safe_route \| unverified`). |

---

## 5. Assignments & Mission Control (8 Endpoints)

Source: `backend/app/api/routes/assignments.py` & `missions.py`.

| Method & Path | Auth / Role | Why It Exists | How It Works |
| :--- | :--- | :--- | :--- |
| `GET /api/v1/assignments` | Authenticated (Any) | List raw resource assignments. | Filtered query over `resource_assignments`. |
| `GET /api/v1/assignments/{assignment_id}` | Authenticated (Any) | Inspect single assignment. | Returns `ResourceAssignment` details + team + incident. |
| `POST /api/v1/assignments` | `ADMIN \| COMMANDER \| DISPATCHER` | Dispatch a rescue team safely without race conditions. | Uses PostgreSQL `SELECT ... FOR UPDATE` locks, blocks duplicate active dispatches (`409 Conflict`), computes OSRM route, updates team to `DISPATCHED` & incident to `RESPONDING`, broadcasts `MISSION_CREATED`. |
| `PUT /api/v1/assignments/{assignment_id}/status` | `ADMIN \| COMMANDER \| DISPATCHER \| RESPONDER` | Advance live mission state machine. | Enforces `ALLOWED_TRANSITIONS` (incl. `MEDEVAC` from `ARRIVED`/`ON_SCENE`/`OPERATIONAL`); frees team to `AVAILABLE` on `COMPLETED`/`CANCELLED`; **if final active mission completes, resolves `Incident` AND expires pending `ai_decisions`**; broadcasts `MISSION_UPDATED`. |
| `PUT /api/v1/assignments/{assignment_id}` | `ADMIN \| COMMANDER \| DISPATCHER \| RESPONDER` | Update ETA/notes/metadata on an assignment. | Partial update in `AssignmentService`. |
| `GET /api/v1/missions` | Public | Consolidated Mission Control board feed (`MissionControl.jsx`). | Joined load avoiding N+1 queries; includes unit, incident, route geometry, elapsed time, and timestamps. |
| `POST /api/v1/missions/{assignment_id}/sitrep` | `ADMIN \| COMMANDER \| DISPATCHER \| MEDIC \| RESPONDER` | Generate tactical Mission Situation Report (SITREP). | Delegates to `MissionOperationsAgent.generate_sitrep()` (live telemetry + anomaly check + verified/advisory Field Intelligence + `[Update #ID]` citations). |
| `POST /api/v1/missions/{assignment_id}/medevac` | `ADMIN \| COMMANDER \| DISPATCHER \| MEDIC \| RESPONDER` | Compute urgent patient evacuation route to best hospital. | Delegates to `MissionOperationsAgent.generate_medevac_recommendation()` scoring open beds, ICU availability, trauma level, & concurrent OSRM routes. |

---

## 6. Hospitals, Shelters & Rescue Fleet (`resources`, `hospitals` — 20 Endpoints)

Source: `backend/app/modules/hospital/router.py` & `backend/app/modules/resource/router.py`.

| Method & Path | Auth / Role | Why It Exists | How It Works |
| :--- | :--- | :--- | :--- |
| `GET /api/v1/hospitals` | Public | List emergency medical facilities & capacities. | Query `hospitals` table (`total_beds`, `available_beds`, `icu_capacity`, `available_icu`, `oxygen_available`, `blood_bank_available`, `trauma_level`). |
| `GET /api/v1/hospitals/{hospital_id}` | Authenticated (Any) | Single hospital record. | Primary key lookup. |
| `POST /api/v1/hospitals` | `ADMIN \| COMMANDER` | Onboard new hospital. | Validates capacity bounds & creates PostGIS `POINT`. |
| `PUT /api/v1/hospitals/{hospital_id}` | `ADMIN \| COMMANDER` | Edit hospital metadata/location. | Partial/full update. |
| `DELETE /api/v1/hospitals/{hospital_id}` | `ADMIN` | Decommission hospital record. | Hard delete. |
| `GET /api/v1/hospitals/{hospital_id}/capacity` | Authenticated (Any) | Quick telemetry check of beds & ICU. | Lightweight capacity projection. |
| `PATCH /api/v1/hospitals/{hospital_id}/capacity` | `ADMIN \| COMMANDER \| MEDIC` | Let field medics/commanders rapidly update open ER beds & ICU counts. | Validates `0 <= available <= total` and broadcasts resource update. |
| `GET /api/v1/resources/teams` | Public | List all mobile rescue units (`AMBULANCE`, `FIRE_TRUCK`, `RESCUE_VAN`, `HELICOPTER`, `BOAT`, `CRANE_TRUCK`, `HAZMAT_UNIT`, `COMMAND_VEHICLE`). | Query `rescue_teams`. |
| `GET /api/v1/resources/teams/{team_id}` | Public | Inspect single team. | Primary key lookup. |
| `POST /api/v1/resources/teams` | `ADMIN \| COMMANDER` | Register new rescue unit. | Creates `RescueTeam` with `members > 0` & PostGIS `POINT`. |
| `PUT /api/v1/resources/teams/{team_id}` | `ADMIN \| COMMANDER \| DISPATCHER` | Update unit status, GPS coordinates, or crew size. | Updates `RescueTeam` & broadcasts live fleet update. |
| `DELETE /api/v1/resources/teams/{team_id}` | `ADMIN` | Remove rescue unit. | Hard delete. |
| `GET /api/v1/resources/shelters` | Public | List relief shelters and occupancy. | Query `shelters` (`0 <= current_occupancy <= capacity`). |
| `GET /api/v1/resources/shelters/{shelter_id}` | Public | Inspect single shelter. | Primary key lookup. |
| `POST /api/v1/resources/shelters` | `ADMIN \| COMMANDER` | Register new relief shelter. | Creates `Shelter` + PostGIS `POINT`. |
| `PUT /api/v1/resources/shelters/{shelter_id}` | `ADMIN \| COMMANDER` | Update shelter occupancy or operational flag. | Enforces `current_occupancy <= capacity` in `ResourceService`. |
| `DELETE /api/v1/resources/shelters/{shelter_id}` | `ADMIN` | Remove shelter. | Hard delete. |
| `GET /api/v1/resources/assignments` | Public | Resource-scoped list of assignments. | Query `resource_assignments` (optionally filtered by `incident_id`). |
| `POST /api/v1/resources/assignments` | `ADMIN \| COMMANDER \| DISPATCHER` | Dispatch team (resource module path). | Calls same transaction-safe dispatch flow. |
| `PUT /api/v1/resources/assignments/{assignment_id}` | `ADMIN \| COMMANDER \| DISPATCHER \| RESPONDER` | Update assignment status (resource module path). | Calls `AssignmentService.update_assignment_status`. |

---

## 7. Scenario Studio (12 Endpoints)

Source: `backend/app/modules/scenario/router.py`.

| Method & Path | Auth / Role | Why It Exists | How It Works |
| :--- | :--- | :--- | :--- |
| `GET /api/v1/scenarios/presets` | Public | Populate quick-start templates in Scenario Studio. | Returns 3 built-in templates (`Major Urban Earthquake M7.2`, `Monsoon Flash Flood`, `Industrial Chemical Fire`). |
| `POST /api/v1/scenarios/validate` | Optional Auth | Check parameter sanity before saving/running. | `ScenarioValidator` checks coordinates, duration `5..1440m`, speed `0.1..50.0x`, density, capacity. |
| `POST /api/v1/scenarios/preview` | Optional Auth | Live debounced risk score while dragging UI sliders. | `BaselineRiskScorer` outputs score (`5..99`), low/high casualties, bed/shelter demand, & coverage ratio. |
| `POST /api/v1/scenarios` | `ADMIN \| COMMANDER \| DISPATCHER` | Save custom scenario blueprint. | Normalizes density (`DENSE -> VERY_HIGH`) and persists `Scenario` row. |
| `GET /api/v1/scenarios` | Optional Auth | Browse/search Scenario Library. | Paginated filtered query over saved scenarios. |
| `GET /api/v1/scenarios/{scenario_id}` | Optional Auth | Load scenario configuration into Designer. | Primary key fetch. |
| `PATCH /api/v1/scenarios/{scenario_id}` | `ADMIN \| COMMANDER \| DISPATCHER` | Update existing blueprint. | Partial field update. |
| `DELETE /api/v1/scenarios/{scenario_id}` | `ADMIN \| COMMANDER` | Soft-archive unused scenario. | Marks scenario archived. |
| `POST /api/v1/scenarios/{scenario_id}/clone` | `ADMIN \| COMMANDER \| DISPATCHER` | Duplicate scenario for A/B comparison. | Deep copies scenario parameters under new record. |
| `POST /api/v1/scenarios/{scenario_id}/launch` | `ADMIN \| COMMANDER \| DISPATCHER` | Start live crisis simulation inside Digital Twin. | Creates `ScenarioRun` + initial snapshot, pushes weather & disaster into `DigitalTwinEngine`, sets `is_running=True`, emits `SCENARIO_LAUNCHED`. |
| `GET /api/v1/scenarios/{scenario_id}/runs` | Optional Auth | Inspect historical launches of a scenario. | Lists `ScenarioRun` rows. |
| `GET /api/v1/scenarios/{scenario_id}/snapshot` | Optional Auth | View exact city state captured at scenario start. | Returns persisted JSON initial snapshot. |

---

## 8. Digital Twin City Simulation & Time-Travel Replay (14 Endpoints)

Source: `backend/app/modules/simulation/router.py`, `engine.py`, `replay.py`, `what_if.py`.

| Method & Path | Auth / Role | Why It Exists | How It Works |
| :--- | :--- | :--- | :--- |
| `POST /api/v1/simulation/action` | `ADMIN \| COMMANDER \| DISPATCHER` | Control twin execution (`START`, `STOP`, `STEP`/`TICK`, `RESET`). | Invokes singleton `DigitalTwinEngine`, emits `SIMULATION_TICK_DELTA` on WebSocket, and invalidates prediction cache. |
| `PUT /api/v1/simulation/config` | `ADMIN \| COMMANDER` | Tune global twin dynamics (weather preset, traffic multiplier, panic factor). | Updates live `DigitalTwinEngine` runtime parameters. |
| `POST /api/v1/simulation/spawn-incident` | `ADMIN \| COMMANDER \| DISPATCHER` | Inject disaster straight into both DB + Digital Twin map. | Creates `Incident` and registers active hazard inside `DigitalTwinEngine.force_add_disaster()`. |
| `GET /api/v1/simulation/state` | Public / Optional | Read current tick count, weather, road congestion, and running flag. | Reads singleton `DigitalTwinEngine` metadata. |
| `GET /api/v1/simulation/snapshot` | Public / Optional | Full current city snapshot (citizens, buildings, roads, disasters). | Serializes current tick state from `DigitalTwinEngine`. |
| `GET /api/v1/simulation/events` | Public / Optional | Recent simulation telemetry events. | Returns ring buffer event entries generated per tick. |
| `GET /api/v1/simulation/citizens` | Public / Optional | Inspect paginated status of the **150 modeled citizen agents**. | Slices `citizens` (`SAFE`, `ENDANGERED`, `EVACUATING`, `INJURED`, `RESCUED`, `DECEASED`). |
| `GET /api/v1/simulation/buildings` | Public / Optional | Inspect damage/status of the **7 modeled city buildings**. | Returns building inventory & structural states. |
| `POST /api/v1/simulation/what-if/compare` | `ADMIN \| COMMANDER \| DISPATCHER` | Test counterfactual evacuation/shelter policies without touching live twin. | `WhatIfEngine` deep-copies current twin state and runs two seeded trajectories (`BASELINE` vs intervention) comparing casualties & evacuations. |
| `GET /api/v1/simulation/replay/history` | `ADMIN \| COMMANDER` | Populate Time-Travel Flight Recorder scrubber timeline. | Lists ticks currently stored in `SimulationReplayManager` (`deque(maxlen=200)`). |
| `GET /api/v1/simulation/replay/tick/{target_tick}` | `ADMIN \| COMMANDER` | Seek backwards to inspect city state at any historical tick. | Looks up snapshot in ring buffer (`404` if evicted). |
| `POST /api/v1/simulation/replay/checkpoint` | `ADMIN \| COMMANDER` | Bookmark a critical simulation tick. | Saves named checkpoint snapshot. |
| `GET /api/v1/simulation/replay/checkpoints` | `ADMIN \| COMMANDER` | List bookmarked replay checkpoints. | Returns checkpoint metadata list. |
| `GET /api/v1/simulation/replay/stats` | `ADMIN \| COMMANDER` | Monitor replay ring buffer memory footprint. | Reports count, max capacity (`200`), and approx memory usage. |

---

## 9. Predictive AI, XGBoost/TreeSHAP, PyTorch LSTM & Commander RAG (17 Canonical + 14 Aliases)

Source: `backend/app/modules/prediction/router.py` (`+14` legacy `/api/v1/prediction/predictions/*` mirror aliases) & `backend/app/modules/ml_intelligence/router.py`.

| Method & Path | Auth / Role | Why It Exists | How It Works |
| :--- | :--- | :--- | :--- |
| `GET /api/v1/predictions/dashboard` | Optional Auth | Unified `+5m/+15m/+30m/+60m` Predictive AI console. | Fuses DB active incidents + **derived `FieldIntelligence` advisory proxy** + `DigitalTwinEngine` weather/roads + PyTorch LSTM ratios + `shap.TreeExplainer` margins; cached 5s (`?refresh=true` bypasses); strips sensitive hospital/shortage telemetry when unauthenticated. |
| `GET /api/v1/predictions/casualties` | Optional Auth | Standalone casualty & patient surge curves. | `TimeHorizonForecaster.forecast_casualties()` blended with LSTM & field-report proxy. |
| `GET /api/v1/predictions/hospitals` | Authenticated (Any) | Project ER bed & ICU saturation windows (`NORMAL..OVERLOAD`). | Simulates net admission rate against open operational beds/ICU (`expected_overload_minutes`). |
| `GET /api/v1/predictions/resources` | Authenticated (Any) | Forecast fleet demand & vehicle shortages across horizons. | Normalizes `BOAT -> RESCUE_BOAT`, factors congestion & active incidents vs fleet availability. |
| `GET /api/v1/predictions/disaster-risk` | Optional Auth | Epicenter-level spatial risk + per-incident TreeSHAP explanation. | Runs XGBoost + TreeSHAP + `field_report_contributions` per active disaster. |
| `GET /api/v1/predictions/fire-spread` | Optional Auth | Concentric hazard spread circles & downwind wind vectors. | Wind downwind projection `(wind_from + 180) % 360`, spread rate & radius zones. |
| `GET /api/v1/predictions/flood-risk` | Optional Auth | Flood inundation & arterial road closure risk forecast. | Rainfall + terrain/road blockage projection. |
| `GET /api/v1/predictions/history` | Optional Auth | Audit trail of past prediction runs. | Queries saved `PredictionRecord` rows. |
| `POST /api/v1/predictions/history/{record_id}/outcome` | `ADMIN \| COMMANDER` | Calibration feedback comparing predicted vs actual casualties/radius. | Records observed ground truth for error tracking (`MAE`/`RMSE`). |
| `POST /api/v1/predictions/spread` | Authenticated (Any) | On-demand single-scenario spread radius + TreeSHAP prediction. | Physics spread formula + `DisasterSeverityModel` (`XGBoost` + `TreeSHAP`). |
| `POST /api/v1/predictions/optimize` | `ADMIN \| COMMANDER` | Direct predictive resource allocation solver call. | Wraps global optimization over forecast demand. |
| `POST /api/v1/predictions/recommend` | `ADMIN \| COMMANDER \| DISPATCHER` | Next-best-action recommendation (`rule` default, optional toy `ppo`). | Uses `RuleBasedDispatchPolicy` by default (opt-in guarded `PPO` in `DisasterResponseGymEnv`). |
| `POST /api/v1/predictions/explain` | Authenticated (Any) | Convert Shapley feature contributions into commander-readable narrative. | Ollama (`llama3.2:3b`) with deterministic attribution narrative fallback. |
| `POST /api/v1/predictions/legacy/spread` | Authenticated (Any) | Backward-compatible spread schema endpoint. | Legacy wrapper around spread physics model. |
| `POST /api/v1/ml/severity/predict` | Authenticated (Any) | Direct **XGBoost 4-class severity** (`LOW/MEDIUM/HIGH/CRITICAL`) + optional TreeSHAP (`?explain=true`). | Scores the 7 numeric/encoded features (`casualties, critical_patients, radius, wind, rain, type, priority`). |
| `POST /api/v1/ml/forecast/series` | Authenticated (Any) | Direct **PyTorch 2-layer `nn.LSTM`** multi-horizon sequence projection. | Runs `lstm_forecaster_weights.pt` (analytic decay fallback if missing). |
| `POST /api/v1/assistant/query` | `ADMIN \| COMMANDER \| DISPATCHER` | **Commander Tactical RAG Assistant** answering doctrine questions. | Vector/BoW cosine retrieval over 5 indexed FEMA/ICS SOPs + Ollama synthesis (`commander_rag.py`). |

---

## 10. AI Tactical Decision Engine, NLP & Vision Triage (13 Endpoints)

Source: `backend/app/modules/ai/router.py`, `service.py`, `repository.py`, `decision_engine/`, `nlp/`, `vision/`.

| Method & Path | Auth / Role | Why It Exists | How It Works |
| :--- | :--- | :--- | :--- |
| `POST /api/v1/ai/decisions/generate` | `ADMIN \| COMMANDER \| DISPATCHER` | Solve multi-incident global dispatch & create HITL proposals. | `StateAggregator` (active incidents + **`FieldIntelligence` snapshots**) → `CandidateGenerator` (blocked-road ETA/distance detour penalty except `HELICOPTER`) → `ConstraintEngine` (available, vehicle compatibility, hospital beds/ICU, `>=15%` fuel/battery) → `ScoringEngine` (+requested vehicle bonus, +escalation urgency) → `scipy.optimize.linear_sum_assignment` (`OPTIMIZED`, `ML_ASSISTED`, `HEURISTIC`, `BASELINE`). Saves rows as **`REVIEW_REQUIRED`**. |
| `GET /api/v1/ai/decisions` | Authenticated (Any) | Populate AI Tactical Decision Review panel. | Lists `ai_decisions`; **automatically excludes stale `REVIEW_REQUIRED` rows whose linked `Incident` is `RESOLVED`, `COMPLETED`, or `CANCELLED`**. |
| `GET /api/v1/ai/decisions/{decision_id}` | Authenticated (Any) | Inspect one recommendation by numeric ID or UUID. | Fetches `AIDecision` + candidates + events + incident context. |
| `POST /api/v1/ai/decisions/{decision_id}/approve` | `ADMIN \| COMMANDER` | Commander approves AI recommendation (optionally `auto_execute: true`). | Transitions to `APPROVED`, logs audit event; if `auto_execute=True`, immediately dispatches via `execute_decision`. |
| `POST /api/v1/ai/decisions/{decision_id}/reject` | `ADMIN \| COMMANDER` | Commander rejects flawed/unwanted recommendation. | Transitions to `REJECTED` with reason + `AIDecisionFeedback` for audit/RL logging. |
| `POST /api/v1/ai/decisions/{decision_id}/modify` | `ADMIN \| COMMANDER` | Adjust assigned unit, hospital, or notes prior to approval. | Transitions to `MODIFIED` and updates target parameters. |
| `POST /api/v1/ai/decisions/{decision_id}/execute` | `ADMIN \| COMMANDER \| DISPATCHER` | Dispatch mission into live operations from an `APPROVED`/`MODIFIED` decision. | Uses nested DB savepoint (`db.begin_nested()`), calls `AssignmentService.create_assignment()`, marks `EXECUTED`, broadcasts `AI_DECISION_EXECUTED` + `MISSION_CREATED` (never silently creates duplicates). |
| `GET /api/v1/ai/decisions/{decision_id}/explanation` | Authenticated (Any) | Render **Narrative Summary** & feature weights in Decision Review UI. | Returns structured rationale + Ollama LLM briefing (deterministic template fallback). |
| `POST /api/v1/ai/decisions/benchmark` | `ADMIN \| COMMANDER` | Compare `BASELINE` vs `HEURISTIC` vs `OPTIMIZED` vs `ML_ASSISTED` side by side. | Runs all policies over synthetic/current state without dispatching live teams. |
| `POST /api/v1/ai/decisions/what-if` | `ADMIN \| COMMANDER` | Stress-test decision solver with simulated road closures, disabled hospitals, or storm weather. | Applies ephemeral overrides in memory and solves counterfactual allocation. |
| `POST /api/v1/ai/decisions/{decision_id}/feedback` | `ADMIN \| COMMANDER \| DISPATCHER` | Capture post-mission outcome accuracy & commander rating. | Stores `AIDecisionFeedback` record for policy evaluation. |
| `POST /api/v1/ai/nlp/triage` | Authenticated (Any) | Classify unstructured citizen SMS/social text into severity & entities. | TF-IDF + LogisticRegression (9 classes) + Regex/Ollama NER (`blocked_roads`, `requested_vehicles`, hazards, counts). |
| `POST /api/v1/ai/vision/triage` | Authenticated (Any) | Analyze uploaded drone/CCTV emergency image. | Torchvision `ssdlite320_mobilenet_v3_large` object detection (`person`, `car`, `truck`, `boat`) + explicit RGB heuristic scene hazard indicator. |

---

## 11. AI Domain Agents & Multi-Agent Blackboard (9 Endpoints)

Source: `backend/app/modules/ai/agents/router.py`, `incident_agent.py`, `mission_agent.py`, `scenario_agent.py`, `blackboard.py`, `prompt_safety.py`.

| Method & Path | Auth / Role | Why It Exists | How It Works |
| :--- | :--- | :--- | :--- |
| `POST /api/v1/agents/incident/{incident_id}/iap` | Authenticated (Any) | Generate Incident Action Plan (IAP) for an incident. | Reads official `Incident`, `FieldIntelligence`, and prompt-sanitized `<<<BEGIN_FIELD_REPORTS_DATA>>>` updates (citing `[Update #ID]`); emits tactical directives via Ollama/template. |
| `POST /api/v1/agents/incident/{incident_id}/hazard-envelope` | Authenticated (Any) | Calculate multi-horizon spatial propagation envelopes (`+15m`, `+30m`, `+60m`). | Computes concentric risk geometry using disaster physics & Digital Twin wind. |
| `POST /api/v1/agents/mission/{assignment_id}/sitrep` | Authenticated (Any) | Generate autonomous tactical Mission SITREP. | Audits ETA slippage, crew size, medical mismatch, plus prompt-isolated `FieldIntelligence` updates with `[Update #ID]` tags. |
| `POST /api/v1/agents/mission/{assignment_id}/medevac` | Authenticated (Any) | Recommend fastest operational hospital & route for injured casualties. | Concurrent OSRM routing + ICU/bed/trauma scoring. |
| `GET /api/v1/agents/mission/monitor-all` | Authenticated (Any) | Surveillance sweep over all active missions flagging anomalies. | Batch check across active `ResourceAssignment` rows (ETA slippage, medical mismatch, light crew). |
| `POST /api/v1/agents/scenario/generate` | Authenticated (Any) | Convert plain-English description into full Scenario Studio blueprint. | Keyword/heuristic NLP parser (+ optional Ollama refinement) outputs `ScenarioCreateRequest` JSON. |
| `POST /api/v1/agents/scenario/stress-test` | Authenticated (Any) | Simulate 60-min ICU saturation, fleet exhaustion, & preparedness score for a draft scenario. | Runs deterministic capacity-vs-surge curve solver (`ScenarioArchitectAgent`). |
| `POST /api/v1/agents/blackboard/{incident_id}/run` | `ADMIN \| COMMANDER \| DISPATCHER` | Multi-Agent Hearsay-II deliberation round for complex incidents. | Runs **`FieldIntelligenceFeed` → `DispatcherAgent` → `MedicalAgent` → `GeospatialAgent` → `CommanderAgent`** sequentially on `blackboard_messages`, outputting 1 unexecuted `REVIEW_REQUIRED` `AIDecision` (`MULTI_AGENT_BLACKBOARD`). |
| `GET /api/v1/agents/blackboard/{incident_id}/messages` | `ADMIN \| COMMANDER \| DISPATCHER` | View all Blackboard messages in `BlackboardModal.jsx`. | Returns persistent `BlackboardMessage` trace including `[FieldIntelligence]` briefings. |

---

## 12. Analytics, External Feeds, Notifications & Audit (19 Endpoints)

| Method & Path | Auth / Role | Why It Exists | How It Works |
| :--- | :--- | :--- | :--- |
| `GET /api/v1/analytics/dashboard` | Authenticated (Any) | Command KPI header metrics (`AnalyticsDashboard.jsx`). | Aggregates active/critical incidents, open hospitals, shelter seats, & fleet availability. |
| `GET /api/v1/analytics/incidents/by-type` | Authenticated (Any) | Incident breakdown pie/bar charts by `disaster_type`. | SQL `GROUP BY disaster_type`. |
| `GET /api/v1/analytics/incidents/by-severity` | Authenticated (Any) | Breakdown by `LOW/MEDIUM/HIGH/CRITICAL`. | SQL `GROUP BY severity`. |
| `GET /api/v1/analytics/incidents/by-status` | Authenticated (Any) | Breakdown by `ACTIVE/RESPONDING/.../RESOLVED`. | SQL `GROUP BY status`. |
| `GET /api/v1/analytics/resources/utilization` | `ADMIN \| COMMANDER \| DISPATCHER` | Track team utilization %, shelter fill %, & last 10 assignments. | Cross-table SQL aggregation (`analytics/service.py`). |
| `GET /api/v1/analytics/audit/hospitals` | `ADMIN \| COMMANDER \| MEDIC` | Detailed readiness audit per hospital. | Bed/ICU %, O2, and blood-bank status per facility. |
| `GET /api/v1/analytics/reports` | `ADMIN \| COMMANDER` | List saved historical `AnalyticsReport` snapshots. | Paginated query. |
| `POST /api/v1/analytics/reports` | `ADMIN \| COMMANDER` | Compute & save new command KPI report snapshot. | Calculates avg response time across completed missions & system health score. |
| `GET /api/v1/analytics/reports/{report_id}` | `ADMIN \| COMMANDER` | View saved analytics report. | Primary key fetch. |
| `GET /api/v1/analytics/aar/incident/{incident_id}` | `ADMIN \| COMMANDER \| DISPATCHER` | **After-Action Review (AAR)** report + lessons learned. | Compiles unit durations, hospitals, casualties prevented (`0.85 * affected` if resolved), & efficiency (`50..100`). |
| `GET /api/v1/analytics/export/incidents/csv` | `ADMIN \| COMMANDER` | Export full incident dataset for Excel / BI tools. | Streaming CSV download (`incidents_export.csv`). |
| `GET /api/v1/feeds/sources` | Authenticated (Any) | Check configured external intelligence APIs. | Returns Open-Meteo weather, USGS Seismic GeoJSON, & News Wire NLP source configs (`external_feeds/`). |
| `GET /api/v1/feeds/alerts` | Authenticated (Any) | Poll live external hazards without auto-persisting. | Queries external feeds (graceful timeout/fallback if offline). |
| `POST /api/v1/feeds/sync` | Authenticated (Any) | Ingest external USGS/weather/news disasters into platform. | Deduplicates and creates new `Incident` rows + WS broadcast. |
| `GET /api/v1/notifications/alerts` | Authenticated (Any) | Fetch user's unread/read alerts (`Alerts` tray). | Queries `alerts` scoped to recipient/broadcast target. |
| `POST /api/v1/notifications/alerts` | `ADMIN` | Broadcast manual system-wide emergency alert. | Persists `Alert`, publishes to RabbitMQ (with circuit breaker) + WS `"alerts"`. |
| `POST /api/v1/notifications/alerts/mark-read` | Authenticated (Any) | Clear unread notification badges. | Bulk marks alert IDs as read. |
| `GET /api/v1/audit/logs` | `ADMIN \| COMMANDER` | Inspect compliance & governance action log. | Filtered query over tamper-evident `audit_logs` (`INCIDENT_REPORT_EXPORTED`, etc.). |
| `GET /api/v1/audit/verify` | `ADMIN` | Cryptographically prove audit log was never tampered with. | Re-computes canonical JSON + SHA-256 chain (`prev_hash -> entry_hash`) in 500-row chunks (`audit/service.py`). |
