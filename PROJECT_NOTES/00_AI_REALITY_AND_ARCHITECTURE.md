# 00. AegisAI — AI Reality & Architecture Deep-Dive

## Kya Yeh Sach Hai Ki AI Yeh Sab Kar Raha Hai? (Honest Code-Verified Breakdown)

**Haan — lekin yeh koi single LLM chatbot ya fake UI nahi hai.** AegisAI ek **Hybrid Intelligence + Operations Research + Simulation Platform** hai jisme alag-alag kaam ke liye alag real algorithms aur models use kiye gaye hain (saath hi jahan synthetic training data ya heuristic fallback hai, use code aur docs mein explicitly declare kiya gaya hai):

| Subsystem | Real Algorithm / Library | Source File | Honest Scope / Data Source |
| :--- | :--- | :--- | :--- |
| **Tactical Dispatch Matching** | `scipy.optimize.linear_sum_assignment` (Jonker-Volgenant LSA) | `backend/app/modules/ai/decision_engine/optimizer.py` | Pure mathematical global bipartite matching over cost matrix; greedy fallback if SciPy fails |
| **Severity Classifier** | `xgboost.XGBClassifier` (4 classes: `LOW/MEDIUM/HIGH/CRITICAL`) | `backend/app/modules/ml_intelligence/severity_model.py` | Trained on 2,000 synthetic rule-scored samples (`disaster_severity_xgb.json`) across 7 features |
| **Explainable AI (XAI)** | `shap.TreeExplainer` (log-odds margin Shapley values) | `backend/app/modules/ml_intelligence/xai.py` | Exact mathematical TreeSHAP attributions over the 7 XGBoost features |
| **Time-Series Trajectory** | PyTorch 2-layer `nn.LSTM` (`weights_only=True`) + Analytic Math | `backend/app/modules/ml_intelligence/lstm_forecaster.py` & `prediction/forecaster.py` | LSTM trained on 10,000 synthetic trajectories; combined with exponential/mitigation math in Predictive Dashboard |
| **NLP Incident Triage** | Scikit-Learn `TfidfVectorizer` + `LogisticRegression` + Regex NER | `backend/app/modules/ai/nlp/classifier.py`, `extractor.py` | Trained on 2,880 synthetic Hinglish/typo-injected templates (`disaster_nlp_pipeline.joblib`) across 9 classes |
| **Drone / Aerial Vision** | Torchvision `ssdlite320_mobilenet_v3_large` (COCO weights) | `backend/app/modules/ai/vision/service.py` | Real object detection (`person`, `car`, `truck`, `boat`, etc.); scene hazard head is an explicit `rgb_pixel_heuristic` (`is_heuristic: True`) |
| **RL Policy Experiment** | Stable-Baselines3 `PPO` (`MlpPolicy`) in `DisasterResponseGymEnv` | `backend/app/modules/ml_intelligence/rl_env.py` | Toy synthetic 8D env; opt-in only (`policy="ppo"`) with safety guards; default `/predictions/recommend` uses `RuleBasedDispatchPolicy` |
| **Commander RAG Assistant** | `SentenceTransformer("all-MiniLM-L6-v2")` / BoW cosine + Ollama | `backend/app/modules/ml_intelligence/commander_rag.py` | Retrieves over 5 hardcoded FEMA/ICS SOPs (`SOP-FIRE-101` .. `SOP-HOSP-505`) |
| **Multi-Agent Blackboard** | 4-Agent Hearsay-II Pattern (`Dispatcher`, `Medical`, `Geospatial`, `Commander`) | `backend/app/modules/ai/agents/blackboard.py` | Deterministic optimization/heuristics persisted in `BlackboardMessage` table |
| **Narrative LLM Synthesis** | Ollama (`llama3.2:3b` via HTTP `/api/generate`) | `backend/app/modules/ai/providers/ollama_provider.py`, `agents/base.py`, `prediction/ai_client.py` | Optional local LLM with deterministic rule-based template fallback if Ollama is offline |
| **Hazard-Aware Routing** | OSRM HTTP API + Shapely 2.x geometric intersection & detours | `backend/app/routing/osrm.py`, `geometry.py` | Queries `OSRM_BASE_URL` with Haversine (`1.3x`) fallback; lateral `1.5x` detour around hazard circles/polygons & blocked roads |
| **City Digital Twin** | Agent-based discrete tick simulator (`DigitalTwinEngine`) | `backend/app/modules/simulation/engine.py` | Simulates **150 citizens**, **7 buildings**, **5 road segments**, random-walk weather (`CLEAR/RAIN/STORM/FOG`), and replay ring buffer (`maxlen=200`) |

---

## 🛠️ System Architecture Layers

1. **Client Layer (`frontend/src/`)**: React 19 + Vite 8, React-Leaflet canvas map (`DisasterMap.jsx`), left collapsible `Sidebar.jsx`, centralized `AuthContext.jsx` (in-memory access token + `localStorage` refresh token), `wsManager` WebSocket client (`/ws/v1/stream`), IndexedDB `offlineQueue.js`, and LRU replay snapshot cache.
2. **Gateway Layer (`backend/app/main.py`)**: FastAPI app mounting `/api/v1`, `/ws/v1/stream`, and `/metrics` (Prometheus), protected by `ErrorHandlerMiddleware`, SlowAPI rate limiting, CORS, and JWT `RequireRole`.
3. **Data & Messaging Layer**: PostgreSQL + PostGIS (`Geography(POINT, srid=4326)`, `ST_Distance`, `ST_DWithin`, with SQLite/Haversine fallbacks for tests/local dev), Redis (5s prediction cache, idempotency, rate limits, alert cooldowns with in-memory fallbacks), and RabbitMQ (`aio_pika` topic exchange `aegisai.events` with 30s failure circuit breaker).
