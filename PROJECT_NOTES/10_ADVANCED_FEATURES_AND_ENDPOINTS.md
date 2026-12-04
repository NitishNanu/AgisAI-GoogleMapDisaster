# 10. Advanced Platform Systems & Complete Endpoint Map

Yeh document woh core subsystems aur endpoints cover karta hai jo alag sidebar tab ki bajaye modals, routing, background workers, aur security infrastructure mein operate karte hain.

---

## 1. Multi-Agent Hearsay-II Blackboard (`BlackboardModal.jsx`)
- **Source File**: `backend/app/modules/ai/agents/blackboard.py`
- **Endpoints**:
  - `POST /api/v1/agents/blackboard/{incident_id}/run` (`ADMIN|COMMANDER|DISPATCHER`)
  - `GET /api/v1/agents/blackboard/{incident_id}/messages` (`ADMIN|COMMANDER|DISPATCHER`)
- **How It Works**:
  5 coordinated steps sequential round mein `BlackboardMessage` table par likhte aur padhte hain:
  1. `FieldIntelligenceFeed`: Derived `FieldIntelligence` snapshot + prompt-sanitized verified/unverified updates (`<<<BEGIN_FIELD_REPORTS_DATA>>>`) post karta hai.
  2. `DispatcherAgent`: `1 x N` cost matrix + `scipy.optimize.linear_sum_assignment` (greedy fallback, factoring blocked roads & requested vehicles).
  3. `MedicalAgent`: Operational hospitals rank karta hai by distance, ICU, & bed utilization (`OPTIMAL` vs `CONSTRAINED`).
  4. `GeospatialAgent`: Wind direction + blocked roads (`DigitalTwinEngine` + `FieldIntelligence`) check karke 8 compass bearings mein `safe_ingress_corridor` chunta hai.
  5. `CommanderAgent`: Conflicts reconcile karke ek unexecuted `AIDecision` (`status = REVIEW_REQUIRED`, `policy_name = MULTI_AGENT_BLACKBOARD`) create karta hai.

## 2. Hazard-Aware Detour Routing (`app/routing/`)
- **Source Files**: `backend/app/routing/osrm.py`, `geometry.py`, `hazard_router.py`, `api/routes/disasters.py`
- **Endpoint**: `GET /api/v1/disasters/{disaster_id}/route-to-rescue-team/{team_id}`
- **Logic**: Shapely metric projections check polygon/circle/blocked-road intersections. Direct OSRM route unsafe hone par alternative routes try karta hai, warna lateral `1.5x` `compute_detour_waypoint` ke through reroute karta hai (`route_status`: `clear | rerouted | no_safe_route | unverified`).

## 3. ICS-201 / ICS-204 PDF Report Export
- **Source File**: `backend/app/modules/incident/pdf_report.py`
- **Endpoints**: `GET /api/v1/incidents/{id}/report.pdf` & `GET /api/v1/disasters/{id}/report.pdf` (`ADMIN|COMMANDER|DISPATCHER`)
- **Logic**: ReportLab se ICS-201 Situation Briefing, vector perimeter map sketch (`Drawing(540, 130)`), ICS-204 Assignment table, aur cryptographic SHA-256 audit footer generate karke binary PDF stream karta hai + `INCIDENT_REPORT_EXPORTED` audit entry log karta hai.

## 4. Cryptographic Audit Chain, Offline Idempotency & External Feeds
- **Tamper-Evident Audit (`backend/app/modules/audit/service.py`)**:
  - `GET /api/v1/audit/logs` (`ADMIN|COMMANDER`), `GET /api/v1/audit/verify` (`ADMIN`).
  - Canonical JSON + SHA-256 pointer chain (`prev_hash -> entry_hash`) serialized via PostgreSQL `SELECT ... FOR UPDATE`; 500-row chunked verification.
- **Scoped Offline Idempotency (`backend/app/core/cache/idempotency.py`, `frontend/src/services/offlineQueue.js`)**:
  - Scoped to `(user_id, method, path, body_hash)` with 24h TTL (`409` on payload mismatch, Redis + `OrderedDict(1000)` fallback).
  - Frontend `OfflineQueueManager` & `OfflineStatusBar.jsx` IndexedDB queue aur replay handle karte hain (`2xx` pop, `4xx` poison discard, `5xx`/network retry).
- **External Feeds & Notifications (`external_feeds/`, `notification/`)**:
  - `GET /feeds/sources`, `GET /feeds/alerts`, `POST /feeds/sync` (Open-Meteo weather, USGS Seismic geojson, News Wire NLP feed).
  - `POST|GET /notifications/alerts`, `POST .../mark-read`, plus `aio_pika` RabbitMQ consumer worker (`aegis_notifications_queue`).
- **ML & RAG Endpoints (`ml_intelligence/router.py`)**:
  - `POST /api/v1/ml/severity/predict` (`?explain=true` adds TreeSHAP), `POST /api/v1/ml/forecast/series` (PyTorch LSTM / analytic), `POST /api/v1/assistant/query` (Commander RAG over 5 SOPs).
- **PostgreSQL Reliability Guards (`backend/app/core/database/session.py`)**:
  - Har PostgreSQL connection par explicit timeouts enforce kiye gaye hain (`lock_timeout=5000ms`, `idle_in_transaction_session_timeout=30000ms`, `statement_timeout=20000ms`) taaki `idle in transaction` locks dashboards/mutations ko hang na karein.
- **Complete 169-Endpoint Catalog**: Sabhi HTTP aur WebSocket endpoints (Why, How, Role & Auth matrix) ke liye dekhein [`12_EVERY_ENDPOINT_REFERENCE.md`](./12_EVERY_ENDPOINT_REFERENCE.md).
