# 09. Settings & Quick Actions (Sidebar: ⚙️ Settings & Actions)

## 📌 Role & Purpose
**Settings** tab (`Dashboard.jsx`) aur Sidebar ke **Quick Actions** buttons (`Sidebar.jsx`) system telemetry status, user session clearance, aur fast simulation modals (Spawn Incident, What-If Analysis, Scenario Library) provide karte hain.

---

## ⚙️ How It Works (Technical Implementation)

### 1. System Settings Tab (Read-Only Telemetry + Refresh/Auth)
- `Dashboard.jsx` mein `SETTINGS` view current API URL (`http://127.0.0.1:8000`), WebSocket stream URL (`ws://localhost:8000/ws/v1/stream`), logged-in user (`name`, `role`, `email`), aur **`Refresh All Data`** / **`Sign In / Register`** buttons render karta hai.
- **RBAC Roles (`AuthModal.jsx`, `backend/app/core/security/jwt.py`)**: 6 roles supported hain — `ADMIN` (bypasses `RequireRole` checks automatically), `COMMANDER`, `DISPATCHER`, `MEDIC`, `RESPONDER`, `CITIZEN`.
- **Token Security (F-25)**: Short-lived JWT access tokens (`60m`) strictly browser memory (`authService.js`) mein store hote hain; refresh tokens (`7d`) `localStorage` mein persist hote hain with automatic rotation on `/api/v1/auth/refresh`.

### 2. ⚡ Quick Action: Spawn Incident (`SpawnIncidentModal.jsx`)
- Calls `POST /api/v1/simulation/spawn-incident` (`ADMIN|COMMANDER|DISPATCHER`).
- Inputs: **Disaster Type** (`FIRE`, `FLOOD`, `EARTHQUAKE`, `GAS_LEAK`, `BUILDING_COLLAPSE`), **Severity**, **Radius (m)**, aur manual lat/lon (ya 5 quick Chandigarh preset locations). Backend DB mein `Incident` create karta hai aur `DigitalTwinEngine.force_add_disaster()` update karta hai.

### 3. 🔬 Quick Action: What-If Analysis (`WhatIfModal.jsx`)
- Calls `POST /api/v1/simulation/what-if/compare` (`WhatIfEngine` in `simulation/what_if.py`, `ADMIN|COMMANDER|DISPATCHER`).
- Live Digital Twin state ko deep-copy karke two deterministic seeded timelines (`BASELINE` vs intervened policy: `AI_DYNAMIC_EVACUATION`, `SHELTER_CAPACITY_SURGE`, `RAPID_CONGESTION_CLEARING`, `MAXIMUM_RESCUE_PRIORITY`) compare karta hai sliders ke saath (evacuation speed multiplier, panic reduction factor, extra shelter capacity, horizon ticks) — bina live engine ko mutate kiye.
*(Note: Backend par ek alag `POST /api/v1/ai/decisions/what-if` endpoint bhi hai road blockages / disabled hospitals / severe weather test karne ke liye, jo abhi UI modal se wired nahi hai.)*

### 4. 📚 Quick Action: Scenario Library (`ScenarioListModal.jsx`)
- Calls `GET /api/v1/scenarios`, `POST .../clone`, `DELETE /scenarios/{id}`, aur `POST .../launch` taaki saved crisis scenarios ek click par launch kiye ja sakein.
