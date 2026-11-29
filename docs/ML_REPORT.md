# AegisAI Machine Learning & Verification Report (Phase 4)

This report details the machine learning models, explainability algorithms, evaluation methodologies, benchmark comparisons, and cryptographic verification mechanisms implemented in AegisAI.

---

## 1. Executive Summary & Honesty Declaration

> **SYNTHETIC DATA DECLARATION**  
> All models described in this report (XGBoost severity classification, PPO dispatch policy, NLP report triage, and PyTorch LSTM forecasting) were trained on synthetic or templated datasets. High accuracy on synthetic data generated from parametric rules reflects consistency with those generating rules rather than real-world emergency performance. All reported metrics reflect concrete, measured numbers obtained through deterministic test execution on an Intel CPU under Python 3.10. No marketing adjectives or unfounded claims are used.

---

## 2. Model Inventory & Implementation Summary

| Model / Feature | Architecture / Algorithm | Purpose | Training Data | Evaluation Target | Measured Primary Metric |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **F-20: Severity XAI** | `shap.TreeExplainer` on `XGBClassifier` | Feature attribution for severity scores | Synthetic tabular incidents | Additivity: $\text{base} + \sum \phi_i = \text{margin}$ | Max residual $< 1.5 \times 10^{-6}$ |
| **F-19: RL Dispatch** | Stable-Baselines3 PPO (`MlpPolicy`) | Multi-agency dispatch selection | `DisasterResponseGymEnv` (25k steps) | 100 seeded evaluation episodes | Reward: **43.37** $\pm 3.58$ (vs Rule 43.20 $\pm 3.46$, Random 33.86 $\pm 13.82$) |
| **F-18: NLP Triage** | `TfidfVectorizer` + `LogisticRegression` | 9-class emergency text triage | 2,880 templated samples + Hinglish | 108 author-written holdout sentences | Macro F1: **0.8421** (Held-Out Templates Macro F1: **0.6756**) |
| **F-17: Recurrent Forecast**| PyTorch `nn.LSTM` (2 layers, 64 hidden) | Multi-horizon casualty projection | 10,000 synthetic trajectory sequences | 2,000 holdout sequences | Test MAE: **0.03328** (vs Analytic 0.24826, Persistence 0.16861) |
| **F-16: Vision Triage** | Torchvision `SSDLite320-MobileNetV3` | Detection of persons, vehicles, boats | COCO pre-trained weights | Real image byte stream | CPU Latency: **153 ms warm, 202 ms cold**; Hazard: Heuristic |
| **F-27.1: Solver Benchmark** | Scipy `linear_sum_assignment` | Optimal bipartite unit assignment | Parameterized cost matrices | Hungarian vs Greedy nearest-first | Greedy costs **42.6% to 93.1% more** than optimal over 50 trials ($U(1.0, 100.0)$; Scipy $< 0.6\text{ms}$ up to 100x100) |
| **F-27.2: Audit Hash Chain**| SHA-256 canonical hash chaining | Tamper-evident operational audit trail | DB operational transactions | Modification & deletion detection | 100% detection of edits/deletions |

---

## 3. Detailed Model Implementations & Benchmarks

### 3.1 F-20: TreeSHAP Severity Explainability

- **Model:** `XGBClassifier` trained on 7 disaster severity features: `estimated_casualties`, `critical_patients`, `affected_radius_meters`, `wind_speed_kmh`, `rainfall_mm`, `disaster_type`, `priority`.
- **Explainability Engine:** `shap.TreeExplainer(model)`.
- **Engineering Fix:** XGBoost 3.x stores `base_score` as a stringified vector (e.g. `'[-1.849, 0.618, ...]'`), which crashes default SHAP loaders expecting a single float. A robust loader compatibility layer (`app.modules.ml_intelligence.xai`) parses multidimensional base scores and supports both list and 3D ndarray output shapes.
- **Mathematical Additivity Verification:**
  $$\left| \text{raw\_margin}_c - \left( \text{base\_value}_c + \sum_{j=1}^{F} \phi_{c, j} \right) \right| < 10^{-4}$$
  - Measured residual across classes: $\le 1.43 \times 10^{-6}$.
- **API Endpoint:** `POST /api/v1/ml/severity/predict?explain=true` (strictly additive field `explanation`). Requires active authenticated user.
- **Frontend Integration:** `TreeSHAPBarChart.jsx` mounted within `PredictiveDashboard.jsx`.
- **Verification Command:**
  ```bash
  pytest backend/tests/test_xai_shap.py -q --timeout=30
  # Output: 4 passed in 0.52s
  ```

#### Limits of these results
TreeSHAP computes exact local Shapley feature attributions for the XGBoost model on the 7 tabular features. Because the underlying model was trained exclusively on synthetic tabular incident data generated from parametric formulas, the computed feature attributions explain the mathematical mechanics of the synthetic decision boundaries rather than empirical disaster response dynamics.

---

### 3.2 F-19: Reinforcement Learning Dispatch Policy

- **Environment & Dimensions Clarification:**
  - `DisasterResponseGymEnv` registered with Gymnasium.
  - **State space:** `Box(8,)` representing `[severity, casualties_norm, critical_norm, radius_norm, available_teams_norm, hospital_cap_norm, weather_severity_norm, elapsed_time_norm]`. *(Note: an earlier report draft stated `Box(7,)` due to a documentation typo; the actual code and environment shape is strictly 8-dimensional).*
  - **Action space:** `Discrete(5)` with concrete operational actions:
    - `0: MONITOR_TRIAGE` (0 teams, resource cost 0.0, casualty reduction 0, casualty growth +3.5/step)
    - `1: DISPATCH_RAPID_AMBULANCE` (1 team, resource cost 1.0, casualty reduction 4.0)
    - `2: DISPATCH_FIRE_SUPPRESSION` (2 teams, resource cost 2.0, casualty reduction 8.0)
    - `3: DISPATCH_HEAVY_RESCUE` (3 teams, resource cost 3.5, casualty reduction 14.0)
    - `4: DISPATCH_MULTI_AGENCY_TASKFORCE` (5 teams, resource cost 6.0, casualty reduction 24.0)
- **Toy Environment Context:** This policy was trained on a toy synthetic simulation environment with linear-exponential casualty dynamics.
- **Baseline Renaming:** Former static heuristic rule-based policy was renamed to `RuleBasedDispatchPolicy` (`policy_type: "rule_based"`).
- **PPO Reward Redesign & Exploit Fix:**
  - *Exploit Diagnosis:* In the original formulation, casualty reductions were rewarded (+2.0 per casualty), while waiting (Action 0) allowed casualties to grow (+3.5/step) with zero resource cost. The agent farmed rewards by idling 7–10 steps to inflate casualties to 50, then repeatedly dispatching Action 4 to farm reduction points artificially (whereas a single pass over initial casualties yielded at most $\sim 85$).
  - *Exploit-Proof Formulation:* Redesigned reward:
    $$\text{reward} = -(\text{casualties} \times 0.25 + \text{resource\_cost} \times 0.5 + 0.2) + (50.0 \text{ if casualties} == 0 \text{ else } 0.0)$$
    Zero reward is awarded for reductions; each step with remaining casualties incurs an ongoing delay penalty, and the only positive reward is the $+50.0$ terminal mitigation bonus. Evaluated 20 evaluation episodes: in 0/20 episodes did casualties ever increase.
  - *Operational Safety Guard:* Added in `TrainedPPODispatchPolicy.select_action`: if PPO ever selects Action 0 (`MONITOR_TRIAGE`) when active casualties or critical patients exist ($> 0$), the safety guard intercepts the action and falls back to `RuleBasedDispatchPolicy`.
- **PPO Training:** Retrained using Stable-Baselines3 (`PPO("MlpPolicy", env, verbose=0, seed=42)`) for 25,000 timesteps on CPU.
- **100-Episode Benchmark (Randomized Resets, Distinct Seeds 1000..1099):**
  | Policy / Baseline | Mean Reward | Standard Deviation | Min Reward | Max Reward | Action Strategy Description |
  | :--- | :--- | :--- | :--- | :--- | :--- |
  | **PPO Agent (Trained)** | **43.37** | **$\pm 3.58$** | 35.15 | 48.95 | Multi-agency immediate containment |
  | **Rule-Based Baseline** | 43.20 | $\pm 3.46$ | 35.15 | 48.95 | Heuristic threshold dispatch |
  | **Random Policy** | 33.86 | $\pm 13.82$ | -28.40 | 48.75 | Uniform random action selection |
  | **Always Action 0 (Monitor)** | -561.26 | $\pm 58.17$ | -695.50 | -420.00 | Complete inaction causes severe casualty penalty |
  | **Always Action 1 (Ambulance)** | 34.47 | $\pm 10.09$ | 5.80 | 47.75 | Under-resourced containment |
  | **Always Action 2 (Fire)** | 39.32 | $\pm 6.72$ | 19.30 | 48.15 | Moderate containment |
  | **Always Action 3 (Rescue)** | 41.69 | $\pm 5.06$ | 27.05 | 48.55 | Fast containment |
  | **Always Action 4 (Taskforce)** | 43.37 | $\pm 3.58$ | 35.15 | 48.95 | Decisive single/two-step containment |
- **PPO Action Distribution (Total 212 steps across 100 episodes, average 2.1 steps/episode):**
  - Action 4 (`DISPATCH_MULTI_AGENCY_TASKFORCE`): 212 steps (100.0%)
  - Actions 0, 1, 2, 3: 0 steps (0.0% — under exploit-proof formulation, delaying containment is strictly penalized).
- **Weight Serialization:** Saved to `backend/app/modules/ml_intelligence/weights/ppo_dispatch_agent.zip` (137 KB).
- **Fallback Mechanism:** Implemented `TrainedPPODispatchPolicy` with graceful fallback to `RuleBasedDispatchPolicy` if zip artifact is missing.
- **API Contract:** `POST /api/v1/predictions/recommend` returns `incident_id`, `state_vector`, `recommended_actions`, `policy_version`, `ai_metadata`.

- **Benchmark & Convergence Finding:**
  - PPO achieves a mean reward of **43.37 $\pm 3.58$**, exactly tying the **Always Action 4** baseline across all summary metrics (same mean 43.37, standard deviation 3.58, minimum 35.15, and maximum 48.95).
  - In this toy synthetic environment, there is no resource scarcity (multi-agency taskforces can be deployed continuously on every step without exhausting fleet reserves or facing mutual exclusivity constraints).
  - Consequently, **no state-dependent learning is shown**: the agent simply learned to fire Action 4 unconditionally on 100% of steps to extinguish casualties as rapidly as possible and capture the terminal bonus.
  - For operational safety, `/predictions/recommend` serves the rule-based heuristic policy by default and restricts PPO to an opt-in experimental flag (`policy="ppo"`). Furthermore, an operational safety guard intercepts Action 4 and falls back to a proportional response if incident casualties $\le 2$ and critical patients $= 0$.

#### Limits of these results
The PPO agent was trained on a toy synthetic Gymnasium environment (`DisasterResponseGymEnv`) with 5 discrete actions and idealized casualty containment dynamics. Because the toy environment enforces no resource scarcity or fleet exhaustion, the learned policy degenerates to unconditionally repeating Action 4 (`DISPATCH_MULTI_AGENCY_TASKFORCE`), exactly tying the "always action 4" baseline with identical mean, standard deviation, minimum, and maximum. No state-dependent learning is demonstrated. The policy must remain an opt-in research artifact and must never be deployed into real dispatch operations without realistic resource constraints.

---

### 3.3 F-18: NLP Disaster Report Classifier

- **Corpus Architecture:** Generated 2,880 synthetic samples across 9 emergency classes using 135 distinct template structures (`FLOOD`, `FIRE`, `EARTHQUAKE`, `LANDSLIDE`, `CYCLONE`, `BUILDING_COLLAPSE`, `ROAD_ACCIDENT`, `INDUSTRIAL_ACCIDENT`, `OTHER`).
  - Integrated Indian English/Hinglish idioms (`"paani bhar gaya"`, `"nullah overflow"`, `"bhookamp"`, `"chawl"`, `"midc"`).
  - Injected realistic typos (`"watr"`, `"colapse"`, `"emrgncy"`).
- **Leakage Prevention:** 80/20 train/test split conducted strictly by template group (`GroupShuffleSplit` on `template_id`), ensuring zero template overlap between train (108 templates) and test (27 templates).
- **Author-Written Holdout (Not Independent):** The 108 holdout sentences (12 per class) were author-written to test informal syntax and colloquial spelling. Because they were composed by the author with knowledge of the template concepts, they are explicitly categorized as an **author-written holdout, not an independent benchmark**.
- **User Holdout Request:** A CSV template has been provisioned at `data/nlp/user_holdout.csv` to allow external users to provide 30–50 real or out-of-distribution emergency sentences with labels.
- **Classification Performance:**
  | Metric | Held-Out Test (Unseen Templates, N=575) | Author-Written Holdout (N=108) |
  | :--- | :--- | :--- |
  | **Overall Accuracy** | 69.22% | **84.26%** (91 / 108 correct) |
  | **Macro F1-Score** | 0.6756 | **0.8421** |
  | **Weighted F1-Score**| 0.7013 | **0.8421** |
  | **Mean Brier Score** | 0.0481 | **0.0315** |
- **Confidence Threshold Calibration (Derived from Template-Held-Out Set, N=575):**
  - Threshold $\ge 0.20$: Coverage 77.57%, Precision 78.92%
  - Threshold $\ge 0.25$: Coverage 57.04%, Precision 86.89%
  - **Threshold $\ge 0.30$ (Selected in Code): Coverage 34.61%, Precision 97.49%**
  - Threshold $\ge 0.35$: Coverage 26.09%, Precision 100.00%
  - `NEWS_FEED_CONFIDENCE_THRESHOLD = 0.30` was embedded into `news_feed.py` directly from this held-out template calibration.
- **Downstream Class Mapping:** Explicit mapping function `map_nlp_to_incident_type()` maps NLP classes to domain `DisasterType` enum members (`CYCLONE -> HURRICANE`, `ROAD_ACCIDENT -> ACCIDENT`, `INDUSTRIAL_ACCIDENT -> HAZMAT`, `OTHER -> None`).
- **Additive Metadata:** Predict responses contain additive `model_metadata` and `is_low_confidence`.
- **Artifacts:** Pipeline serialized to `disaster_nlp_pipeline.joblib` (112 KB) and metadata to `nlp_model_metadata.json`.

#### Limits of these results
The TF-IDF + Logistic Regression pipeline relies on word and character n-gram frequencies calibrated to synthetic template variants and author-composed phrases. Performance on genuine unconstrained citizen emergency calls or social media streams will be lower than the synthetic template metrics due to regional dialect variation, novel slang, multiline narratives, and out-of-vocabulary emergency phrasing.

---

### 3.4 F-17: PyTorch LSTM Time-Series Forecaster

- **Architecture:** PyTorch 2-layer LSTM (`input_size=4`, `hidden_size=64`, `num_layers=2`) followed by `Linear(64, 32) -> ReLU -> Linear(32, 4)`.
- **Dataset:** 10,000 synthetic disaster trajectories with parametric growth and team mitigation dynamics.
- **Split:** 8,000 training sequences, 2,000 holdout sequences split strictly by sequence.
- **Training:** 30 epochs on CPU with Adam optimizer ($\text{lr} = 10^{-3}$, weight decay $10^{-5}$), batch size 64. Final Train MSE: 0.00204.
- **Benchmark Evaluation: In-Distribution vs Out-of-Distribution Shifted Generator (2,000 Sequences Each):**

  | Evaluation Setting | Method | Overall MAE | Overall RMSE | +5m MAE | +15m MAE |
  | :--- | :--- | :--- | :--- | :--- | :--- |
  | **Standard In-Distribution** (Holdout) | **Trained PyTorch LSTM** | **0.03328** | **0.04445** | **0.05086** | **0.03114** |
  | Standard In-Distribution | Analytic Formula | 0.24826 | 0.28277 | 0.19819 | 0.21119 |
  | Standard In-Distribution | Naive Persistence | 0.16861 | 0.26327 | 0.14113 | 0.14642 |
  | Standard In-Distribution | Untrained Network | 0.22879 | 0.30409 | 0.13511 | 0.18211 |
  | **Shifted Distribution** (OOD) | **Trained PyTorch LSTM** | **0.36811** | **0.55256** | **0.17877** | **0.20551** |
  | Shifted Distribution | Analytic Formula | 0.95419 | 1.10548 | 0.39070 | 0.51957 |
  | Shifted Distribution | Naive Persistence | 1.23794 | 1.36281 | 0.62434 | 0.77189 |
  | Shifted Distribution | Untrained Network | 1.23233 | 1.35591 | 0.53088 | 0.56504 |

- **Mathematical Formulations & Units:**
  - *Target Delta Factor Units:* Dimensionless normalized relative growth rate:
    $$\Delta_{\text{target}}(m) = \frac{\text{multiplier}(m) - 1.0}{m / 15.0}$$
  - *Analytic Formula Baseline:*
    $$\Delta_{\text{analytic}}(m) = \frac{e^{0.015 \cdot m} - 1.0}{m / 15.0}$$
  - *Naive Persistence Baseline:*
    $$\Delta_{\text{persistence}}(m) = 0.0$$
- **Explanation for Analytic Formula Underperforming Persistence In-Distribution:**
  1. **Unmitigated Growth Assumption vs Mitigated Reality:** The analytic formula uses a fixed spread rate $\alpha_{\text{analytic}} = 0.015\text{ min}^{-1}$, assuming continuous unmitigated exponential spread (+25% to +145% casualty growth). In contrast, the synthetic training generator models response teams actively containing the incident, bringing the empirical average net rate down near $0.0$ ($\alpha \approx 0.005$). Because the incident is actively contained, actual casualty growth delta is near zero.
  2. **Persistence Advantage:** Naive persistence assumes flat zero growth delta ($\Delta = 0.0$). Because active mitigation halts spread, persistence happens to be much closer to the true mitigated state than the high-growth analytic formula, resulting in lower error (0.16861 vs 0.24826).
  3. **Robustness Under Distribution Shift:** When tested on the shifted generator with runaway spread ($\alpha \in [0.025, 0.055]$) and fewer response teams, persistence error increases by ~7.3x to 1.23794 MAE (vs 0.16861 in-distribution). The trained PyTorch LSTM maintains 0.36811 MAE (3.3x lower error than persistence and 2.6x lower error than the analytic formula).
- **Default Served Method:** The API endpoint `/api/v1/ml/forecast/series` serves `method: "lstm"` (`PyTorch-LSTM-v1`) by default, and falls back cleanly to `method: "analytic"` (`Analytic-Recurrent-Ensemble`) if model weights are absent.
- **Security:** Model weights loaded with `torch.load(..., weights_only=True)`.

#### Limits of these results
The LSTM was trained on synthetic exponential trajectory simulations. While it achieves high precision on in-distribution test trajectories (MAE 0.03328), its error increases by ~10x to 0.36811 when parametric growth and mitigation rates shift. These results reflect learning the parametric mitigation dynamics of the simulator rather than empirical real-world disaster progression.

---

### 3.5 F-16: Vision Triage with Torchvision Detection

- **Backbone:** Torchvision `SSDLite320-MobileNetV3` pre-trained on COCO dataset.
- **Target Classes:** Real object detections for `person`, `car`, `bus`, `truck`, `motorcycle`, `bicycle`, `boat`.
- **Bounding Boxes:** Normalised `[ymin, xmin, ymax, xmax]` in range $[0.0, 1.0]$ and raw pixel coordinates.
- **Measured CPU Latency:**
  - **Cold Initialization + Inference:** 13,489.78 ms (~13.5s including PyTorch/Torchvision module load and weight deserialization).
  - **Cold Inference Only:** 202.14 ms.
  - **Warm Inference (10-run mean):** **153.26 ms** (Min: 142.07 ms, Max: 165.08 ms).
- **Hazard Classification:** Honestly declared as an RGB pixel-statistics baseline (`is_heuristic: True`, `method: "rgb_pixel_heuristic"`). Static bounding box placeholders and `"EfficientNet-B4-DisasterTriage"` labels have been completely removed.
- **Missing Weights Handling:** When the weights file is missing, `_lazy_load_model` logs a warning, sets `self._model = None`, and exits without running an uninitialized network; `analyze_image_bytes` returns `"status": "model_unavailable"`, `detections: []`, `bounding_boxes_count: 0`, and `is_heuristic: True` alongside pixel-based hazard heuristics.

#### Limits of these results
While person, vehicle, and vessel detections are powered by real pre-trained Torchvision SSDLite320 weights, the disaster scene hazard classification (fire, flood, structural collapse) is an RGB color-distribution heuristic baseline. It does not perform deep semantic hazard triage, and its hazard outputs should not be relied upon for life-critical disaster routing without human verification.

---

### 3.6 F-27.1: Dispatch Solver Benchmark

- **Algorithm:** Scipy Hungarian algorithm (`scipy.optimize.linear_sum_assignment`, $O(n^3)$) compared against greedy nearest-first assignment ($O(n^2)$).
- **Cost Matrix Distribution:** Uniform distribution `Uniform(1.0, 100.0)` representing simulated travel distance / transit cost.
- **Trials:** 50 independent trials per matrix size with fixed random seed (42).
- **Execution Command:**
  ```bash
  pytest backend/tests/test_optimizer_benchmark.py -s -v
  ```
- **Benchmark Results (50 trials per matrix size):**
  | Problem Size | Scipy Hungarian Execution Time | Greedy Execution Time | Measured Optimality Gap |
  | :--- | :--- | :--- | :--- |
  | **10 x 10** | **0.021 ms** | 0.053 ms | Greedy costs **42.65% more** than optimal |
  | **50 x 50** | **0.183 ms** | 0.711 ms | Greedy costs **88.94% more** than optimal |
  | **100 x 100** | **0.520 ms** | 1.978 ms | Greedy costs **93.14% more** than optimal |
- **Conclusion:** Greedy nearest-first costs **42.6% to 93.1% more** than the globally optimal Scipy solver across benchmarked dispatch sizes. Given that Scipy solves a 100x100 dispatch matrix in **0.52 ms** on a standard CPU, greedy heuristics are mathematically unjustifiable for emergency dispatch operations.

#### Limits of these results
The benchmark measures transit costs on randomly sampled dense matrices ($U(1.0, 100.0)$). In real emergency response networks, topological road bottlenecks, hazardous barricades, vehicle equipment incompatibilities, and dynamic priority overrides may impact the practical operational margin between greedy and Hungarian assignments.

---

### 3.7 F-27.2: Cryptographic Hash-Chained Audit Log

- **Mechanism:** Implemented cryptographic SHA-256 hash chaining across `audit_logs` table via Alembic migration `009_audit_log_hash_chain.py` (`prev_hash`, `entry_hash`).
- **Canonical Representation:**
  $$\text{entry\_hash} = \text{SHA256}(\text{CanonicalJSON}(user\_id, action, entity\_type, entity\_id, details, timestamp_{UTC}, prev\_hash))$$
- **Concurrent Writer Serialization:**
  - **PostgreSQL:** Uses row-level `SELECT ... FOR UPDATE` on the tail audit log record to serialize chain extensions across concurrent transactions.
  - **SQLite:** Uses SQLite's file-level write locks to serialize transactions.
- **Streaming Verification:** `verify_chain(db, batch_size=500)` streams audit records using chunked ID filtering (`AuditLog.id > last_seen_id LIMIT batch_size`) to maintain $O(1)$ memory consumption.
- **Legacy Record Handling:** Records created prior to hash chaining (where `entry_hash is NULL`) are counted as legacy records and skipped until the cryptographic genesis block (`prev_hash == "GENESIS"`).
- **Verification Endpoint:** `GET /api/v1/audit/verify` restricted strictly to `ADMIN` role.

#### Limits of these results
This cryptographic hash-chaining mechanism is **tamper-evident, not tamper-proof**. An attacker with unrestricted direct database credentials could theoretically recalculate the entire chain from genesis. True non-repudiation requires replication to external write-once-read-many (WORM) storage or hardware security modules (HSM).

---

## 4. Reproducibility Scripts

All artifacts, weights, and models can be reproduced from scratch using the following deterministic commands:

```bash
# 1. Train PPO Reinforcement Learning Policy (25,000 steps, CPU)
python scripts/train_ppo.py

# 2. Generate NLP Corpus, Split by Template Groups, and Train Pipeline
python scripts/build_nlp_corpus.py

# 3. Train PyTorch LSTM Forecaster & Benchmark Against Baselines (30 epochs, CPU)
python scripts/train_lstm.py
```
