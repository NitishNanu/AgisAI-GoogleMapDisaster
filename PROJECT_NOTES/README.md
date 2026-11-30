# 🛡️ AegisAI — Complete System Notes & Architecture Reference

Yeh folder AegisAI emergency response platform ke har ek module, uske AI algorithms, aur platform ke navbar ke har section ki complete technical documentation provide karta hai.

---

## 📑 Table of Contents (Navbar Sections & Core Modules)

| # | File | Navbar Item | Key Technologies & Algorithms |
| :---: | :--- | :--- | :--- |
| **00** | [00_AI_REALITY_AND_ARCHITECTURE.md](./00_AI_REALITY_AND_ARCHITECTURE.md) | **Overview & Reality Check** | **Kya sach mein AI kar raha hai?** Full Tech Stack, Hybrid AI, Math vs ML vs LLM |
| **01** | [01_INCIDENTS.md](./01_INCIDENTS.md) | **🚨 Incidents** | PostGIS Geolocation, Scikit-Learn NLP Classification, Hazard Radius Envelopes |
| **02** | [02_MISSIONS.md](./02_MISSIONS.md) | **📡 Missions** | Mission Lifecycle State Machine, `MissionOperationsAgent`, Medevac Scoring |
| **03** | [03_AI_DECISIONS.md](./03_AI_DECISIONS.md) | **🧠 AI Decisions** | SciPy Linear Sum Assignment (Hungarian Algorithm), Decision Policies, HITL Approval |
| **04** | [04_SCENARIO_STUDIO.md](./04_SCENARIO_STUDIO.md) | **🛠️ Scenario Studio** | Multi-hazard blueprinting, `ScenarioArchitectAgent`, City Infrastructure Stress Testing |
| **05** | [05_DIGITAL_TWIN.md](./05_DIGITAL_TWIN.md) | **🌐 Digital Twin** | Agent-based 150+ citizens simulation, Panic contagion, Dynamic weather & road graphs |
| **06** | [06_PREDICTIVE_AI.md](./06_PREDICTIVE_AI.md) | **🔮 Predictive AI** | Multi-Horizon forecasting (+5m to +60m), XGBoost severity model, TreeSHAP XAI |
| **07** | [07_ANALYTICS.md](./07_ANALYTICS.md) | **📊 Analytics** | Response time KPIs (MTTD, MTTA), Automated After-Action Review (AAR) reports |
| **08** | [08_RESOURCES.md](./08_RESOURCES.md) | **🏥 Resources** | Hospital ICU & bed telemetry, Shelter capacity, Rescue Fleet registry & equipment |
| **09** | [09_SETTINGS_AND_QUICK_ACTIONS.md](./09_SETTINGS_AND_QUICK_ACTIONS.md) | **⚙️ Settings & Actions** | RBAC Clearances, Spawn Incident, What-If counterfactual analysis, Scenario Library |

---

## 💡 Quick Summary for Reviewers & Judges

1. **Not a simple chatbot wrapper**: AegisAI connects real geospatial databases (PostgreSQL/PostGIS), road routing engines (OSRM), mathematical combinatorics (SciPy), machine learning models (XGBoost + SHAP), and multi-agent coordination.
2. **Transparent Decision Making**: No black-box guesses. Every tactical decision has exact confidence scores, mathematical attributions, and requires human commander authorization.
3. **Dual Simulation + Live Mode**: Can run pure synthetic city-wide disaster scenarios for training, or connect to real live feeds for active emergency operations.
