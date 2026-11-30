# 06. Predictive AI (Navbar: 🔮 Predictive AI)

## 📌 Role & Purpose
**Predictive AI** machine learning models aur mathematical decay/surge differential formulas use karke aane wale samay ka **Multi-Horizon Disaster Forecast** deta hai. Yeh responders ko reactive hone ke bajaye **proactive** banata hai.

---

## ⚙️ How It Works (Technical Implementation)

### 1. Multi-Horizon Forecasting Engine (+5m, +15m, +30m, +60m)
- **Source File**: `backend/app/modules/prediction/service.py`
- Har active disaster ke liye 4 standard time horizons calculate kiye jaate hain:
  - **+5m Horizon**: Immediate tactical tactical surge (first responders arriving).
  - **+15m Horizon**: Evacuation congestion & initial triage peak.
  - **+30m Horizon**: Secondary hazard triggers & hospital ER arrival waves.
  - **+60m Horizon**: Macro saturation of city hospitals & mutual-aid fleet shortages.

### 2. Casualty & Critical Patient Surge Projections
- Mathematical model combines:
  - Current verified casualties
  - Affected population density
  - Disaster type rate multiplier (Fire & Chemical plumes expand exponentially with wind)
  - Formula:
    $$C(t) = C_0 \cdot \left(1 + \frac{\text{wind\_speed}}{50}\right) \cdot e^{\lambda t}$$
  - Example output: *Current: 31 casualties &rarr; +5m: 37 &rarr; +15m: 51 &rarr; +30m: 84 &rarr; +60m: 225*.
  - Critical/ALS patients ratio estimate karke ambulances ko pre-stage kiya jata hai.

### 3. Hospital ER & ICU Saturation Risk
- Shahar ke sabhi operational hospitals (PGIMER, AIIMS Trauma, GMSH-16, Fortis, Safdarjung) ke live bed count ko project karta hai:
  - Projected inflow rate vs. standard discharge rate.
  - Jab kisi hospital ka ICU occupancy > 80% hone ki prediction hoti hai, warning alert raise hota hai:
    `⚠️ Projected ICU saturation in ~60 min. Rerouting required.`

### 4. Fleet Demand & Shortage Analysis
- Active disasters ki aggregate requirement vs. available city fleet:
  - E.g.: Required Ambulances: 11, Available: 4 &rarr; **Alert: -7 AMBULANCE SHORT**.
  - E.g.: Required Fire Trucks: 9, Available: 5 &rarr; **Alert: -4 FIRE TRUCK SHORT**.
  - Isse state emergency headquarters ko surrounding districts se backup call karne ka 30–45 minute ka advance notice mil jata hai.

### 5. XGBoost Model & TreeSHAP Explainability (XAI)
- **Source File**: `backend/app/modules/ml_intelligence/severity_model.py` & `xai.py`
- **XGBoost Classifier**:
  - Trained on multi-variate incident features: `estimated_casualties`, `critical_patients`, `affected_radius_meters`, `wind_speed_kmh`, `priority`, `rainfall_mm`.
  - Confidence probability output (e.g. 97.8% High/Critical).
- **TreeSHAP Feature Contributions**:
  - SHAP (SHapley Additive exPlanations) exact log-odds contribution compute karta hai:
    - `estimated_casualties: +1.04` (Most significant risk factor)
    - `critical_patients: +0.52`
    - `affected_radius_meters: -0.29`
    - `wind_speed_kmh: +0.06`
  - Dashboard par interactive Bar Chart render hota hai taaki koi prediction opaque na rahe.
