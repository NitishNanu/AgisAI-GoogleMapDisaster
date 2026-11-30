# 07. Analytics (Navbar: 📊 Analytics)

## 📌 Role & Purpose
**Analytics** emergency management headquarters ka operational performance evaluation suite hai. Yeh mission response times, casualty survival ratios, resource utilization, aur incident resolution telemetry track karta hai.

---

## ⚙️ How It Works (Technical Implementation)

### 1. Key Performance Indicators (KPIs)
- **Source File**: `backend/app/modules/analytics/service.py`
- **Mean Time to Dispatch (MTTD)**: Incident report hone se pehli rescue team dispatch hone tak ka time (Target: < 2 mins).
- **Mean Time to Arrival (MTTA)**: Dispatch se scene par gaadi pahunchne tak ka time (Target: < 8 mins).
- **Casualty Evacuation Rate**: Per hour kitne percent critical patients safely hospital transfer hue.
- **Fleet Utilization Rate**: Active deployment vs. idle reserve ratio.

### 2. After-Action Review (AAR) Automated Reporting
- Jab koi disaster resolve hota hai (status `RESOLVED`), system ek comprehensive **AAR Report** compile karta hai:
  - Total duration of operation.
  - Number of missions launched and completed.
  - Response timeline breakdown (Report &rarr; Dispatch &rarr; Arrival &rarr; Containment).
  - Deviations and anomalies detected (e.g., road delays, hospital redirects).
- Exportable to PDF and ICS formats for administrative debriefings.

### 3. Historical Incident Trends & Heatmaps
- City-wide spatial clustering (K-Means / DBSCAN density points) identify karta hai ki kaunse areas mein recurrent fire ya flood vulnerability zyada hai, taaki future resource depots strategically locate kiye ja sakein.
