# 🛡️ AegisAI — Code-Verified Technical Notes Index

Yeh folder AegisAI platform ke har subsystem, uske exact source files, real algorithms vs synthetic models, aur React sidebar navigation ke har module ki verified technical documentation contain karta hai.

---

## 📑 Table of Contents

| # | File | Sidebar Tab / Scope | Exact Core Implementation |
| :---: | :--- | :--- | :--- |
| **00** | [00_AI_REALITY_AND_ARCHITECTURE.md](./00_AI_REALITY_AND_ARCHITECTURE.md) | **AI Reality & Architecture** | Hybrid AI truth table (SciPy LSA, XGBoost, TreeSHAP, LSTM, TF-IDF NLP, MobileNetV3, PPO, Ollama) |
| **01** | [01_INCIDENTS.md](./01_INCIDENTS.md) | **🚨 Incidents** | PostGIS points, NLP auto-discovery (9 classes), Smart Dispatch scoring, IAP/Blackboard/PDF actions |
| **02** | [02_MISSIONS.md](./02_MISSIONS.md) | **📡 Missions** | `AssignmentService` state machine + `FOR UPDATE` locks, `MissionOperationsAgent`, Medevac routing |
| **03** | [03_AI_DECISIONS.md](./03_AI_DECISIONS.md) | **🧠 AI Decisions** | Global bipartite matching (`scipy.optimize`), hard constraints, 4 policies, HITL approve/reject/execute |
| **04** | [04_SCENARIO_STUDIO.md](./04_SCENARIO_STUDIO.md) | **🛠️ Scenario Studio** | 3 presets, `BaselineRiskScorer`, `ScenarioArchitectAgent` prompt generator & stress test, launch |
| **05** | [05_DIGITAL_TWIN.md](./05_DIGITAL_TWIN.md) | **🌐 Digital Twin** | 150 citizens, 7 buildings, 5 roads, Shapely road blockages, `SIMULATION_TICK_DELTA`, Replay ring buffer |
| **06** | [06_PREDICTIVE_AI.md](./06_PREDICTIVE_AI.md) | **🔮 Predictive AI** | Dynamic `+5m..+60m` engine fused with Digital Twin + PyTorch LSTM, TreeSHAP XAI, RBAC telemetry |
| **07** | [07_ANALYTICS.md](./07_ANALYTICS.md) | **📊 Analytics** | Operational KPIs, incident breakdowns, resource utilization, hospital audit, AAR modal, CSV export |
| **08** | [08_RESOURCES.md](./08_RESOURCES.md) | **🏥 Resources** | Hospitals (beds/ICU/O2/blood), Shelters (`current_occupancy <= capacity`), Rescue Fleet registry |
| **09** | [09_SETTINGS_AND_QUICK_ACTIONS.md](./09_SETTINGS_AND_QUICK_ACTIONS.md) | **⚙️ Settings & Quick Actions** | Connection/role telemetry, F-25 JWT memory auth, Spawn Incident, What-If Simulator, Scenario Library |
| **10** | [10_ADVANCED_FEATURES_AND_ENDPOINTS.md](./10_ADVANCED_FEATURES_AND_ENDPOINTS.md) | **Core Infrastructure & Modals** | 4-Agent Blackboard, Hazard-Aware Routing, ICS PDF export, SHA-256 Audit Chain, Offline Idempotency, Feeds |

---

## 💡 Quick Verification Notes

1. **Dual-Engine Design**: Simple single-incident dispatch uses weighted scoring (`SmartDispatchService`), while global multi-incident dispatch uses `scipy.optimize.linear_sum_assignment` (`DecisionEngine`).
2. **Honest Synthetic Bounds**: XGBoost severity, PyTorch LSTM trajectories, TF-IDF NLP corpus, and toy PPO RL were trained on synthetic/templated data and include explicit runtime fallbacks (`KNOWN_LIMITATIONS.md`, `ML_REPORT.md`).
3. **Graceful Local Fallbacks**: Backend supports PostGIS -> SQLite/Haversine, Redis -> in-memory `OrderedDict`/cooldowns, RabbitMQ -> 30s circuit-breaker skip, OSRM -> Haversine `1.3x`, and Ollama -> deterministic templates.
