# AegisAI — End-to-End Demo Script (Continuous Operational Scenario)

**Document Version:** 2.0.0  
**Target Environment:** Local development (Windows 11, FastAPI backend, React/Vite frontend, SQLite/PostgreSQL, local OSRM/Haversine fallback).  
**Prerequisites:**
1. Start backend: `python -m uvicorn app.main:app --port 8000`
2. Start frontend: `npm --prefix frontend run dev`
3. Seed demo data: `python scripts/seed_demo.py` (seeds users, Sector 17 incident, rescue units, and hospitals)
4. Authenticate: Log in as Commander (`commander@aegis.local` / `DEMO_PASSWORD` from `.env` or development default).

---

## Continuous Operational Scenario: Sector 17 Commercial Plaza Chemical Blaze

This 5-step walkthrough follows the full lifecycle of an escalating mass-casualty incident, demonstrating simulation progression, historical flight recording, hazard-aware detour routing, multi-agent deliberation, PDF incident export, and offline field survivability.

---

### Step 1: Launch Simulation & Observe Dynamic Citizen Progression
1. **Navigate to Digital Twin (`SIMULATION` tab):**
   - In the left sidebar navigation, click the **Simulation** icon (🎮).
   - Observe the initial state: 133 Safe Citizens, 17 Endangered in Sector 17, 0 Rescued, 0 Damaged Buildings.
2. **Advance Simulation Ticks:**
   - Click the **Start** button in the Simulation Controls panel (or click **Tick** manually 10 times).
   - Observe citizen states evolving dynamically:
     - Citizens inside the hazard perimeter transition from `SAFE` to `ENDANGERED` and `EVACUATING`.
     - Injured citizens increase as heat and smoke spread across Sector 17.
     - Damaged buildings transition to damaged states.
   - Click **Pause** at Tick #15. Note HUD counters: ~132 Safe, 1 Endangered, 3 Evacuating, 2 Injured, 12 Rescued.

---

### Step 2: Flight Recorder Time-Travel & Named Checkpoints
1. **Inspect Historical Scrubber:**
   - On the Simulation Timeline card, inspect the scrubber range (`[1, 15]`).
   - Drag the slider back to **Tick #5**.
   - Notice the amber notification banner: `⚠️ REPLAY — not live (Tick #5)`.
   - Observe the map rewind: citizens and hazard envelopes revert to their exact historical positions at Tick #5.
2. **Verify Stream Isolation & Checkpointing:**
   - Click **+1 Step** and **-1 Step** to step chronologically.
   - In the "Save Named Checkpoint" input field, type `Initial Containment Attempt` and click **💾 Save**.
   - Verify that pin `📍 Initial Containment Attempt (#5)` appears on the timeline.
   - Click **Return to live 🔴**; verify live simulation state restores instantly.

---

### Step 3: Hazard-Aware Rescue Routing & Tactical Detour
1. **Inspect Active Incident & Assign Fleet:**
   - Click the **Incidents** tab (🚨) in the sidebar.
   - Select `Sector 17 Commercial Center Structural Fire` (`CRITICAL` severity, 850m radius).
2. **Evaluate Rescue Route:**
   - In the incident details panel, observe the nearest rescue team `Sector 17 Fire Engine 1`.
   - Observe the map rendering:
     - Blocked road segments intersecting the hazard are rendered in dashed red lines.
     - The direct road route intersecting the hazard is drawn in **dashed red** (`#ef4444`).
     - The safe detour route avoiding the hazard envelope is drawn in **solid emerald green** (`#10b981`).
     - A floating overlay badge (`route-detour-badge`) displays the calculated tactical detour overhead: `⚠️ HAZARD DETOUR: +1.4 km (+3 min ETA)`.

---

### Step 4: Multi-Agent Blackboard Deliberation & ICS PDF Export
1. **Initiate Blackboard Deliberation:**
   - In the incident details panel, click the purple button: **🤖 Multi-Agent Blackboard Coordination**.
   - The Blackboard Modal opens, showing the shared deliberation substrate.
   - Click **⚡ Run Deliberation Round**.
2. **Observe 4-Agent Synthesis:**
   - 🚒 **Dispatcher Agent:** Solves optimal fleet assignment via Hungarian bipartite matching (`scipy.optimize.linear_sum_assignment`), selecting `Sector 17 Fire Engine 1`.
   - 🏥 **Medical Agent:** Audits regional trauma centers, verifies `PGIMER Level-1 Trauma` with 18 available ICU beds, and flags `capacity_status: OPTIMAL`.
   - 🗺️ **Geospatial Agent:** Analyzes the 850m hazard perimeter and designates safe ingress along `Corridor-Alpha-45deg`.
   - 🎖️ **Commander Agent:** Resolves operational conflicts (detour routing vs ETA) and formulates an unexecuted decision with status `REVIEW_REQUIRED`.
3. **Transition to Human-in-the-Loop Review:**
   - Click **🎯 Review in AI Decisions →**.
   - The modal closes and navigation transitions directly to the **AI Decisions** tab, highlighting the proposed decision awaiting commander sign-off.
4. **Export Formal ICS Incident Report:**
   - Return to the incident panel and click **📄 Export Incident Report (PDF)**.
   - The server streams a binary PDF containing:
     - **ICS-201 Incident Briefing:** Incident overview, tactical objectives, and situation summary.
     - **ICS-204 Assignment List:** Work assignments and communication frequencies.
     - **Vector Map Sketch:** Programmatic drawing showing hazard radius and facility coordinates.
     - **Cryptographic Audit Stamp:** SHA-256 hash verifying tamper-evidence.

---

### Step 5: Offline Field Survivability & Idempotent Resynchronization
1. **Simulate Network Outage:**
   - In your browser DevTools (F12), switch to the **Network** tab and toggle the throttling dropdown to **Offline**.
   - Observe the sidebar status bar dynamically update: `📡 Offline Mode — Changes Queued Locally (0)`.
2. **Queue Field Mutations Offline:**
   - In the dashboard, report a new incident or dispatch a team while offline.
   - The client-side `offlineQueue` intercepts the mutation, generates a unique UUIDv4 `Idempotency-Key`, and persists it in IndexedDB.
   - The status bar badge updates: `📡 Offline Mode — Changes Queued Locally (1)`.
3. **Reconnect & Verify Deduplicated Sync:**
   - Switch DevTools network back to **Online**.
   - The status bar updates to: `⚠️ Sync Pending — 1 changes waiting` and automatically begins replay (or click **Sync Now**).
   - The mutation is replayed with the original `Idempotency-Key` header.
   - The backend `IdempotencyManager` verifies the key and creates the record.
   - Re-running the sync confirms zero duplicate records are created.
   - The status bar returns to `🟢 Online`.
