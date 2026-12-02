# 08. Resources (Sidebar: 🏥 Resources)

## 📌 Role & Purpose
**Resources** tab (`ResourcesPanel.jsx`) emergency response infrastructure ka live inventory panel hai jo **Hospitals**, **Relief Shelters**, aur **Rescue Fleet Teams** display karta hai.

---

## ⚙️ How It Works (Technical Implementation)

### 1. Hospital Network (`backend/app/modules/hospital/`)
- **Endpoints**: `GET /api/v1/hospitals`, `GET /hospitals/{id}`, `POST|PUT /hospitals` (`ADMIN|COMMANDER`), `DELETE` (`ADMIN`), `GET /hospitals/{id}/capacity`, `PATCH /hospitals/{id}/capacity` (`ADMIN|COMMANDER|MEDIC`).
- **Tracked Fields**: `total_beds`, `available_beds`, `icu_capacity`, `available_icu`, `oxygen_available`, `blood_bank_available`, `trauma_level`, `is_operational`, aur PostGIS `location` (`find_nearest_with_icu` supports `ST_DWithin` + Haversine fallback).
- `ResourcesPanel.jsx` facility occupancy progress bars render karta hai; `oxygen_available`/`blood_bank_available`/`trauma_level` details map popups aur Medevac modal mein use hoti hain.

### 2. Evacuation Shelters (`backend/app/modules/resource/models.py` — `Shelter`)
- **Endpoints**: `GET /api/v1/resources/shelters`, `POST|PUT` (`ADMIN|COMMANDER`), `DELETE` (`ADMIN`).
- **Tracked Fields**: `capacity > 0`, `0 <= current_occupancy <= capacity` (validated in `ResourceService.update_shelter`), PostGIS `location`.
- *(Note: `ResourcesPanel.jsx` checks `s.is_open !== false` while `DisasterMap.jsx` checks `shelter.is_active` for display badges.)*

### 3. Rescue Fleet Teams (`backend/app/modules/resource/models.py`, `enums.py`)
- **Endpoints**: `GET /api/v1/resources/teams`, `POST` (`ADMIN|COMMANDER`), `PUT` (`ADMIN|COMMANDER|DISPATCHER`), `DELETE` (`ADMIN`).
- **`VehicleType` Enum**: `AMBULANCE`, `FIRE_TRUCK`, `RESCUE_VAN`, `HELICOPTER`, `BOAT`, `CRANE_TRUCK`, `HAZMAT_UNIT`, `COMMAND_VEHICLE`.
- **`TeamStatus` Enum**: `AVAILABLE`, `DISPATCHED`, `ON_SCENE`, `RETURNING`, `MAINTENANCE`, `STANDBY`.
- Tracked fields: `team_name`, `vehicle_type`, `members`, `status`, `latitude`, `longitude`.
