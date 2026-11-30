# 05. Digital Twin (Navbar: 🌐 Digital Twin)

## 📌 Role & Purpose
**Digital Twin** real-world city physics, citizen agent behavior, microclimate weather, aur traffic congestion ka real-time living simulation hai. Yeh disaster ke dauran shahar ki living pulse (telemetry HUD) represent karta hai.

---

## ⚙️ How It Works (Technical Implementation)

### 1. Agent-Based Citizen Simulation Engine
- **Source File**: `backend/app/modules/simulation/engine.py` (`DigitalTwinEngine`)
- **150+ Simulated Citizen Agents**:
  - Har citizen ka real-time GPS coordinate, mobility vector, health status (`UNHARMED`, `INJURED`, `CRITICAL`), aur **Panic Level (0.0 to 1.0)** hota hai.
  - **Panic Spread Dynamics**: Jab citizen hazard radius ke paas hota hai ya siren sound proximity mein hota hai, panic badhta hai. Panicked citizens erratic movement karte hain aur evacuation routes block karte hain.
  - **Evacuation State Machine**: `NORMAL` &rarr; `ALERTED` &rarr; `EVACUATING` &rarr; `SHELTERED`.

### 2. Microclimate Weather Physics
- Simulator mein dynamic weather state maintain hoti hai:
  - **Condition**: `CLEAR`, `RAIN`, `HEAVY_RAIN`, `STORM`, `FOG`.
  - **Wind Speed & Direction**: Aag ke spread (smoke propagation) aur airborne chemical plumes ko direct karta hai.
  - **Precipitation (mm/h)**: Flood water levels aur road skid risk calculate karta hai.

### 3. Road Network Congestion & Blockage Dynamics
- Shahar ki major arterial roads aur intersections graph edges ke roop mein model hain:
  - Har road ka **Congestion Factor (1.0x to 4.0x)** hota hai.
  - Debris, floodwater, ya vehicle pileup hone par road ka status `is_blocked = True` ho jata hai.
  - OSRM routing engine dynamically blocked roads ke aaspas safe detour routes calculate karta hai.

### 4. Continuous Tick Clock & WebSocket Broadcasting
- Digital Twin background scheduler har **10 seconds** par ek simulation tick advance karta hai:
  - Citizens move hote hain.
  - Panic update hota hai.
  - Fire/hazard radius grow hota hai.
  - Sabhi updates live WebSocket (`/ws/v1/stream`) ke through map aur HUD par render hote hain.
