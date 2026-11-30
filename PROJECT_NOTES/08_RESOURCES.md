# 08. Resources (Navbar: 🏥 Resources)

## 📌 Role & Purpose
**Resources** tab emergency infrastructure ka asset inventory aur live capacity monitor hai. Isme shahar ke 3 critical pillars cover hote hain: **Hospitals & ER Facilities**, **Relief Shelters**, aur **Rescue Fleet Teams**.

---

## ⚙️ How It Works (Technical Implementation)

### 1. Hospital Network & ER Telemetry
- **Source File**: `backend/app/modules/hospital/models.py` & `service.py`
- Har hospital entity (e.g. PGIMER, AIIMS Trauma Center, Fortis, Max Saket) ka live data track hota hai:
  - **Total Beds vs Available General Beds**
  - **ICU Beds vs Available ICU Beds** (Critical for trauma/ventilator triage)
  - **Trauma Level** (Level 1, 2, 3)
  - **Operational Facilities**: Oxygen generation active (`oxygen_available = True`), Blood Bank stock ready (`blood_bank_available = True`).
  - **Current Load Percentage**: Calculated load ratio. High load hone par status `WARNING` ya `OVERLOADED` ho jata hai.

### 2. Evacuation Relief Shelters
- **Source File**: `backend/app/modules/resource/models.py` (`Shelter`)
- Community centers, stadiums, aur school halls jo displaced citizens ke liye open hote hain:
  - **Maximum Capacity vs. Current Occupancy**.
  - **Availability Status**: `is_open = True` jab tak safe capacity threshold cross na ho.
  - Digital Twin mein evacuating citizens automatically nearest open shelter route calculate karte hain.

### 3. Rescue Fleet & Equipment Registry
- **Source File**: `backend/app/modules/resource/models.py` (`RescueTeam`)
- Fleet Units (e.g. *Chandigarh Fire & Rescue Bravo*, *Delhi Fire Station 4*, *NDRF Water Rescue Alpha*):
  - **Vehicle Types**: `AMBULANCE`, `FIRE_TRUCK`, `HAZMAT_UNIT`, `RESCUE_BOAT`, `POLICE_PATROL`, `HELICOPTER`, `RECON_DRONE`.
  - **Team Personnel & Capacity**: Kitne rescue officers assigned hain.
  - **Live Status**: `AVAILABLE`, `ASSIGNED`, `EN_ROUTE`, `ON_SCENE`, `MAINTENANCE`.
  - **GPS Latitude/Longitude**: Continuous real-time location.
  - **Onboard Equipment List**: Defibrillator, Ventilators, Hydraulic Jaws, Decon Showers, Inflatable Rafts.
