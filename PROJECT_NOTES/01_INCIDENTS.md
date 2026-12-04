# 01. Incidents (Sidebar: 🚨 Incidents)

## 📌 Role & Purpose
**Incidents** AegisAI ka primary operational view hai (`Dashboard.jsx` tab `"INCIDENTS"`). Yeh active disasters ko map aur sidebar list par render karta hai, top rescue units score karta hai, smart dispatch execute karta hai, aur Multi-Agent Blackboard, IAP, aur ICS PDF export triggers expose karta hai.

---

## ⚙️ Backend & Frontend Implementation

### 1. Data Model, Enums & Live Sync
- **Source Files**: `backend/app/modules/incident/models.py`, `enums.py`, `repository.py`, `router.py`, `service.py`
- **`DisasterType` Enum**: `FIRE`, `FLOOD`, `EARTHQUAKE`, `BUILDING_COLLAPSE`, `GAS_LEAK`, `ACCIDENT`, `TSUNAMI`, `HURRICANE`, `PANDEMIC`, `HAZMAT`, `WILDFIRE`, `LANDSLIDE`.
- **`SeverityLevel` Enum**: `LOW`, `MEDIUM`, `HIGH`, `CRITICAL`.
- **`IncidentStatus` Enum**: `ACTIVE`, `RESPONDING`, `MONITORING`, `CONTAINED`, `RESOLVED`, `CANCELLED`.
- **Geospatial Storage**: PostGIS `Geography(POINT, srid=4326)` populated via `WKTElement("POINT(lon lat)", srid=4326)` (with Haversine fallback when PostGIS is unavailable).
- **Real-Time WebSocket & Idempotency**: `POST /api/v1/incidents` checks `Idempotency-Key` / `X-Idempotency-Key` (`idempotency_manager`, 86400s TTL) and broadcasts `INCIDENT_CREATED` / `INCIDENT_UPDATED` on channel `"incidents"`.

### 2. NLP Auto-Discovery Triage (`POST /api/v1/incidents/auto-discover`)
- **Classifier (`backend/app/modules/ai/nlp/classifier.py`)**: `TfidfVectorizer` + `LogisticRegression` trained on 2,880 synthetic template samples (`disaster_nlp_pipeline.joblib`) across 9 classes: `FLOOD`, `FIRE`, `EARTHQUAKE`, `LANDSLIDE`, `CYCLONE`, `BUILDING_COLLAPSE`, `ROAD_ACCIDENT`, `INDUSTRIAL_ACCIDENT`, `OTHER`.
- **Extractor & Geocoder (`extractor.py`, `geocoder.py`, `ollama_extractor.py`)**: Uses Ollama structured extraction (or deterministic NLP + regex fallback) and geocodes `"Sector <N>"` or OpenStreetMap Nominatim coordinates before optionally persisting an `Incident`.

### 3. Map Visualization (`frontend/src/components/Map/DisasterMap.jsx`)
- Har active disaster ke liye ek `<CircleMarker>` aur uske `affected_radius_meters` ka ek shaded `<Circle>` draw hota hai.
- Agar `forecastData.fire_spread` available ho aur `forecasts` layer enabled ho, toh concentric dashed propagation circles (`+5m`, `+15m`, `+30m`, `+60m`) aur downwind spread arrow bhi map par dikhta hai.
- Jab kisi disaster ko select kiya jata hai, `GET /api/v1/incidents/{id}/recommended-teams?limit=5` top 5 scored teams rank karta hai (`SmartDispatchService` + `ResponseScoringService`: `0.40` vehicle + `0.25` distance + `0.25` ETA + `0.10` availability) aur UI top-ranked `#1` team par `🚑 DISPATCH UNIT` button aur OSRM route line dikhata hai.

### 4. Citizen Reporting & Repeated Live Field Feedback (`Sidebar.jsx`, `ReportIncidentModal.jsx`, `IncidentFeedbackPanel.jsx`)
- **Citizen Role Scoping**: `CITIZEN` users have clean access focused on **🚨 Incidents** and **🏥 Resources** (view shelters/hospitals) + **Report Disaster** (`ReportIncidentModal.jsx` → `POST /api/v1/incidents`).
- **Repeated Live Ground Updates (`IncidentFeedbackPanel.jsx`)**: Any authenticated user (`CITIZEN`, `RESPONDER`, etc.) can repeatedly post ground updates (`ESCALATION`, `MEDICAL_NEEDED`, `ROAD_BLOCKED`, `SUPPLY_NEEDED`, `STATUS_UPDATE`, `ALL_CLEAR`) via `POST /api/v1/incidents/{id}/updates`.
- **Human-in-the-Loop Safety & Field Intelligence**:
  - Citizen messages never directly overwrite official `Incident` fields. Instead they feed `FieldIntelligenceService.recompute()` (`GET /api/v1/incidents/{id}/intelligence`), producing a time-decayed weighted snapshot (`confidence`, `advisory_severity`, `blocked_roads`, `requested_vehicles`).
  - **Commander Verification (`✓ Verify` / `✕ Reject`)**: `POST /api/v1/incidents/{id}/updates/{update_id}/verify` (`ADMIN|COMMANDER`).
  - **Escalation Proposals (`EscalationProposal`)**: Threshold bursts auto-generate a `PENDING` proposal resolved only via `POST /api/v1/incidents/{id}/escalations/{proposal_id}/resolve` (`ADMIN|COMMANDER`). *(See [`11_LIVE_FEEDBACK_AND_AI_CALCULATION.md`](./11_LIVE_FEEDBACK_AND_AI_CALCULATION.md) for exact formulas.)*

### 5. Incident Actions in UI
- **Resolve (`✓ Resolve`)**: `PUT /api/v1/incidents/{id}` (`ADMIN|COMMANDER|DISPATCHER`) — automatically calls `AIDecisionRepository.expire_pending_for_incident()` so leftover `REVIEW_REQUIRED` AI proposals expire immediately.
- **AI Incident Action Plan (`🤖 IAP`)**: `POST /api/v1/agents/incident/{id}/iap` -> `IncidentActionPlanModal.jsx` (cites verified/advisory `[Update #ID]` reports).
- **Multi-Agent Blackboard**: `POST /api/v1/agents/blackboard/{id}/run` -> `BlackboardModal.jsx` (includes `[FieldIntelligence]` card).
- **ICS-201/204 PDF Report**: `GET /api/v1/incidents/{id}/report.pdf` -> ReportLab binary PDF (`reportlab` + `pypdf`) with vector map sketch, Field Intelligence summary & SHA-256 audit hash.
