# 🛡️ AegisAI — Emergency Response & Multi-Agent Digital Twin Platform

[![FastAPI](https://img.shields.io/badge/FastAPI-0.116.1-009688.svg?style=flat&logo=FastAPI&logoColor=white)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/React-18.3.1-61DAFB.svg?style=flat&logo=React&logoColor=black)](https://reactjs.org)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-15-336791.svg?style=flat&logo=PostgreSQL&logoColor=white)](https://www.postgresql.org)
[![PostGIS](https://img.shields.io/badge/PostGIS-3.4-5B8A3C.svg?style=flat&logo=PostgreSQL&logoColor=white)](https://postgis.net)
[![OSRM](https://img.shields.io/badge/OSRM-Routing-008080.svg?style=flat&logo=OpenStreetMap&logoColor=white)](https://project-osrm.org)
[![Ollama](https://img.shields.io/badge/Ollama-Llama_3.2-black.svg?style=flat)](https://ollama.com)

**AegisAI** is a mission-critical emergency response, resource allocation, and digital-twin disaster simulation platform, currently evolving into a **Multi-Agent System (MAS)**. It integrates geospatial intelligence (PostGIS + OSRM), deterministic AI decision optimization (Scipy Linear Sum Assignment + multi-criteria scoring), Explainable AI (XAI) operational briefings (Ollama Llama 3.2), multi-horizon predictive forecasting (+5m, +15m, +30m, +60m), and an upcoming coordinated multi-agent orchestration layer into a unified command and control system.

---

## 📌 Implementation Status Matrix

| Priority / Module | Backend Status | Frontend Status | Overall Status | Notes & Capabilities |
| :--- | :---: | :---: | :---: | :--- |
| **Priority 1: Core System & Integration** | ✅ Complete | ✅ Complete | **DONE** | Full JWT lifecycle, REST endpoints, and WebSocket sync. Currently implementing strict 6-role RBAC & Audit logging. |
| **Priority 2: Digital Twin EOC UI** | ✅ Complete | ✅ Complete | **DONE** | Palantir-style EOC command center, real-time tick engine, map layers, live HUD, and event ring buffer. |
| **Priority 3: Scenario Designer & Studio** | ✅ Complete | ✅ Complete | **DONE** | Disaster blueprint designer, multi-hazard presets, parameter overrides, and live injection. |
| **Priority 4: AI Decision Engine** | 🔄 In Progress | ✅ Complete | **IN PROGRESS** | Global Scipy LSA optimization (replacing Kuhn-Munkres), hard constraints, multi-criteria scoring, transaction-safe dispatch. |
| **Priority 5: Predictive AI Dashboard** | ✅ Complete | ✅ Complete | **DONE** | Multi-horizon (+5m, +15m, +30m, +60m) forecasting for casualties, hospital ICU overload, fleet shortages. |
| **Priority 6: Multi-Agent System (NEW)** | ⏳ Pending | ⏳ Pending | **PENDING** | 8 coordinating AI agents (Orchestrator, Commander, Dispatcher, Medic, Responder, Intel, PublicInfo, ScenarioDirector). |
| **Incident & Resource Management** | ✅ Complete | ✅ Complete | **DONE** | Spatial indexing, severity tagging, resource state machine (`ASSIGNED` ➔ `DISPATCHED` ➔ `EN_ROUTE` ➔ `ARRIVED`). |
| **Hospitals & Shelters** | ✅ Complete | ✅ Complete | **DONE** | Facility capacity, ICU occupancy, supply tracking, spatial proximity. |

---

## 🤖 Multi-Agent System Architecture (Deterministic Rule-Based Blackboard)

The platform provides a **Multi-Agent Blackboard System** where operational roles coordinate via deterministic domain agents. These agents communicate through typed messages, share a global blackboard, and operate under human supervision:

- **Human-in-the-Loop:** Humans retain ultimate operational control; agents post deterministic proposals and alerts to the shared blackboard for commander review.
- **Specialized Agents:** Commander Agent (Strategic goals), Geospatial Agent (Dynamic corridors and hazard buffer zones), Logistics Agent (Hospital bed/ICU matching and team dispatch), Medical Agent (Triage escalation), Public Info Agent (Evacuation announcements).
- **Agent API & Event Bus:** Agents communicate via an in-process blackboard and Redis streams, interacting through a unified Agent API.

---

## 🔮 Priority 5: Predictive AI Dashboard & Forecasting Intelligence

The **Predictive Intelligence Layer** translates live disaster telemetry and simulation state into actionable multi-horizon projections across **+5m, +15m, +30m, and +60m** horizons.

### Architecture
```text
                    DIGITAL TWIN
                         │
                         ▼
                  CURRENT STATE
                         │
                         ▼
              ┌─────────────────────┐
              │ Prediction Engine   │
              └──────────┬──────────┘
                         │
        ┌────────────────┼─────────────────┐
        ▼                ▼                 ▼
   Casualty         Hospital Load      Resource Demand
   Prediction       Prediction         Prediction
        │                │                 │
        └────────────────┼─────────────────┘
                         ▼
                 Risk Aggregation
                         │
                         ▼
                Predictive Analytics
                         │
              ┌──────────┴──────────┐
              ▼                     ▼
        REST API                WebSocket
```

---

## 🧠 Priority 4: AI Decision Intelligence Engine

The **AI Decision Engine** determines the mathematically optimal emergency response action given the disaster state, available resources, hospital capacities, weather, and road conditions. It uses `scipy.optimize.linear_sum_assignment` for global cost optimization.

### Architectural Pipeline
```text
       ┌───────────────────────────────┐
       │   Digital Twin / DB State     │
       └───────────────┬───────────────┘
                       │
                       ▼
       ┌───────────────────────────────┐
       │     Candidate Generator       │
       │  (Route & ETA via OSRM)       │
       └───────────────┬───────────────┘
                       │
                       ▼
       ┌───────────────────────────────┐
       │   Scoring & Optimization      │
       │ (Normalized Criteria / Solver)│
       └───────────────┬───────────────┘
                       │
                       ▼
       ┌───────────────────────────────┐
       │     Explainability Engine     │
       │ (Structured XAI + Ollama LLM) │
       └───────────────┬───────────────┘
                       │
                       ▼
       ┌───────────────────────────────┐
       │   Transaction-Safe Execution  │
       └───────────────────────────────┘
```

---

## 🏗️ Architecture & Technology Stack

### Core Technologies:
- **Backend Framework**: [FastAPI](https://fastapi.tiangolo.com/) (Python 3.10 compatible) with Pydantic v2 and SQLAlchemy 2.0.
- **Database**: PostgreSQL 15 + [PostGIS](https://postgis.net/) Extension.
- **Optimization & Math**: `scipy.optimize` LSA matching solver.
- **Routing Engine**: [OSRM](https://project-osrm.org/) API with automatic road-factored Haversine fallback.
- **AI / LLM Engine**: [Ollama](https://ollama.com/) running `llama3.2:3b`.
- **Frontend**: [React 18/19](https://reactjs.org/), [Vite](https://vitejs.dev/), [Leaflet](https://leafletjs.com/).
- **Messaging & Cache**: Redis 5+ and RabbitMQ.

---

## 🚀 Clean-Clone Local Quickstart

AegisAI is built for complete local development. No Docker, Kubernetes, Nginx, or cloud accounts are required.

### Prerequisites
- **Python**: `3.10` (`python --version`)
- **Node.js**: `v18+` or `v20+` (`node -v`)
- **PostgreSQL**: `17+` with `PostGIS 3+` extension
- **Ollama**: (Optional) `ollama run llama3.2:3b`

---

### Step 1: Database Setup
Connect to your local PostgreSQL instance as a superuser and create the database with PostGIS:
```sql
CREATE DATABASE rescuenet;
\c rescuenet
CREATE EXTENSION IF NOT EXISTS postgis;
```

---

### Step 2: Backend Setup & Migrations

1. **Install Python Dependencies**:
   ```powershell
   pip install -r backend/requirements.txt
   ```

2. **Configure Environment Variables**:
   Copy `.env.example` to `.env` in the project root:
   ```powershell
   Copy-Item .env.example .env
   ```
   *(Ensure `SECRET_KEY`, `POSTGRES_USER`, and `POSTGRES_PASSWORD` match your local PostgreSQL configuration).*

3. **Apply Database Migrations**:
   ```powershell
   cd backend
   alembic upgrade head
   cd ..
   ```

4. **Seed Demonstration Data (Development Only)**:
   ```powershell
   python scripts/seed_demo.py
   ```
   *Seeds test incidents, Sector 17 hazard perimeters, rescue units, hospitals, and demo users.*

5. **Start FastAPI Backend Server**:
   ```powershell
   python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload
   ```
   - REST API & Swagger UI: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
   - Health Probe: [http://127.0.0.1:8000/api/v1/health](http://127.0.0.1:8000/api/v1/health)

---

### Step 3: Frontend Setup & Dev Server

1. **Install Dependencies & Launch Vite Dev Server**:
   ```powershell
   cd frontend
   npm install
   npm run dev
   ```
   - Access Mission Control Dashboard: [http://127.0.0.1:5173](http://127.0.0.1:5173)

---

### Step 4: Quality Assurance & Automated Test Suite

Run the full automated test suite to confirm complete platform integrity:
```powershell
# 1. Run all 324 backend tests (SQLite in-memory test isolation)
pytest backend -q --timeout=30

# 2. Run live PostGIS spatial query test against real PostgreSQL
pytest backend/tests/test_spatial_repository.py -m postgis -v

# 3. Run all 92 frontend Vitest tests
npm --prefix frontend test -- --run

# 4. Verify production bundle build
npm --prefix frontend run build
```

---

## 📄 License
This project is licensed under the MIT License.
