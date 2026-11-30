# 04. Scenario Studio (Navbar: 🛠️ Scenario Studio)

## 📌 Role & Purpose
**Scenario Studio** disaster preparedness aur emergency readiness ke liye ek full **Crisis Simulation CAD / Sandbox** hai. Isme commanders complex synthetic emergencies design kar sakte hain, multi-hazard cascades simulate kar sakte hain, aur city infrastructure ko stress test kar sakte hain.

---

## ⚙️ How It Works (Technical Implementation)

### 1. Scenario Design & Multi-Hazard Blueprinting
- **Source File**: `backend/app/modules/scenario/service.py` & `schemas.py`
- Scenario parameters define kiye jaate hain:
  - **Disaster Type & Epicenter Coordinates**: Latitude/Longitude + affected radius.
  - **Cascade Effects**: E.g., Earthquake hone par chemical factory gas leak trigger hona aur road bridge collapse hona.
  - **Weather Environment**: Wind speed, rainfall (mm), visibility, temperature.
  - **Population Density**: Low, Medium, High, Very High.
  - **Emergency Infrastructure Capacity**: Normal, Strained, Overloaded.

### 2. AI Scenario Prompt Generator (`ScenarioArchitectAgent`)
- **Source File**: `backend/app/modules/ai/agents/scenario_agent.py`
- Natural language prompt se scenario create karne ki capability:
  - User prompt likhta hai: *"Category 4 cyclone hitting coastline during evening rush hour with flash floods in sector 17"*.
  - AI prompt ko parse karke multi-hazard timeline, expected casualties, blocked roads, aur weather metrics ka structured JSON blueprint generate karta hai.

### 3. Automated City Infrastructure Stress Testing
- Scenario launch hone se pehle AI **Stress Test Audit** execute karta hai:
  - **Hospital Overrun Probability**: Kya city ke ICU beds casualty surge handle kar payenge?
  - **Fleet Deficit Analysis**: Kitne fire trucks ya ambulances kam padenge.
  - **Evacuation Route Bottlenecks**: Kaunse major intersections gridlock honge.
  - **Composite Readiness Score (0–100)**: City emergency services kitne percent ready hain.

### 4. Scenario Library & One-Click Execution
- **Pre-Built Scenarios**:
  - *Chandigarh High-Rise Fire & Hazmat Leak*
  - *Monsoon Flash Flood & Dam Sluice Breach*
  - *Industrial Chemical Explosion & Evacuation Gridlock*
- Commander preset scenario load karke seedha Digital Twin simulator mein inject kar sakta hai.
