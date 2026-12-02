# 05. Digital Twin (Sidebar: 🌐 Digital Twin)

## 📌 Role & Purpose
**Digital Twin** (`SimulationControls.jsx`, `SimulationTimeline.jsx`, `ReplayScrubberPanel.jsx`, `LiveEventsFeed.jsx`) virtual city ke real-time state, citizen agents, dynamic weather/traffic, road blockages, aur historical flight-recorder replay ko manage karta hai.

---

## ⚙️ How It Works (Technical Implementation)

### 1. Singleton Digital Twin Engine (`backend/app/modules/simulation/engine.py`)
- **Modeled Geography**: Chandigarh/Mohali/Panchkula tri-city layout containing:
  - **150 Citizen Agents** (`_init_citizens`: `60` Sector 17, `40` Sector 22, `25` Industrial Area, `15` Mohali, `10` Panchkula) with weighted age distribution.
  - **7 Buildings** (`HOSPITAL`, `COMMERCIAL`, `INDUSTRIAL`, `RESIDENTIAL`, `SHELTER`, `GOVERNMENT`).
  - **5 Arterial Road Segments** (`Madhya Marg`, `Jan Marg`, `Dakshin Marg`, `Vikas Marg`, `Himalaya Marg`).
- **Citizen State Machine (`CitizenStatus` Enum)**: `SAFE` | `ENDANGERED` | `EVACUATING` | `INJURED` | `RESCUED` | `DECEASED`.
  - Active disaster zones ke proximity ke hisaab se citizens dynamically `ENDANGERED` -> `EVACUATING`/`INJURED` -> `RESCUED`/`SAFE` transition karte hain. (Per-citizen `panic_level` float field model mein nahi hai; global `citizen_panic_factor` runtime config use hota hai.)
- **Weather Random Walk (`WeatherCondition`)**: Bounded random walk across `condition` (`CLEAR`, `RAIN`, `STORM`, `FOG`), `temperature_celsius` (`-10..45`), `wind_speed_kmh` (`0..120`), `wind_direction_degrees` (`0..360`), `humidity_percent`, aur `visibility_km`.
- **Traffic & Exact Geometry Road Blockages**:
  - `road_congestion_factor` clamped to **`1.0x .. 5.0x`** (`weather_penalty * disaster_penalty * traffic_multiplier`).
  - Har tick par `_simulate_roads` exact `segment_intersects_circle` check karta hai against active disaster perimeters; intersected segments `is_blocked = True` (`HAZARD_INTERSECTION`) mark hote hain aur hazard clear hone par automatically recover ho jaate hain.

### 2. Scheduler, Delta Streaming & Cache Invalidation
- **Background Scheduler (`scheduler.py`)**: `APScheduler` `AsyncIOScheduler` har `SIMULATION_TICK_INTERVAL_SECONDS = 10` par tick chalata hai jab `SIMULATION_AUTO_START=True` ho (default `False` in `settings.py`, so users/demos trigger ticks manually or click **Start** via `POST /api/v1/simulation/action`).
- **Delta Broadcast (`SIMULATION_TICK_DELTA`)**: Tick complete hone par `engine.py` sirf changed citizens/buildings + citizen summary counts (`safe_citizens`, `endangered_citizens`, `evacuating_citizens`, `injured_citizens`, `rescued_citizens`, `disasters_count`) WebSocket channel `"simulation"` par emit karta hai (~96% bandwidth reduction vs full snapshots) aur `PredictionService.invalidate_cache()` call karta hai.

### 3. Flight Recorder & Checkpoints (`simulation/replay.py`, `ReplayScrubberPanel.jsx`)
- **Ring Buffer (`SimulationReplayManager`)**: Python process memory mein `collections.deque(maxlen=200)` ring buffer maintain karta hai (approx ~30.8 KB JSON / ~150.7 KB Python heap per snapshot).
- **Time-Travel Scrubber (`ADMIN|COMMANDER`)**: Historical ticks inspect karne ke liye `GET /api/v1/simulation/replay/history`, `GET /api/v1/simulation/replay/tick/{target_tick}` (404 when evicted), aur named checkpoints (`POST|GET /api/v1/simulation/replay/checkpoint(s)`). Replay mode active hone par `Dashboard.jsx` (`isReplayModeRef`) live WebSocket tick updates ko isolate rakhta hai jab tak user **Return to live** na dabaye.
