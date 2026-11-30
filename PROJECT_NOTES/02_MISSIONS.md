# 02. Missions (Navbar: 📡 Missions)

## 📌 Role & Purpose
**Missions** tab active emergency deployments ka tactical control room hai. Jab koi rescue unit (Fire Truck, Ambulance, Hazmat) kisi disaster par dispatch hoti hai, toh ek **Mission (Resource Assignment)** create hota hai jiska in-flight tracking aur live lifecycle management yahan hota hai.

---

## ⚙️ How It Works (Technical Implementation)

### 1. Mission Lifecycle State Machine
- **Source File**: `backend/app/services/assignment_service.py` & `backend/app/modules/resource/enums.py`
- Missions strict state transitions follow karte hain taaki real-world coordination break na ho:
  $$\text{ASSIGNED} \longrightarrow \text{EN\_ROUTE} \longrightarrow \text{ARRIVED} \longrightarrow \text{OPERATIONAL} \longrightarrow \text{MEDEVAC} \longrightarrow \text{COMPLETED}$$
- Agar road blocked ho ya situation escalate ho jaye toh `CANCELLED` status trigger ho sakta hai.
- **Double Dispatch Protection**: Ek rescue team ek waqt par sirf ek active mission execute kar sakti hai.

### 2. Autonomous Mission Monitoring Agent (`MissionOperationsAgent`)
- **Source File**: `backend/app/modules/ai/agents/mission_agent.py`
- Background mein AI agent har active mission ko monitor karta hai:
  - **ETA Slippage Detection**: Agar traffic ya road block hone ki wajah se unit ka expected arrival time 10+ minute delay ho jaye, toh AI anomaly alert generate karta hai.
  - **Fuel / Battery Depletion Warning**: Long operations mein agar fuel/battery critical threshold (<20%) se neeche jaye toh replenishment trigger karta hai.
  - **SITREP Synthesis**: Commander ke liye concise natural language situation report synthesize karta hai.

### 3. Dynamic Medevac Allocation & Hospital Triage
- **Source Route**: `POST /api/v1/agents/mission/{assignment_id}/medevac`
- Jab on-scene responders critical patients encounter karte hain:
  1. AI poore shahar ke operational hospitals ko query karta hai.
  2. Multi-factor scoring run karta hai:
     $$\text{Score} = w_1 \cdot \text{ICU\_Beds} + w_2 \cdot \text{Trauma\_Level} - w_3 \cdot \text{Road\_Distance\_KM}$$
  3. Sabse optimal hospital recommend karta hai jahan critical patient transfer safe ho aur raste ka safe OSRM road geometry provide karta hai.

### 4. Interactive Replay Scrubber & Waypoint Tracking
- Vehicle ka real GPS trail map par animated polyline ke through track hota hai.
- Commander turn-by-turn waypoints aur live speed inspect kar sakta hai.
