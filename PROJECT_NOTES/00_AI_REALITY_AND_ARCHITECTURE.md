# 00. AegisAI — AI Reality & Architecture Deep-Dive

## Kya Yeh Sach Hai Ki AI Yeh Sab Kar Raha Hai? (The Real Truth)

**Seedha aur Sach Jawab:**
**HAAN, bilkul sach hai — lekin yeh koi simple "ChatGPT wrapper" ya fake UI nahi hai.** 
AegisAI ek **Production-Grade Hybrid AI & Mathematical Operations Platform** hai jo alag-alag AI aur Operations Research domains ko integrate karta hai:

1. **Supervised Machine Learning (XGBoost)** &rarr; Disaster severity & damage risk prediction.
2. **Explainable AI (TreeSHAP / Shapley Values)** &rarr; Mathematical attribution of risk factors.
3. **Operations Research & Combinatorial Optimization (`scipy.optimize`)** &rarr; Multi-incident, multi-resource bipartite matching.
4. **Natural Language Processing (Scikit-Learn TF-IDF + Logistic Calibration)** &rarr; Real-time citizen 911/incident classification across 9 disaster types.
5. **Autonomous Multi-Agent System (Hearsay-II Blackboard Architecture)** &rarr; Specialized agents (Incident, Mission, Scenario, Medical) collaborating autonomously.
6. **Computer Vision (PyTorch SSDLite MobileNetV3)** &rarr; Aerial drone object detection (victims, vehicles, blockages).
7. **Large Language Models (Ollama Llama 3.2)** &rarr; Tactical narrative briefings and automated Scenario generation.
8. **Agent-Based Digital Twin Simulator** &rarr; 150+ citizen agents with panic vectors, road traffic graphs, and dynamic weather physics.

---

## 🛠️ Complete AI & Algorithmic Stack Under The Hood

| Capability | Exact Technology / Algorithm | File Location in Project | Role in Platform |
| :--- | :--- | :--- | :--- |
| **Tactical Dispatch Matching** | SciPy Linear Sum Assignment (`scipy.optimize.linear_sum_assignment`) | `backend/app/modules/ai/decision_engine/optimizer.py` | Solves global cost-matrix optimization for multi-disaster dispatch |
| **Disaster Severity Model** | XGBoost Gradient Boosted Trees (`xgboost`) | `backend/app/modules/ml_intelligence/severity_model.py` | Predicts incident severity class & scale multiplier |
| **Model Explainability (XAI)** | TreeSHAP (`shap.TreeExplainer`) | `backend/app/modules/ml_intelligence/xai.py` | Computes exact marginal log-odds Shapley feature contributions |
| **Citizen Incident Triage NLP** | Scikit-Learn TF-IDF + Calibrated Classifier | `backend/app/modules/ai/nlp/classifier.py` | Categorizes unstructured incident text into 9 disaster types |
| **Multi-Agent Deliberation** | Hearsay-II Blackboard Pattern | `backend/app/modules/ai/agents/blackboard.py` | Coordinates autonomous domain agents via shared memory |
| **Drone Reconnaissance Vision** | PyTorch MobileNetV3 SSDLite | `backend/app/modules/ai/vision/service.py` | Detects persons, cars, trucks, boats from aerial feeds |
| **Generative Tactical SITREPs** | Ollama LLM (`llama3.2:3b`) + Rule Fallback | `backend/app/modules/ai/providers/ollama_provider.py` | Writes human-readable mission briefs & tactical summaries |
| **Road Network Routing** | OSRM Engine + Hazard Geometry Intersections | `backend/app/routing/osrm.py` & `geometry.py` | Computes turn-by-turn road routes avoiding hazard polygons |
| **City Digital Twin** | Agent-Based Stochastic Simulation | `backend/app/modules/simulation/engine.py` | Simulates 150 citizens, panic spread, and dynamic weather |

---

## 🧠 Why Hybrid AI instead of just one LLM?

Single LLM prompts **hallucinate** numbers, make illegal assignments (like sending an ambulance to 3 places at once), and take 5–10 seconds per query.
AegisAI uses:
- **Math/Optimization** for guaranteed constraint satisfaction (no double dispatch, exact hospital ICU bed tracking).
- **XGBoost & SHAP** for millisecond-fast numerical severity predictions with 100% auditable transparency.
- **LLMs** strictly for natural language synthesis, situation reports, and scenario prompt generation.
- **Human-in-the-Loop (HITL)** controls so human commanders retain final approval before real teams are mobilized.
