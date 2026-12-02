# 04. Scenario Studio (Sidebar: 🛠️ Scenario Studio)

## 📌 Role & Purpose
**Scenario Studio** (`ScenarioDesigner.jsx` & `ScenarioListModal.jsx`) emergency planners aur commanders ke liye ek synthetic disaster modeling workspace hai jahan custom crisis blueprints design, preview, stress-test, save, clone, aur Digital Twin mein launch kiye ja sakte hain.

---

## ⚙️ How It Works (Technical Implementation)

### 1. Scenario Blueprinting & Validation (`backend/app/modules/scenario/`)
- **Endpoints**:
  - `GET /api/v1/scenarios/presets` — 3 built-in templates return karta hai (`presets.py`):
    1. **Major Urban Earthquake (M7.2)** (`preset_urban_earthquake`)
    2. **Monsoon Flash Flood Inundation** (`preset_monsoon_flood`)
    3. **Industrial Chemical Fire & Hazmat** (`preset_industrial_fire`)
  - `POST /api/v1/scenarios/validate` (`ScenarioValidator`): Disaster type, coordinates, radius, population density, fleet/hospital/shelter capacities, duration (`5..1440` min), aur speed (`0.1..50.0x`) validate karta hai.
  - `POST /api/v1/scenarios/preview` (`BaselineRiskScorer`): Live debounced preview return karta hai — `baseline_risk_score` (`5..99`), estimated casualties low/high bounds, bed/shelter demand, aur response coverage ratio.
  - `POST /api/v1/scenarios`, `GET`, `PATCH`, `DELETE`, `POST .../clone`, `POST .../launch` (`ADMIN|COMMANDER|DISPATCHER` for write/launch; `ADMIN|COMMANDER` for archive).
- **Schema Normalization**: `ScenarioCreateRequest` aur frontend `ScenarioDesigner.jsx` density (`LOW`, `MEDIUM`, `HIGH`, `VERY_HIGH`, normalizing `DENSE` -> `VERY_HIGH`) aur emergency capacity (`NORMAL`, `STRAINED`, `OVERLOADED`, normalizing `HIGH`/`CRITICAL` -> `OVERLOADED`) support karte hain. UI Environment section mein weather preset, temperature, wind speed, aur visibility controls hain.

### 2. AI Scenario Architect & Stress-Tester (`ScenarioArchitectAgent`)
- **Source File**: `backend/app/modules/ai/agents/scenario_agent.py`
- **Prompt-to-Blueprint (`POST /api/v1/agents/scenario/generate`)**: Free-text prompt ko keyword heuristics (+ optional Ollama `name`/`description` refinement) se structured `ScenarioCreateRequest`-compatible blueprint mein convert karta hai.
- **Infrastructure Stress Test (`POST /api/v1/agents/scenario/stress-test`)**: Deterministic simulation model 60-minute casualty curve, ICU saturation minute, fleet exhaustion minute, bottleneck list, aur preparedness score (`20.0..98.0`) compute karta hai.

### 3. Launching into the Digital Twin (`POST /api/v1/scenarios/{id}/launch`)
- `ScenarioService.launch_scenario` `ScenarioRun` record create karta hai with `initial_state_snapshot`, `DigitalTwinEngine` ko configure karta hai (`weather`, `force_add_disaster`, `is_running = True`), aur WebSocket channel `"simulation"` par `SCENARIO_LAUNCHED` broadcast karta hai.
