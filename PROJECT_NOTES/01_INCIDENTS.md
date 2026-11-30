# 01. Incidents (Navbar: 🚨 Incidents)

## 📌 Role & Purpose
**Incidents** AegisAI ka primary operational view hai. Yeh shahar ke sabhi ongoing emergencies (Disasters) ko display karta hai, unka severity analysis karta hai, aur instant smart dispatching enable karta hai.

---

## ⚙️ How It Works (Technical Implementation)

### 1. Data Ingestion & Live State
- **Database Model**: `backend/app/modules/incident/models.py` (`Incident` table with PostGIS geospatial coordinates).
- **Statuses**: `REPORTED` &rarr; `VERIFIED` &rarr; `ACTIVE` &rarr; `RESPONDING` &rarr; `CONTAINED` &rarr; `RESOLVED`.
- **Severity Levels**: `LOW`, `MEDIUM`, `HIGH`, `CRITICAL`.
- **Real-Time Sync**: Har incident create/update hone par FastAPI WebSocket (`/ws/v1/stream`) channel `incidents` par live broadcast karta hai. Frontend bina page reload kiye markers update karta hai.

### 2. Natural Language Incident Classification (NLP Pipeline)
- **Source File**: `backend/app/modules/ai/nlp/classifier.py` & `extractor.py`
- Jab citizen report ya emergency dispatch message aata hai (e.g., *"Cylinder blast on 2nd floor, fire spreading fast"*):
  1. **Scikit-Learn NLP Pipeline** (`disaster_nlp_pipeline.joblib`) text ko vectorize karta hai (TF-IDF).
  2. Text ko 9 classes mein classify karta hai: `FIRE`, `FLOOD`, `EARTHQUAKE`, `HAZMAT`, `GAS_LEAK`, `BUILDING_COLLAPSE`, `MEDICAL`, `TRAFFIC_ACCIDENT`, `STORM`.
  3. Location Extractor (`geocoder.py`) text se street, landmark, sector identify karta hai aur latitude/longitude pin karta hai.

### 3. Hazard Envelope & Geospatial Impact Radius
- Har incident ka ek dynamic **affected radius** hota hai (e.g. 500m to 5000m).
- Map par yeh concentric danger circles (Evacuation zones, Immediate impact, Perimeter warning) ke roop mein render hota hai Leaflet.js ke dwara.
- `IncidentIntelligenceAgent` calculate karta hai ki is radius ke andar kitni population trapped hai aur kitne infrastructure points (hospitals/schools) threat mein hain.

### 4. Smart One-Click Dispatching
- Incident card par click karne par commander ko:
  - Nearest available vehicles
  - Recommended vehicle types
  - Estimated travel time via OSRM
  - Seedha dispatch trigger button milta hai.
