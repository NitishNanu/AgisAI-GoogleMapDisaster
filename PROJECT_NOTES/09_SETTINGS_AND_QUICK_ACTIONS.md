# 09. Settings & Quick Actions (Navbar: ⚙️ Settings & Sidebar Actions)

## 📌 Role & Purpose
Yeh section platform configuration, Role-Based Access Control (RBAC), security clearance, aur instantaneous quick interventions (Spawn Incident, What-If Analysis, Scenario Library) manage karta hai.

---

## ⚙️ How It Works (Technical Implementation)

### 1. Role-Based Access Control (RBAC) & Security Clearances
- **Source File**: `backend/app/core/security/jwt.py` & `backend/app/modules/auth/models.py`
- Har user ka authenticated role hota hai jo endpoints aur UI actions ko guard karta hai:
  - **ADMIN / COMMANDER**: Full clearance — AI decision approvals, tactical dispatches, scenario injection, system re-calibration.
  - **DISPATCHER**: Can view and approve dispatches, modify hospital destinations.
  - **RESPONDER**: Receives dispatched mission orders, updates on-scene status (`ARRIVED`, `MEDEVAC`, `COMPLETED`).
  - **CITIZEN**: Restricted view — can view public evacuation routes, report emergencies, but cannot trigger fleet dispatches or view restricted ICU telemetry.
- Protected by JWT Bearer tokens with automated background refresh queues.

### 2. ⚡ Quick Action: Spawn Incident
- Modal UI jahan se operational testing ke liye real-time disaster inject kiya ja sakta hai:
  - Custom location pick (map click or latitude/longitude).
  - Disaster type (Fire, Flood, Earthquake, Hazmat).
  - Initial estimated affected population and severity.
  - Instantly spawns across database, triggers WebSocket event, and wakes up AI agents.

### 3. 🔬 Quick Action: What-If Counterfactual Analysis
- **Source File**: `backend/app/modules/ai/service.py` (`simulate_what_if`)
- Commanders ko hypothetical scenarios test karne deta hai bina real units move kiye:
  - *"Agar hawa ki gati 10 km/h se badh kar 45 km/h ho jaye toh aag kitni door tak failegi?"*
  - *"Agar Sector 17 ka main flyover block ho jaye toh emergency arrival time par kya asar padega?"*
  - AI engine hypothetical state create karke comparative outcome metrics render karta hai.

### 4. 📚 Quick Action: Scenario Library
- Pre-saved scenario blueprints ka curated catalog.
- Ek click par complex multi-disaster states load karne ke liye ready-to-use presets.
