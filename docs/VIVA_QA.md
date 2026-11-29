# AegisAI — Viva Defense Technical Q&A (10 Tough Examiner Questions)

This document prepares the engineer for rigorous viva examination. Every answer provides the honest technical reality, the exact code references, and acknowledged architectural trade-offs.

---

### Q1: Why did you use OSRM instead of pgRouting for turn-by-turn road routing?
- **Honest Answer:** OSRM provides sub-millisecond contraction-hierarchy shortest path queries across massive road networks and returns complete GeoJSON polyline geometry out of the box without requiring expensive topology ingestion (`osm2pgrouting`) or complex edge-table graph construction in PostgreSQL. For turn-by-turn navigation with real-time route geometry rendering on Leaflet, OSRM is substantially faster and simpler to run locally.
- **Code Reference:** `backend/app/modules/routing/router.py` (lines 40–120), `backend/app/modules/routing/osrm_client.py`.
- **Known Limit:** The public demo OSRM endpoint (`router.project-osrm.org`) has strict rate limits and lacks dynamic road closures. When offline or rate-limited, AegisAI falls back to road-factored Haversine routing ($\times 1.35$ Manhattan detour multiplier) with synthetic straight-line corridors. A production deployment requires hosting an on-premise OSRM or Valhalla container with custom live traffic weighting.

---

### Q2: Why do backend automated tests run on SQLite rather than PostgreSQL + PostGIS?
- **Honest Answer:** Speed, developer ergonomics, and deterministic test isolation. In-memory SQLite executes the entire 324-test backend suite in **~95 seconds** with zero external dependencies, allowing developers and CI runners to test business logic, state machines, and API contracts without spinning up a PostgreSQL service.
- **Code Reference:** `backend/tests/conftest.py` (lines 17–50, 71–118) registers Python stub functions for spatial routines (`ST_Distance`, `ST_DWithin`, `ST_GeogFromText`).
- **Known Limit:** SQLite does not validate actual PostGIS R-tree spatial indexing, geography spheroidal distance calculations, or true polygon clipping. Real spatial correctness is verified through dedicated integration tests (`test_spatial_repository.py::test_real_postgis_raw_query`) and manual QA against the live PostgreSQL 17 + PostGIS 3.6 database.

---

### Q3: What happens if Ollama is unreachable or crashes during emergency decision review?
- **Honest Answer:** The platform degrades gracefully to a rule-based Explainable AI (XAI) heuristic. Decision generation is never blocked by LLM downtime. The system generates structured feature attributions (heuristic severity weights) and synthesizes a templated tactical briefing with risk alerts and next steps, clearly labeled in the UI as `HEURISTIC FALLBACK`.
- **Code Reference:** `backend/app/modules/ai/agents/blackboard.py` (lines 145–185), `backend/app/modules/ai/service.py` (lines 310–360), `frontend/src/components/AIDecisions/DecisionReviewPanel.jsx` (lines 630–645).
- **Known Limit:** The fallback narrative is generated from deterministic templates rather than generative natural language. It lacks conversational adaptability, though it guarantees zero hallucination risk during emergency command.

---

### Q4: What happens if Redis dies or is not running in the deployment environment?
- **Honest Answer:** AegisAI implements a multi-tier fallback:
  1. Rate limiting falls back to in-process memory storage (`rate_limiter_storage_fallback_to_memory` warning in logs).
  2. Cache misses fall through directly to PostgreSQL without crashing.
  3. Real-time WebSocket broadcasting operates using in-process Python memory channels (`ws_manager`).
- **Code Reference:** `backend/app/core/middleware/rate_limiter.py` (lines 20–45), `backend/app/core/websocket/manager.py` (lines 50–95).
- **Known Limit:** In a multi-process, multi-worker Uvicorn deployment across multiple servers, killing Redis breaks cross-worker WebSocket synchronization—a client connected to Worker 1 will not receive simulation events emitted by Worker 2. Redis is strictly required for horizontal clustering.

---

### Q5: How does your audit hash chain work, and does it make the database tamper-proof?
- **Honest Answer:** Every audit log record includes a cryptographic SHA-256 `entry_hash` computed over `prev_hash + timestamp + action + user_id + payload`. The chain begins at a hardcoded genesis hash (`"0" * 64`) and forms a directional hash pointer chain. Any alteration, reordering, or deletion of past rows breaks the hash pointer and is flagged by `GET /api/v1/audit/verify` in **3.183 ms**.
- **Code Reference:** `backend/app/modules/audit/service.py` (lines 65–140), `backend/app/modules/audit/models.py` (lines 15–50).
- **Known Limit:** It is **tamper-evident, NOT tamper-proof**. If an attacker gains raw superuser access to PostgreSQL (`postgres`), they could theoretically rewrite the entire table from genesis or drop the database. Absolute tamper-proofing requires off-site replication to WORM (Write Once Read Many) storage or external timestamp anchoring.

---

### Q6: What is the actual role of the PPO reinforcement learning model, and why isn't it the default?
- **Honest Answer:** The PPO model is an experimental research prototype trained on a synthetic, unconstrained Gymnasium simulation environment (`DisasterResponseGymEnv`). In our 100-episode empirical benchmark, because the toy environment lacked fleet exhaustion constraints, PPO learned a degenerate policy—selecting Action 4 (`DISPATCH_MULTI_AGENCY_TASKFORCE`) on 100% of steps ($43.37 \pm 3.58$ score). Because emergency dispatch cannot tolerate ungrounded RL behaviors, the served production default on `/predictions/recommend` is the deterministic rule-based heuristic optimizer (`scipy.optimize.linear_sum_assignment`).
- **Code Reference:** `backend/app/modules/ai/rl_policy.py` (lines 110–190), `docs/KNOWN_LIMITATIONS.md` (Section 3.4).
- **Known Limit:** PPO is strictly an opt-in experimental flag (`policy="ppo"`) wrapped with safety guards that prevent Action 0 when casualties exist and block Action 4 on trivial incidents.

---

### Q7: Why is your vision triage system described as a heuristic rather than deep learning?
- **Honest Answer:** While object detection is powered by a real, pre-trained `torchvision.models.detection.ssdlite320_mobilenet_v3_large` model that outputs real bounding boxes for victims, vehicles, and boats (~153 ms CPU latency), the *hazard classification* head (identifying fire, smoke, and flood) is an explicit RGB pixel-distribution heuristic (`rgb_pixel_heuristic`). It measures color channel histograms (e.g., high red/yellow intensity for fire, blue/grey saturation for floodwater) rather than deep convolutional feature representations.
- **Code Reference:** `backend/app/modules/ai/vision/service.py` (lines 80–140), `backend/tests/test_vision_triage.py`.
- **Known Limit:** RGB color heuristics are easily fooled by non-disaster objects (e.g., a bright yellow raincoat or red sunset). True disaster triage requires fine-tuning a multi-label classification backbone (e.g., EfficientNet or ResNet) on verified emergency disaster imagery.

---

### Q8: How does your offline synchronization resolve race conditions when multiple commanders dispatch the same team?
- **Honest Answer:** Offline mutations are queued in IndexedDB with a unique UUIDv4 `Idempotency-Key` header and scoped to `(user_id, method, path, body_hash)`. When network restores, mutations are replayed serially. The backend `IdempotencyManager` uses PostgreSQL row-level locks. If Commander A's dispatch arrives first, the team state transitions to `DISPATCHED`. When Commander B's replay arrives, the resource allocation validator checks team status, finds it non-`AVAILABLE`, rejects the dispatch with HTTP 409 Conflict, and discards the poison mutation from Commander B's queue without crashing the sync loop.
- **Code Reference:** `backend/app/modules/offline/idempotency.py` (lines 35–95), `frontend/src/services/offlineQueue.js` (lines 140–190).
- **Known Limit:** Offline field personnel cannot see actions taken by other units while offline. There is no automated distributed operational merge; the second conflicting dispatch is rejected and must be manually reassigned by the commander once reconnected.

---

### Q9: Why does the Replay Timeline Scrubber consume ~29 MB of RAM for only 200 snapshots?
- **Honest Answer:** Although the raw serialized JSON string for 200 Digital Twin snapshots is only **6.01 MB** (~30.76 KB per snapshot), deep Python in-memory objects carry substantial allocator overhead. Each snapshot in the `collections.deque(maxlen=200)` ring buffer contains a full Pydantic v2 `DigitalTwinCityState` graph: 150 `CitizenState` objects, 24 `BuildingState` objects, road segments, weather dictionaries, and validator caches. When measured via `tracemalloc`, the Python heap delta is **29.43 MB** (~150.7 KB per in-memory object graph).
- **Code Reference:** `backend/app/modules/simulation/replay.py` (lines 147–164), `docs/KNOWN_LIMITATIONS.md` (Section 4.1).
- **Known Limit:** If `max_snapshots` were increased to 2,000 to record hours of simulation, the backend process would consume ~300 MB of heap memory. For production long-term flight recording, snapshots must be offloaded to an append-only time-series database (e.g., TimescaleDB or ClickHouse).

---

### Q10: How do you prevent human commanders from approving illegal or nonsensical AI recommendations?
- **Honest Answer:** All AI recommendations pass through an explicit validation and constraint pipeline before ever being presented to the commander. The engine checks:
  1. Fleet availability (`status == 'AVAILABLE'`).
  2. Vehicle capability matching (e.g., an ambulance cannot fight a chemical blaze).
  3. Facility operational status and bed/ICU availability (`is_operational == True`, `available_beds > 0`).
  4. Detour corridor safety (cannot route through active hazard polygons).
  Even if an LLM or optimizer produces a faulty candidate, the hard constraint checker drops it. Furthermore, the decision state machine requires an explicit transition from `REVIEW_REQUIRED` ➔ `APPROVED` ➔ `EXECUTED`, audited by the cryptographic hash chain.
- **Code Reference:** `backend/app/modules/ai/decision_engine/constraints.py` (lines 40–140), `backend/app/modules/ai/service.py` (lines 180–240).
- **Known Limit:** If real-world conditions change between decision generation and human approval (e.g., a hospital runs out of beds during the 5 minutes the commander was reviewing), the execution handler re-validates constraints at the moment of dispatch. If constraints fail, the dispatch aborts with a state of `FAILED` and notifies the commander.
