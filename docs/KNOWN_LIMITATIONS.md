# AegisAI — Known Technical Limitations & Security Considerations

This document tracks intentional architectural trade-offs, residual security considerations, and production roadmap requirements for the AegisAI platform.

---

## 1. Authentication & Token Storage (F-25)

### Residual XSS Risk: Refresh Token in Browser Storage
In Phase 3, access tokens have been moved to **in-memory only storage** within JavaScript runtime memory (`authService.js`). Access tokens are never written to `localStorage` or `sessionStorage`. On page refresh, the single-page application transparently exchanges the persisted refresh token via `/api/v1/auth/refresh` to obtain a fresh in-memory access token.

However, the **refresh token** continues to be stored in browser `localStorage` (`aegis_refresh_token`).

#### Vulnerability Analysis:
- If an attacker successfully executes arbitrary JavaScript via a Cross-Site Scripting (XSS) vulnerability, they cannot read active in-memory access tokens directly from storage, but they could read `localStorage.getItem("aegis_refresh_token")` and exchange it for a valid access token.
- Refresh tokens are long-lived (typically 7 to 30 days) relative to short-lived access tokens (15 to 60 minutes).

#### Recommended Production Architecture:
1. **HttpOnly, Secure, SameSite Cookies**:
   - Store both refresh tokens and optionally session cookies in `HttpOnly; Secure; SameSite=Strict` cookies set directly by the FastAPI backend on `/auth/login` and `/auth/refresh`.
   - Because `HttpOnly` cookies are inaccessible to JavaScript (`document.cookie`), client-side XSS exploits cannot extract or exfiltrate the token.
2. **Anti-CSRF Mitigation**:
   - When using cookies for authentication, pair them with standard Double Submit Cookie or `X-CSRF-Token` headers to protect mutation endpoints (`POST`, `PUT`, `DELETE`, `PATCH`) from Cross-Site Request Forgery.
3. **Token Rotation & Revocation Family Lists**:
   - Issue a single-use refresh token that is invalidated upon each exchange, with automatic invalidation of the entire token family if a reused refresh token is detected in Redis.

---

## 2. Environment & Local Development Fallbacks

### PostGIS & SQLite Test Environment
- When running in local development or CI without PostgreSQL/PostGIS, backend unit tests run using an in-memory SQLite database (`sqlite:///:memory:`).
- SQLite does not natively support PostGIS spatial functions (`ST_DWithin`, `ST_Distance`, `ST_GeomFromText`). The backend provides mathematical Haversine and bounding-box fallbacks for spatial queries when PostGIS is unavailable.
- In production, PostgreSQL 15+ with PostGIS 3+ is mandatory.

### Real-Time Redis Pub/Sub Fallback
- In environments without an active Redis instance, the backend WebSocket manager and simulation engine operate using in-process Python memory queues and broadcast channels.
- In multi-worker production deployments (e.g. Gunicorn/Uvicorn with multiple workers), Redis is required for inter-worker message dissemination.

---

## 3. Machine Learning & Cryptographic Audit Boundaries (Phase 4)

### 3.1 Synthetic Training Data & Real-World Domain Shift
- All models (XGBoost severity classifier, PPO dispatch policy, NLP triage classifier, and PyTorch LSTM recurrent forecaster) were trained on synthetic or templated datasets.
- High accuracy on synthetic datasets reflects alignment with the generating parametric distributions. Real-world deployment requires retraining and fine-tuning against empirical emergency dispatch datasets (e.g. municipal 911/112 Computer-Aided Dispatch logs, NDRF mission records) with continuous data drift monitoring.
- **Empirical Sensitivity Verification:** Evaluating the PyTorch LSTM forecaster on a shifted synthetic generator (higher unmitigated spread and altered responder impact) increased MAE from 0.03328 to 0.36811 (**+1006.1% error increase**), proving high vulnerability to out-of-distribution dynamics.

### 3.2 Author-Written Holdout Sets vs. Independent Benchmarks
- The 108 holdout sentences used to evaluate the NLP triage classifier were authored by the developer to test informal phrasings, rather than sourced independently from external dispatch logs. They are labeled as **author-written holdout, not independent**.
- An external holdout template has been created at `data/nlp/user_holdout.csv` to collect 30–50 independent, unconstrained emergency reports for future objective validation.

### 3.3 Vision Triage: Heuristic Hazard Head
- Object detection is powered by a real, pre-trained `torchvision.models.detection.ssdlite320_mobilenet_v3_large` model outputting real bounding boxes for people, vehicles, and boats with CPU latency measurement (~153ms warm / ~202ms cold).
- However, disaster scene hazard classification (fire, flood, earthquake damage) is explicitly implemented as an RGB pixel-statistics heuristic baseline (`is_heuristic: True`, `method: "rgb_pixel_heuristic"`). True multi-label disaster visual triage requires training a dedicated deep classification backbone on verified disaster imagery.

### 3.4 PPO Dispatch: Toy Gymnasium Environment Mechanics
- The reinforcement learning agent was trained on a toy synthetic simulation environment (`DisasterResponseGymEnv`) with an 8-dimensional observation space and 5 discrete actions using an exploit-proof reward formulation (per-step delay penalty, zero reward for intermediate casualty reductions, and a $+50.0$ terminal mitigation bonus).
- In a 100-episode benchmark (randomized reset, seeds 1000..1099), PPO tied the "always action 4" baseline across all summary metrics ($43.37 \pm 3.58$ vs rule-based $43.20 \pm 3.46$, random $33.86 \pm 13.82$, const-0 $-561.26 \pm 58.17$), selecting Action 4 (`DISPATCH_MULTI_AGENCY_TASKFORCE`) on 100.0% of steps (212/212 steps).
- Because the toy synthetic environment enforces no resource scarcity (fleet reserves cannot be exhausted), the policy exhibits no state-dependent learning.
- For operational safety, the rule-based heuristic policy is the served default on `/predictions/recommend`, while PPO is strictly an opt-in experiment (`policy="ppo"`). Runtime safety guards intercept Action 0 when casualties exist and prevent Action 4 on trivial incidents ($\le 2$ casualties and 0 critical patients).

### 3.5 Cryptographic Audit Trail: Tamper-Evident vs. Tamper-Proof
- The SHA-256 hash-chained audit log implemented in migration 009 guarantees **tamper-evidence**: any unauthorized modification of committed row data or deletion of past records breaks the cryptographic hash pointer chain and is immediately detected by `GET /api/v1/audit/verify`.
- **Concurrency Serialization:** Tail records are protected via `SELECT ... FOR UPDATE` on PostgreSQL and file write-locking on SQLite. Verification queries use chunked ID streaming (`LIMIT 500`) to maintain $O(1)$ memory consumption.
- However, this mechanism is **tamper-evident, not tamper-proof** against an adversary with unrestricted raw database access who could drop and reconstruct the entire table from genesis. Absolute immutability requires pairing with external write-once-read-many (WORM) storage, cryptographic hardware security modules (HSM), or distributed ledger timestamping.

---

## 4. Phase 5 Feature Limits

### 4.1 Replay Timeline Scrubber & Flight Recorder (Feature 5.1)
- **Ring Buffer Memory Bound:** The backend Replay Manager bounds historical state snapshots in an in-process ring buffer (`collections.deque(maxlen=200)`). A complete serialized Digital Twin city state snapshot (`DigitalTwinCityState` with citizens, buildings, weather, traffic, and active incidents) measures 31,500 bytes (~30.76 KB) in JSON serialized footprint, bounding total serialized payload memory overhead to 6.01 MB for 200 snapshots. Deep Python object heap footprint measured via `tracemalloc` measures 29.43 MB total heap delta for 200 snapshots (~150.7 KB per in-memory snapshot accounting for Pydantic V2 model graph, validator caches, and child entity states). Because snapshots reside strictly in Python process RAM, restarting or stopping the backend process clears all unpersisted replay history and named checkpoints.
- **Eviction Window Degradation:** Once the digital twin simulation exceeds 200 ticks, older ticks are evicted continuously on a first-in-first-out (FIFO) basis. Requesting an evicted tick returns HTTP 404 (`No replay snapshot found for tick {target_tick}. Available tick range: [{min}, {max}]`). Extended after-action reviews spanning long incidents require either increasing `max_snapshots` (with proportional RAM overhead) or exporting snapshots to a cold time-series store.
- **Multi-Worker Isolation:** In multi-worker Uvicorn configurations, each worker maintains an isolated in-process ring buffer unless synchronized via Redis Pub/Sub or a shared cache. For local development, single-worker execution ensures consistent snapshot retrieval.
- **Client Heap Caching & LRU Bound:** The frontend `ReplayScrubberPanel` caches fetched snapshots in an in-memory JavaScript `SnapshotLRUCache` to eliminate redundant HTTP requests when scrubbing across already-inspected ticks. The cache is strictly bounded to 100 entries via a least-recently-used (LRU) eviction policy (`maxCacheEntries = 100`), capping browser heap memory consumption to ~3.0 MB regardless of scrubbing duration.

### 4.2 Dynamic Hazard-Aware Routing & Detour Corridors (Feature 5.2)
- **External Routing Dependency:** Turn-by-turn route coordinates and live road ETA rely on the public OSRM demonstration server (`router.project-osrm.org`), which is subject to network latency spikes and rate limiting. When OSRM fails or times out (5-second default timeout), the routing client falls back to road-factored Haversine distances ($\times 1.35$ Manhattan multiplier) with synthetic linear waypoints.
- **Buffer Geometry Approximation:** Active hazards are approximated using circular Euclidean buffers (`radius_meters`). Real atmospheric plume dispersions (toxic gases, wildfire ember cast) follow complex Gaussian plume or CFD smoke models; the circular buffer serves as a high-margin operational safety corridor rather than a micrometeorological simulation.

### 4.3 Incident Action Plan PDF Generation (Feature 5.3)
- **CPU Offloading & Sync Blocking:** Binary PDF export relies on ReportLab flowable generation. Because complex vector canvas rendering is CPU-bound, report generation is offloaded to worker threads via `fastapi.concurrency.run_in_threadpool` to prevent event-loop starvation.
- **Ephemeral Binary Stream:** PDF reports are streamed directly as binary attachment downloads (`application/pdf`) rather than persisted to disk or cloud object storage. While the report contains a deterministic SHA-256 integrity stamp, archival requires external storage integration.

### 4.4 Multi-Agent Blackboard Deliberation (Feature 5.4)
- **Single-Process Deliberation Substrate:** The multi-agent blackboard is an in-process, memory-coordinated state machine. Agent turns execute synchronously within a single request context, bounded to a maximum of 4 rounds to prevent infinite debate loops.
- **Ollama Generation Timeout:** When Ollama LLM integration is enabled, conversational synthesis introduces 1.5–4.5s latency per turn. If Ollama times out (default 10s), the system degrades to deterministic rule-based messages (`is_fallback: True`). Production MAS deployments require persistent agent event streams backed by Redis or RabbitMQ.

### 4.5 Offline Command Queue & Conflict Resolution (Feature 5.5)
- **Client IndexedDB Quota:** Offline field mutations are queued in browser IndexedDB. While IndexedDB easily supports hundreds of pending actions, browser storage clearing or private browsing mode will wipe un-synced operations.
- **Idempotency Window:** The backend `IdempotencyManager` scopes keys to `(user_id, method, path, body_hash)` with a 24-hour expiration window. Mutations replayed after 24 hours are treated as new requests rather than deduplicated replays.

