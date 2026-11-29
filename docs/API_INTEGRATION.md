# 📡 AegisAI — API Integration Specification

This document details the standardized REST API contracts between the FastAPI backend and React frontend.

---

## 1. Authentication & Identity Management

### `POST /api/v1/auth/login`
- **Method**: `POST`
- **Auth**: Public / Rate-limited (20/min)
- **Request Body (JSON)**:
  ```json
  {
    "email": "commander@aegis.local",
    "password": "<USER_PASSWORD>"
  }
  ```
- **Response (`ApiResponse[TokenResponse]`)**:
  ```json
  {
    "success": true,
    "status_code": 200,
    "message": "Login successful.",
    "data": {
      "access_token": "eyJhbGciOi...",
      "refresh_token": "eyJhbGciOi...",
      "token_type": "bearer",
      "user_id": 1,
      "email": "commander@aegis.local",
      "role": "COMMANDER",
      "expires_in_minutes": 60
    }
  }
  ```

### `POST /api/v1/auth/refresh`
- **Method**: `POST`
- **Auth**: Public
- **Request Body**:
  ```json
  {
    "refresh_token": "eyJhbGciOi..."
  }
  ```
- **Response**: Returns renewed `TokenResponse` pair.

### `GET /api/v1/auth/me`
- **Method**: `GET`
- **Auth**: Bearer Token required
- **Response (`ApiResponse[UserProfileResponse]`)**:
  ```json
  {
    "success": true,
    "status_code": 200,
    "message": "Profile retrieved successfully.",
    "data": {
      "id": 1,
      "name": "Commander Alpha",
      "email": "commander@aegis.local",
      "role": "COMMANDER",
      "is_active": true,
      "created_at": "2026-08-20T10:00:00Z",
      "updated_at": "2026-08-20T10:00:00Z"
    }
  }
  ```

---

## 2. Incident & Disaster Management

### `GET /api/v1/incidents`
- **Method**: `GET`
- **Query Parameters**:
  - `page` (int, default: 1)
  - `page_size` (int, default: 50)
  - `status` (string, optional: `ACTIVE`, `CONTAINED`, `RESOLVED`)
  - `type` (string, optional: `FIRE`, `FLOOD`, `EARTHQUAKE`, etc.)
  - `severity` (string, optional: `LOW`, `MEDIUM`, `HIGH`, `CRITICAL`)
- **Response (`ApiResponse.paginated`)**:
  ```json
  {
    "success": true,
    "status_code": 200,
    "message": "Retrieved 6 incidents.",
    "data": {
      "items": [
        {
          "id": 1,
          "title": "Industrial Chemical Fire - Docklands",
          "disaster_type": "FIRE",
          "severity": "CRITICAL",
          "status": "ACTIVE",
          "latitude": 37.7749,
          "longitude": -122.4194,
          "created_at": "2026-09-01T12:00:00Z"
        }
      ],
      "total": 6,
      "page": 1,
      "page_size": 50,
      "pages": 1
    }
  }
  ```

### `GET /api/v1/incidents/{id}/recommended-teams`
- **Method**: `GET`
- **Query Parameters**: `limit` (int, default: 5)
- **Response**:
  ```json
  {
    "success": true,
    "status_code": 200,
    "data": {
      "disaster_id": 1,
      "recommended": {
        "team_id": 2,
        "team_name": "Hazmat Heavy Response 4",
        "vehicle_type": "HAZMAT_TRUCK",
        "members": 6,
        "status": "AVAILABLE",
        "distance_km": 4.2,
        "eta_minutes": 8.5,
        "score": 94.2,
        "route_geometry": { ... }
      },
      "all_teams": [ ... ],
      "reason": "Optimal vehicle capability match and shortest transit ETA."
    }
  }
  ```

---

## 3. Mission & Resource Assignments

### `POST /api/v1/assignments`
- **Method**: `POST`
- **Auth**: `ADMIN`, `COMMANDER`, `DISPATCHER`
- **Request Body**:
  ```json
  {
    "incident_id": 1,
    "team_id": 2,
    "notes": "Immediate deployment to chemical sector A."
  }
  ```
- **Response**: `ApiResponse[AssignmentResponse]` with state `ASSIGNED` / `DISPATCHED`.

### `PUT /api/v1/assignments/{id}/status`
- **Method**: `PUT`
- **Auth**: `ADMIN`, `COMMANDER`, `DISPATCHER`, `RESPONDER`
- **Request Body**:
  ```json
  {
    "status": "EN_ROUTE"
  }
  ```
- **Lifecycle Sequence**: `ASSIGNED` ➔ `DISPATCHED` ➔ `EN_ROUTE` ➔ `ARRIVED` ➔ `COMPLETED`.

### `GET /api/v1/missions`
- **Method**: `GET`
- **Query Parameters**: `active_only` (bool, default: false)
- **Response**: Returns aggregated nested payload with disaster, team, live ETA, and route geometry.

---

## 4. Facilities & Resources

### `GET /api/v1/hospitals`
- **Method**: `GET`
- **Response**: List of hospitals including total beds, available beds, ICU occupancy, and ER capacity.

### `GET /api/v1/resources/shelters`
- **Method**: `GET`
- **Response**: List of shelters with max capacity, current occupants, and pet-friendly flags.

### `GET /api/v1/resources/teams`
- **Method**: `GET`
- **Response**: List of rescue teams with vehicle equipment, crew size, and availability status.

---

## 5. Digital Twin Simulation & Replay Flight Recorder

All simulation replay endpoints are restricted to `ADMIN` and `COMMANDER` roles. Requests from `CITIZEN`, `RESPONDER`, or `DISPATCHER` roles return `403 Forbidden`.

### `GET /api/v1/simulation/replay/history`
- **Method**: `GET`
- **Auth**: Restricted to `ADMIN` and `COMMANDER` (403 for other roles)
- **Query Parameters**:
  - `limit` (int, default: 50, ge: 1, le: 500)
- **Response (`ApiResponse[list[dict]]`)**:
  ```json
  {
    "success": true,
    "status_code": 200,
    "message": "Retrieved 5 replay timeline snapshots (0.178 MB used).",
    "data": [
      {
        "tick": 5,
        "timestamp": "2026-11-28T07:59:59.557824+00:00",
        "random_seed": 42,
        "active_disasters_count": 1,
        "safe_citizens": 141,
        "endangered_citizens": 1,
        "evacuating_citizens": 6,
        "injured_citizens": 1,
        "rescued_citizens": 1,
        "weather_summary": "CLEAR (21.16C, 13.2km/h)",
        "traffic_summary": "congestion x1.13 (44.2km/h avg)",
        "events_count": 10,
        "damaged_buildings": 0,
        "active_incidents": 1,
        "checkpoint_name": null,
        "summary": {
          "safe_citizens": 141,
          "endangered_citizens": 1,
          "injured_citizens": 1,
          "damaged_buildings": 0,
          "active_incidents": 1,
          "evacuating_citizens": 6,
          "rescued_citizens": 1
        }
      }
    ]
  }
  ```

### `GET /api/v1/simulation/replay/tick/{target_tick}`
- **Method**: `GET`
- **Auth**: Restricted to `ADMIN` and `COMMANDER` (403 for other roles)
- **Path Parameters**:
  - `target_tick` (int, required) — Historical tick number to inspect
- **Response (`ApiResponse[dict]`)**:
  ```json
  {
    "success": true,
    "status_code": 200,
    "message": "Replay state at tick 1 retrieved.",
    "data": {
      "tick": 1,
      "timestamp": "2026-11-28T07:59:59.283820+00:00",
      "random_seed": 42,
      "active_disasters_count": 1,
      "safe_citizens": 141,
      "endangered_citizens": 9,
      "evacuating_citizens": 0,
      "injured_citizens": 0,
      "rescued_citizens": 0,
      "weather_summary": "CLEAR (22.29C, 12.38km/h)",
      "traffic_summary": "congestion x1.07 (46.7km/h avg)",
      "events_count": 10,
      "damaged_buildings": 0,
      "active_incidents": 1,
      "checkpoint_name": null,
      "summary": {
        "safe_citizens": 141,
        "endangered_citizens": 9,
        "injured_citizens": 0,
        "damaged_buildings": 0,
        "active_incidents": 1,
        "evacuating_citizens": 0,
        "rescued_citizens": 0
      },
      "state_snapshot": {
        "tick_count": 1,
        "active_disasters_count": 1,
        "total_citizens": 150,
        "safe_citizens": 141,
        "endangered_citizens": 9,
        "evacuating_citizens": 0,
        "injured_citizens": 0,
        "rescued_citizens": 0,
        "weather": {
          "condition": "CLEAR",
          "temperature_celsius": 22.29,
          "wind_speed_kmh": 12.38
        },
        "traffic": {
          "road_congestion_factor": 1.07,
          "average_speed_kmh": 46.7,
          "blocked_roads_count": 0
        },
        "buildings": [ ... ],
        "roads": [ ... ],
        "citizens": [ ... ],
        "recent_events": [ ... ]
      }
    }
  }
  ```
- **404 Behavior (Missing / Out-of-Range Tick)**:
  When querying a tick that does not exist in the ring buffer history or before ticks have been recorded, the endpoint raises a `404 Not Found`:
  ```json
  {
    "detail": "No replay snapshot found for tick 999. Available tick range: [1, 50]."
  }
  ```

### `POST /api/v1/simulation/replay/checkpoint`
- **Method**: `POST`
- **Auth**: Restricted to `ADMIN` and `COMMANDER` (403 for other roles)
- **Request Body (JSON)**:
  ```json
  {
    "name": "Sector 17 Surge"
  }
  ```
- **Response (`ApiResponse[dict]`)**:
  - **Status Code**: `201 Created`
  ```json
  {
    "success": true,
    "status_code": 201,
    "message": "Checkpoint 'Sector 17 Surge' created at tick 3.",
    "data": {
      "name": "Sector 17 Surge",
      "tick": 3,
      "timestamp": "2026-11-28T07:59:59.553912+00:00"
    }
  }
  ```

### `GET /api/v1/simulation/replay/checkpoints`
- **Method**: `GET`
- **Auth**: Restricted to `ADMIN` and `COMMANDER` (403 for other roles)
- **Response (`ApiResponse[list[dict]]`)**:
  ```json
  {
    "success": true,
    "status_code": 200,
    "message": "Retrieved named checkpoints.",
    "data": [
      {
        "name": "Sector 17 Surge",
        "tick": 3,
        "timestamp": "2026-11-28T07:59:59.553912+00:00",
        "summary": {
          "safe_citizens": 142,
          "endangered_citizens": 1,
          "injured_citizens": 1,
          "damaged_buildings": 0,
          "active_incidents": 1,
          "evacuating_citizens": 5,
          "rescued_citizens": 1
        }
      }
    ]
  }
  ```

### `GET /api/v1/simulation/replay/stats`
- **Method**: `GET`
- **Auth**: Restricted to `ADMIN` and `COMMANDER` (403 for other roles)
- **Response (`ApiResponse[dict]`)**:
  ```json
  {
    "success": true,
    "status_code": 200,
    "message": "Replay memory stats retrieved.",
    "data": {
      "current_snapshots": 50,
      "max_snapshots": 200,
      "bytes_per_snapshot_approx": 31500,
      "total_memory_bytes_approx": 1575000,
      "total_memory_mb": 1.502,
      "serialized_memory_mb_approx": 1.5,
      "heap_memory_mb_approx": 7.36,
      "measurement_notes": "Measured with tracemalloc: 200 snapshots consume 29.43 MB real heap vs 6.01 MB serialized JSON (150.7 KB vs 30.8 KB per snapshot).",
      "oldest_tick": 1,
      "newest_tick": 50,
      "named_checkpoints_count": 1
    }
  }
  ```

---

## 7. Phase 5 Advanced & Demo-Grade Endpoints

### 7.1 Hazard-Aware Evacuation Routing
#### `GET /api/v1/disasters/{disaster_id}/route-to-rescue-team/{team_id}`
- **Method**: `GET`
- **Auth**: Authenticated (`ADMIN`, `COMMANDER`, `DISPATCHER`, `RESPONDER`, `CITIZEN`; 401 unauthenticated)
- **Description**: Returns OSRM or Haversine route between disaster and rescue team with real-time hazard envelope avoidance and dynamic road obstruction evaluation.
- **Additive Fields**:
  - `route_status` (`string`): `"clear"` (direct route clear), `"rerouted"` (direct route obstructed by hazard/road, safe lateral detour computed), `"no_safe_route"` (all routes obstructed), or `"unverified"` (fallback).
  - `avoided_hazards` (`int`): Count of intersected hazard boundaries successfully circumnavigated.
  - `extra_distance_m` (`float`): Additional travel distance required by detour in meters.
  - `extra_eta_s` (`int`): Additional travel time required by detour in seconds.
  - `blocked_road_count` (`int`): Number of blocked road segments currently detected along path.
  - `original_route_geometry` (`list[list[float]]`): The original direct geometry (drawn in red dashed line on map when `route_status === "rerouted"`).
- **Sample Response**:
  ```json
  {
    "success": true,
    "status_code": 200,
    "message": "Detour route computed avoiding active hazard envelope.",
    "data": {
      "distance_meters": 3450.0,
      "duration_seconds": 380,
      "geometry": [[30.7420, 76.7850], [30.7510, 76.7920], [30.7399, 76.7830]],
      "route_status": "detour",
      "avoided_hazards": 1,
      "extra_distance_m": 1250.0,
      "extra_eta_s": 150,
      "blocked_road_count": 1,
      "original_route_geometry": [[30.7420, 76.7850], [30.7399, 76.7830]]
    }
  }
  ```

### 7.2 ICS Incident Action Plan & Briefing PDF Report
#### `GET /api/v1/incidents/{incident_id}/report.pdf` (Alias: `/api/v1/disasters/{incident_id}/report.pdf`)
- **Method**: `GET`
- **Auth**: Bearer Token required (`ADMIN`, `COMMANDER`, `DISPATCHER` only; `CITIZEN` and `RESPONDER` return 403 Forbidden)
- **Response**: Binary PDF (`application/pdf`) with `Content-Disposition: attachment; filename="incident_{id}_report.pdf"`
- **Included Sections**:
  - **ICS-201 Incident Briefing:** Incident overview, command objectives, situation summary, map location.
  - **ICS-204 Assignment List:** Dispatched rescue units, operational assignments, and resource status.
  - **Vector Site Sketch:** Programmatically rendered drawing displaying hazard center, perimeter boundary, and relative positions of hospitals and teams.
  - **Tamper-Evidence Stamp:** SHA-256 cryptographic hash of the incident's audit log chain printed in the document footer.

### 7.3 Multi-Agent Coordination Blackboard
#### `POST /api/v1/agents/blackboard/{incident_id}/run`
- **Method**: `POST`
- **Auth**: Bearer Token required (`ADMIN`, `COMMANDER`, `DISPATCHER`)
- **Description**: Executes a deterministic deliberation round across Dispatcher, Medical, Geospatial, and Commander agents over the incident blackboard.
- **Sample Response (`ApiResponse[BlackboardRunResponse]`)**:
  ```json
  {
    "success": true,
    "status_code": 200,
    "message": "Multi-agent blackboard round executed successfully.",
    "data": {
      "incident_id": 1,
      "round_number": 1,
      "proposed_decision_id": 42,
      "status": "SUCCESS",
      "messages": [
        {
          "id": 1,
          "incident_id": 1,
          "agent_name": "DispatcherAgent",
          "round_number": 1,
          "message_type": "RESOURCE_PROPOSAL",
          "status": "PROPOSED",
          "content": {
            "selected_team_id": 1,
            "team_name": "Sector 17 Fire Engine 1",
            "team_type": "FIRE_TRUCK",
            "distance_km": 1.4,
            "estimated_eta_seconds": 240,
            "assignment_score": 0.94,
            "solver_method": "scipy_lsa",
            "rationale": "Hungarian bipartite matching selected Sector 17 Fire Engine 1 at 1.4 km."
          }
        },
        {
          "id": 2,
          "incident_id": 1,
          "agent_name": "MedicalAgent",
          "round_number": 1,
          "message_type": "MEDICAL_ASSESSMENT",
          "status": "VERIFIED",
          "content": {
            "recommended_hospital_id": 1,
            "hospital_name": "PGIMER Level-1 Trauma",
            "available_beds": 120,
            "available_icu": 18,
            "capacity_status": "OPTIMAL",
            "rationale": "Selected PGIMER Level-1 Trauma with 18 available ICU beds."
          }
        },
        {
          "id": 3,
          "incident_id": 1,
          "agent_name": "GeospatialAgent",
          "round_number": 1,
          "message_type": "GEOSPATIAL_ANALYSIS",
          "status": "WARNING",
          "content": {
            "hazard_radius_meters": 850.0,
            "blocked_roads_detected": 1,
            "safe_ingress_corridor": "Corridor-Alpha-45deg",
            "detour_required": true,
            "rationale": "Hazard perimeter assessed at 850m. Ingress routing designated along Corridor-Alpha-45deg."
          }
        },
        {
          "id": 4,
          "incident_id": 1,
          "agent_name": "CommanderAgent",
          "round_number": 1,
          "message_type": "COMMAND_SYNTHESIS",
          "status": "SYNTHESIZED",
          "content": {
            "proposed_decision_id": 42,
            "proposed_decision_uuid": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
            "selected_team_id": 1,
            "receiving_hospital_id": 1,
            "conflict_resolutions": [
              "Hazard envelope intersects direct transit: enforced tactical detour via Corridor-Alpha-45deg."
            ],
            "directive": "Deploy Sector 17 Fire Engine 1 via Corridor-Alpha-45deg; transport triage to PGIMER Level-1 Trauma.",
            "status": "REVIEW_REQUIRED"
          }
        }
      ]
    }
  }
  ```

#### `GET /api/v1/agents/blackboard/{incident_id}/messages`
- **Method**: `GET`
- **Auth**: Bearer Token required (`ADMIN`, `COMMANDER`, `DISPATCHER`)
- **Description**: Returns all chronological deliberation messages posted to the incident blackboard across all rounds.

### 7.4 Offline Idempotent Mutation Headers
Any mutating API request (`POST /api/v1/incidents`, `POST /api/v1/assignments`) accepts client-generated idempotency tokens:
- **Headers Supported**: `Idempotency-Key` or `X-Idempotency-Key` (`UUIDv4`)
- **Behavior**:
  - **Initial Request**: Processed normally, returns HTTP 201 Created and persists response in Redis/in-memory LRU cache with 300s TTL.
  - **Duplicate/Replayed Request**: Detected via cached key; returns HTTP 200 OK with the original cached response payload and message `"Returning previously reported incident (idempotent duplicate)."`. Prevents duplicate database entities during offline field queue replay.


