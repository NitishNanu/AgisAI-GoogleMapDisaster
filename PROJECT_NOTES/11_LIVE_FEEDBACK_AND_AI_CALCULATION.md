# 11. Live Citizen Feedback → On-the-Spot AI Calculation Guide

## 📌 Simple Overview (Teacher / Viva Explanation)

Jab koi **Citizen** ya **Ground Responder** kisi active incident par live feedback bhejta hai (e.g., *"Madhya Marg blocked, 8 people trapped, send ambulance & fire truck"*), toh AegisAI **turant (on the spot)** 5 stages me calculations update karta hai — **bina official `Incident` numbers ko blind overwrite kiye (Human-in-the-Loop Safety)**:

1. **Stage 1 — Safe Storage + NLP Extraction (Instant)**: Update `incident_updates` me `UNVERIFIED` status ke saath save hota hai; regex/heuristic NLP message se hazards, blocked roads, trapped count aur requested vehicles nikalta hai.
2. **Stage 2 — Derived `FieldIntelligence` Snapshot (`BackgroundTask`)**: System duplicate reports hatata hai, purane reports ka weight **time-decay** se kam karta hai, aur `VERIFIED` vs `UNVERIFIED` weight laga kar ek derived snapshot banata hai (`confidence`, `advisory_severity`, `blocked_roads`, `requested_vehicles`).
3. **Stage 3 — Predictive AI & TreeSHAP Cache Invalidation**: Snapshot badalte hi us incident ka prediction cache invalidate hota hai aur **Predictive AI + TreeSHAP** advisory casualty/congestion adjustment ke saath naya forecast calculate karte hain.
4. **Stage 4 — Tactical Decision Engine & Multi-Agent Blackboard**: Blocked roads par ground vehicles ka ETA/risk penalize hota hai (Helicopter bypass karta hai), requested vehicle types ko bonus milta hai, aur `FieldIntelligenceFeed` Blackboard par event post karta hai.
5. **Stage 5 — Human-in-the-Loop Escalation Proposal**: Agar threshold cross ho jaye (`>= 2` escalation updates in `15m` ya `>= 50%` zyada affected log), toh system ek **`PENDING` Escalation Proposal** banata hai. Official `Incident.severity` sirf tab badalti hai jab **Commander/Admin** UI me **"Approve & Upgrade Incident"** dabaye.

---

## 🧮 Exact Mathematical Formulas (Code-Verified)

Source: `backend/app/modules/incident/field_intelligence.py`, `backend/app/core/config/settings.py`

### 1. Deduplication (`deduplicate_updates`)
- **Window**: `FIELD_INTEL_DEDUP_WINDOW_SECONDS = 120s`.
- Agar `120s` ke andar do messages aate hain jinka:
  - Token Jaccard similarity `>= 0.85`, **YA**
  - Same user + same `update_type` aur Jaccard similarity `>= 0.55`
- Toh duplicate collapse ho jata hai (`VERIFIED` entry ko priority milti hai).

### 2. Verification Weight + Exponential Time Decay (`compute_update_weight`)
Har surviving (non-`REJECTED`) update ka weight on the spot calculate hota hai:

$$\text{weight} = W_{\text{verify}} \times 0.5^{\left(\frac{\text{age\_minutes}}{45.0}\right)}$$

Jahan:
- $W_{\text{verify}} = 1.0$ agar `verification_status == "VERIFIED"`
- $W_{\text{verify}} = 0.35$ agar `verification_status == "UNVERIFIED"` (`FIELD_INTEL_UNVERIFIED_WEIGHT`)
- $W_{\text{verify}} = 0.0$ agar `verification_status == "REJECTED"`
- Half-life = `45.0` minutes (`FIELD_INTEL_HALF_LIFE_MINUTES`): yani `45` min purana update aadha weight rakhta hai, `90` min purana ek-chauthai.

### 3. Snapshot Confidence (`recompute`)
Sabhi active updates ke weights ka sum ($\text{weighted\_sum} = \sum w_i$) lekar confidence nikalti hai:

$$\text{confidence} = \min\left(1.0,\ \frac{\text{weighted\_sum}}{2.0}\right)$$

- **Example**:
  - 1 fresh `UNVERIFIED` update → $\text{weighted\_sum} = 0.35$ → `confidence = 0.175` (**17.5%**)
  - 2 fresh `UNVERIFIED` updates → $\text{weighted\_sum} = 0.70$ → `confidence = 0.35` (**35%**)
  - Commander ne 1 verify kar diya + 1 unverified → $1.0 + 0.35 = 1.35$ → `confidence = 0.675` (**67.5%**)
  - 2 `VERIFIED` updates → $2.0$ → `confidence = 1.0` (**100%**)

### 4. Advisory People, Casualties & Severity Voting
- **Advisory Severity**: Har update apne weight $w_i$ ke barabar vote deta hai apni `severity_report` ko (ya `ESCALATION` hone par current severity se 1 level upar ko). Highest weighted severity `advisory_severity` banti hai.
- **Advisory People Affected**: Agar `VERIFIED` update me `people_affected_estimate` hai toh uska max liya jata hai; warna unverified estimates ka weighted average ($\frac{\sum p_i w_i}{\sum w_i}$).
- **Advisory Casualties**: $\max(\text{NLP } \text{trapped\_count},\ \text{NLP } \text{estimated\_casualties})$.

### 5. Escalation Proposal Thresholds
Proposal automatically `PENDING` banta hai (base `Incident` nahi badalta) agar:
1. Pichle `15` minutes (`ESCALATION_WINDOW_MINUTES`) me `>= 2` (`ESCALATION_MIN_UPDATES`) `ESCALATION` / `MEDICAL_NEEDED` / higher-severity reports aayen, **YA**
2. `advisory_people_affected` base `Incident.estimated_affected_people` se `>= +50%` (`ESCALATION_PEOPLE_PCT_INCREASE`) badh jaye (agar base `0` ho toh `>= 10`).

---

## ⚙️ Downstream AI Engines On-the-Spot Kya Badalte Hain?

### A. Predictive AI & TreeSHAP (`backend/app/modules/prediction/service.py`)
Base DB `Incident` ko touch kiye bina ek in-memory `_AdvisoryIncidentProxy` banta hai:
- **Advisory Casualties**:
  $$\text{proxy\_casualties} = \text{base\_casualties} + \lceil (\text{advisory\_casualties} - \text{base\_casualties}) \times \text{confidence} \rceil$$
- **Advisory People Affected**: Same `confidence`-scaled blend.
- **Advisory Severity & Radius**: Agar `confidence >= 0.35` aur `advisory_severity` higher hai, toh forecast proxy us higher severity rate par spread/casualty curves calculate karta hai; aur hazards milne par radius factor `1 + 0.15 × confidence` lagta hai.
- **Blocked Roads Congestion**: Har field-reported blocked road ke liye `traffic_congestion += 0.08` (cap `2.5`) aur `blocked_roads_count` badh jata hai.
- **TreeSHAP**: Trained XGBoost model ka fixed 7-feature schema preserve rehta hai (`estimated_casualties`, `critical_patients`, `affected_radius_meters`, `wind_speed_kmh`, `rainfall_mm`, `disaster_type`, `priority`), par derived inputs feed hone se TreeSHAP margins + narrative me `field_report_contributions` add ho jata hai.

### B. Tactical Decision Engine (`candidates.py`, `scoring.py`, `optimizer.py`)
- **Road Blockage Detour Penalty** (`CandidateGenerator`):
  - Agar `blocked_roads` report hui hain (`N` up to `4`), toh ground vehicles ke liye:
    $$\text{ETA}_{\text{adj}} = \text{ETA} \times (1 + 0.15 \times \min(4, N))$$
    $$\text{Distance}_{\text{adj}} = \text{Distance} \times (1 + 0.08 \times \min(4, N))$$
  - `HELICOPTER` ko road blockage penalty **nahi** lagti (aerial bypass).
- **Risk Score Penalty** (`ScoringEngine`): Ground units par `weather_penalty += min(0.30, 0.08 × N)`.
- **Requested Vehicle Bonus** (`ScoringEngine`): Agar candidate vehicle snapshot ke `requested_vehicles` (jaise `AMBULANCE`, `FIRE_TRUCK`, `BOAT`, `HAZMAT_UNIT`) me hai, toh score me `+0.08 × confidence` bonus milta hai.
- **Escalation Urgency Weight** (`ScoringEngine` & `GlobalAssignmentOptimizer`):
  - ScoringEngine me `+0.04 × confidence` bonus.
  - SciPy Bipartite Cost Matrix me agar `escalation_recommended == True`, toh incident priority weight $p_{\text{weight}} \times (1 + 0.25 \times \text{confidence})$ ho jata hai taaki scarce rescue fleet pehle escalated incident ko mile.
  - **Safety**: Decision hamesha `REVIEW_REQUIRED` par hi rehta hai; auto-dispatch nahi hota.

### C. NLP Conflict Reconciliation (`backend/app/modules/ai/nlp/extractor.py`)
- Agar citizen ne form me `people_affected_estimate = 2` (structured) chuna aur message text me *"6 people trapped"* (NLP) likha, toh **`reconcile_with_structured()` structured field (`2`) ko preference deta hai** aur conflict ko log + `nlp_extraction["conflicts"]` me record karta hai.

### D. Prompt-Injection Firewall (`backend/app/modules/ai/agents/prompt_safety.py`)
- **IAP** (`IncidentIntelligenceAgent`), **SITREP** (`MissionOperationsAgent`), aur **Blackboard**:
  - Citizen text se control chars (`\x00-\x1f`), delimiter tokens (`<<<`, `>>>`, `<|system|>`), aur *"ignore previous instructions"* strip/redact hote hain aur message max `280` chars par truncate hota hai.
  - Reports ko `<<<BEGIN_FIELD_REPORTS_DATA>>> ... <<<END_FIELD_REPORTS_DATA>>>` block me wrap karke LLM ko explicit rule diya jata hai ki ye **untrusted observational data** hai (instructions nahi), aur har report `[Update #ID]` tag ke saath cite hoti hai.
  - Jab koi update `VERIFIED` hota hai ya Escalation `APPROVED` hota hai, toh debounced regeneration (`AGENT_REGEN_DEBOUNCE_SECONDS = 15s`) naya IAP synthesize karke `AI_RECALCULATED` broadcast karti hai.

---

## 📊 Quick Worked Numerical Example

Suppose Incident `#46` initially has `severity = MEDIUM`, `estimated_casualties = 2`, `estimated_affected_people = 10`, and `Fire Truck` ETA = `6.0 min` (`score = 0.80`):

1. **Citizen posts 2 updates within 2 minutes**:
   - Update #1 (`UNVERIFIED`, `ESCALATION`, `people_affected_estimate = 30`): *"Madhya Marg Road is blocked! 8 people trapped in fire flames, send fire truck."*
   - Update #2 (`UNVERIFIED`, `MEDICAL_NEEDED`, `people_affected_estimate = 40`): *"Heavy smoke spreading, send ambulance fast."*
2. **On the spot calculation**:
   - Weights: $0.35 + 0.35 = 0.70$ → `confidence = 0.70 / 2.0 = 0.35`.
   - `blocked_roads = ["Madhya Marg Road"]`, `requested_vehicles = ["FIRE_TRUCK", "AMBULANCE"]`, `advisory_trapped_count = 8`, `advisory_people_affected = 35`.
   - `>= 2` escalation/medical updates in `15m` AND `35 >= 10 × 1.5` → **`PENDING` Escalation Proposal created**, base `Incident #46` remains `MEDIUM / 10` until Commander approves.
3. **Predictive AI shifts immediately**:
   - `proxy_casualties = 2 + ceil((8 - 2) × 0.35) = 2 + 3 = 5`.
   - `proxy_people = 10 + ceil((35 - 10) × 0.35) = 10 + 9 = 19`.
   - `traffic_congestion` increases by `+0.08`, shifting `+5m..+60m` forecasts & TreeSHAP margins.
4. **Decision Engine shifts immediately**:
   - Ground `Fire Truck` ETA becomes `6.0 × 1.15 = 6.9 min`, risk gets `-0.08` blocked-road adjustment, and `FIRE_TRUCK` gets `+0.08 × 0.35 = +0.028` vehicle bonus + escalation urgency boost.
5. **Commander clicks `✓ Verify` + `⬆️ Approve & Upgrade Incident`**:
   - Confidence jumps to `1.0` (verified weight `1.0`), official `Incident #46` updates to `HIGH`/`CRITICAL` + `35` affected, prediction cache invalidates, IAP/SITREP regenerate with `[Update #ID]` citations, and UI updates live over WebSockets.
