# 03. AI Decisions (Navbar: 🧠 AI Decisions)

## 📌 Role & Purpose
**AI Tactical Decision Review** AegisAI ka flagship **Human-in-the-Loop (HITL)** decision support module hai. Yeh multi-incident disaster scenarios mein optimal dispatch decisions generate karta hai, unka mathematical explanation deta hai, aur commanders ko **Approve / Modify / Reject** karne ki full authority deta hai.

---

## ⚙️ How It Works (Technical Implementation)

### 1. Decision Strategy Policies
- **Source File**: `backend/app/modules/ai/decision_engine/policies.py`
Platform mein 4 selectable dispatch policies hain:
1. **BASELINE (Nearest Resource)**: Greedy approach — har incident ko independently sabse paas wali gaadi assign karta hai.
2. **HEURISTIC (Weighted Dispatch)**: Multi-criteria utility scoring (Distance, Resource Capabilities, Severity, Traffic).
3. **OPTIMIZED (Global Linear Sum Assignment - Default)**:
   - Uses `scipy.optimize.linear_sum_assignment` (Modified Hungarian Algorithm).
   - Global cost matrix solve karke sabhi incidents ke beech resources ka globally optimal distribution nikalta hai.
4. **ML_ASSISTED**:
   - Pehle XGBoost severity model se dynamically incident risk inflate/adjust karta hai, fir Hungarian optimization run karta hai.

### 2. Candidate Evaluation & Hard Constraints Engine
- **Source File**: `backend/app/modules/ai/decision_engine/candidates.py` & `constraints.py`
- Har resource-incident pair par strict domain constraints check hote hain:
  - **Availability Constraint**: Unit ka status `AVAILABLE` hona chahiye (busy gaadi dobara assign nahi ho sakti).
  - **Capability Matching**:
    - `FIRE` &rarr; `FIRE_TRUCK`, `HELICOPTER`
    - `FLOOD` &rarr; `RESCUE_BOAT`, `HELICOPTER`, `AMBULANCE`
    - `HAZMAT` &rarr; `HAZMAT_UNIT`, `FIRE_TRUCK`
    - `MEDICAL` &rarr; `AMBULANCE` (ALS / BLS)
  - **Hospital Bed Capacity**: Destination hospital mein oxygen, general beds aur ICU available honi chahiye.

### 3. Transparent Explainability (XAI)
- **Source File**: `backend/app/modules/ai/decision_engine/explanation.py`
- AI "black box" nahi hai. Har decision card par detail milti hai:
  - **Model Confidence Score** (e.g. 94%)
  - **Optimization Score** (e.g. 93%)
  - **Decision Rationale List**: Kyu yeh gaadi chuni gayi (ETA, matching capabilities, confirmed operational hospital).
  - **Feature Attributions**: Har scoring factor ka relative impact bar chart.

### 4. Human-in-the-Loop (HITL) Workflow
1. Decision initially **`REVIEW_REQUIRED`** status mein rehti hai.
2. Commander click karta hai:
   - **`Approve & Dispatch`**: Backend transaction automatically `ResourceAssignment` create karta hai, team ko `EN_ROUTE` karta hai, aur real-time WebSocket broadcast trigger karta hai.
   - **`Reject`**: Commander reason deta hai (e.g., *"Route submerged in floodwaters"*). AI is rejection ko audit log mein persist karta hai.
   - **`Modify`**: Commander destination hospital ya vehicle change kar sakta hai.
