# 03 · Models, Architectures & Evaluation Explained

This document explains **every scoring and Machine Learning model** in the project, how each one makes predictions, how we test them fairly without data leakage, and why their performance changes across cities and flood sizes.

---

## 1. How Models Are Evaluated (And Why ROC-AUC Alone Lies)

In our reaches, only **0.01% to 2.86%** of pixels turn into new water (`1`). When 98%–99.99% of pixels are `0`:
1. **ROC-AUC** measures ranking across *all* pairs of `1` and `0` cells. A model can score `ROC-AUC = 0.9687` (sounds amazing!) and still give **`87%` false alarms** (`12.95%` precision in Kalpi 2023 at threshold `0.8236`) simply because there are 72,848 dry cells for every 773 flooded cells!
2. **Average Precision (AP / PR-AUC)** focuses on how tightly true positives sit at the very top of the score list (random baseline = prevalence, e.g., `0.0105`).
3. **Equal-Area Inspection Budget (`1, 2, 5, 10, 20 km²`):**
   Every model ranks all valid cells from highest to lowest score. We take the top **`5 km²`** (`~5,555` pixels) — handling exact score ties fairly without splitting tied groups — and count **how many radar-detected flood cells (`hits`)** are captured. This lets us compare **AHP**, **Random Forest**, and the dead-simple **Nearest-River-First** baseline (`-river_distance`) on a level playing field!

---

## 2. Model 1 — 5-Factor AHP Weighted Overlay (`susceptibility/build.py`, `transfer_ahp.py`)

**What it is:** A classic, rule-based GIS **Multi-Criteria Decision Making** model (no ML training required).

### How It Works Step-by-Step
1. **Select 5 Terrain Factors & Orient Them Toward Flood Risk:**
   - `river_distance` (`low` → closer = higher risk)
   - `elevation` (`low` → lower = higher risk)
   - `slope` (`low` → flatter = higher risk)
   - `wetness` (`high` → higher TWI = higher risk)
   - `flow_magnitude` (`absolute_high` → larger `|flow|` = higher risk)
2. **Percentile Normalization:** Every valid pixel's factor value is converted to its empirical percentile rank `[0.0, 1.0]` inside the reach (`(rankdata(values) - 1) / (N - 1)`). *(In `transfer_ahp.py`, Kalpi values are mapped onto Agra's saved empirical cumulative distribution instead of re-ranking Kalpi internally.)*
3. **Pairwise Weight Matrix (Saaty Scale):**
   Configured in `susceptibility/*.json` with `upper_triangle = [[2,3,3,5], [2,2,4], [1,2], [2]]`. Solving the principal eigenvector yields:
   - **River Distance:** `41.12%`
   - **Elevation:** `25.29%`
   - **Slope:** `13.33%`
   - **Wetness (TWI):** `13.33%`
   - **Flow Magnitude:** `6.94%`
   - **Consistency Ratio (CR):** **`0.0041`** (far below Saaty's `0.10` cutoff, meaning the pairwise rankings are mathematically consistent).
4. **Weighted Sum & 5 Tiers:**
   `score = X @ w` (always between `0` and `1`), cut into 5 fixed tiers: `< 0.2` (Very Low), `0.2–0.4` (Low), `0.4–0.6` (Moderate), `0.6–0.8` (High), `>= 0.8` (Very High).
5. **±20% Sensitivity Test (`ahp-stability.tif`):**
   Multiplies each weight by `0.8` and `1.2` in turn (10 trials, re-normalized to sum to 1) and checks how stable the zones are:
   - Across Agra, Bateshwar, Etawah, and Auraiya, **`90.3% – 92.6%`** of High/Very High cells stay High/Very High (`high_stays_high`), and **`85.2% – 86.9%`** of all cells never change tier (`same_tier_all_trials`).
   - **AHP Radar Validation:** Pooled AUC is `0.9706` (Agra), `0.9554` (Bateshwar), `0.9222` (Etawah), `0.8887` (Auraiya), and `0.9044` (Kalpi holdout).
   - **Limitation:** Pure linear ranking ignores non-linear terrain interactions (AHP High+Very High covers `29.8%` of Agra's area; top-20% AHP vs top-20% ML overlap IoU is only `0.20`).

---

## 3. Model 2 — 7-Feature Agra → Kalpi ML Benchmark (`train_advanced_ml_and_benchmark.py`)

**What it is:** Supervised ML trained strictly on **Agra July 2023** and tested blindly on **Kalpi July 2023** (`73,621` cells inside `kalpi-holdout.geojson`).

### 3.1 The 7 Input Features
1. `river_relative_height` (m above reach's 100 m near-river median elevation)
2. `log1p(max(distance, 0))` (log metres to Yamuna)
3. `log1p(max(slope, 0))` (log degrees)
4. `wetness` (GRASS TWI)
5. `log1p(abs(flow))` (GRASS flow magnitude)
6. `log1p(max(upstream_ha, 0))` (HydroSHEDS upstream hectares)
7. `drainage_density` (HydroSHEDS km/km²)

### 3.2 Training, Class Balancing & Spatially Buffered Thresholding (`model-settings.json`)
- **Sampling (`8:1`):** Takes all `6,025` Agra flooded cells + `48,200` randomly sampled dry cells (`seed=42`) = **`54,225` training rows**.
- **Models Compared:**
  - **Logistic Regression:** `class_weight='balanced'`, `max_iter=1000`, z-score standardized inputs.
  - **Random Forest (RF):** `n_estimators=50`, `max_depth=10`, `class_weight='balanced'`.
  - **HistGradientBoosting (GBDT):** `max_iter=80`, `learning_rate=0.08`, `max_depth=5` (unweighted on 8:1 sample).
- **Spatially Buffered Threshold Selection:** Splits Agra's `446` image columns into `4` vertical strips, leaving a **`17`-column (~510 m) buffer** between train and validation strips so neighboring pixels don't leak spatial autocorrelation. Maximizing F1 on those out-of-fold predictions picks **`tau = 0.8236`**.

### 3.3 Results on Untouched Kalpi Holdout (`773` flooded / `73,621` total)
| Model | Agra In-Sample AUC | Kalpi Holdout ROC-AUC | Kalpi Average Precision (AP) |
|---|---:|---:|---:|
| **HistGradientBoosting (GBDT)** | `0.9974` | **`0.9723`** | **`0.1944`** |
| **Random Forest (RF)** | `0.9976` | `0.9687` | `0.1766` |
| **Logistic Regression** | `0.9892` | `0.9569` | `0.0994` |
| **River Distance Alone** | `0.9704` | `0.9414` | `0.0818` |
| **Fixed 5-Factor AHP** | — | `0.9044` | — |

- **What the Random Forest Learned (Feature Importance & Partial Dependence):**
  - `Height relative to reach river median`: **`48.61%`** (predicted score drops steeply from `0.425` at `+0.9–2.2 m`, to `0.240` at `+3.4 m`, `0.041` at `+5.9 m`, and `0.008` above `+10.8 m`).
  - `Log(Distance)`: **`29.04%`** (stays flat around `0.147–0.150` out to ~365 m, then plunges to `0.043` by ~1,115 m).
  - `Drainage Density`: **`18.03%`**; the remaining 4 features contribute `< 1.5%` each (`Slope` = `0.78%`).
  - **Ablation Proof (`ablation_study_results.json`):** Using just the 4 local terrain features (`rel_h, slope, TWI, flow`) actually beat the 7-feature model slightly (`ROC-AUC = 0.9713`, `AP = 0.1844` vs `0.9687 / 0.1766`), proving coarse 450 m HydroSHEDS layers add slight noise at 30 m scale.

---

## 4. Model 3 — Portable 3-Feature Cross-Reach RF & SHA-256 Freeze (`evaluate_reach_transfer.py`, `freeze_reach_predictions.py`)

Because HydroSHEDS and GRASS drainage aren't uniformly clean across new windows, cross-reach transfer stripped the model down to **3 universally available features**:
`[river_relative_height, log1p(yamuna_dist), log1p(slope)]` trained on **all** `315,240` valid Agra July 2023 cells (`class_weight="balanced"`).

To guarantee zero peeking ("data leakage"), `freeze_reach_predictions.py` and `build_hamirpur_terrain_and_freeze.py` **froze prediction rasters and logged their SHA-256 hashes before processing new 2022/2024 radar scenes**.

### What Happened Across Reaches & Flood Magnitudes?
1. **Major/Moderate Monsoon Floods (2023 & Auraiya 2022):** The 3-input Terrain RF dominated Nearest-River at 5 km²:
   - **Bateshwar Jul 2023 (`+6.00 m`):** **`3,767`** vs `802` (`4.7×` better; `AUC 0.9873`)
   - **Etawah Jul 2023 (`+5.49 m`):** **`3,256`** vs `1,416` (`2.3×` better; `AUC 0.9785`)
   - **Auraiya Jul 2023 (`+1.55 m`):** **`815`** vs `346` (`2.36×` better; `AUC 0.9289`)
   - **Auraiya Aug 2022 (`+4.55 m`):** **`759`** vs `533` (`AUC 0.9770`)
2. **Failure Mode #1 — Tiny In-Channel Rises (`< 0.6 m`):**
   - **Agra Jul 2024 (`+0.17 m`, `93` pos):** Nearest-River got **`78`** hits vs Terrain RF `36` (`compare_gauge_models.py`).
   - **Bateshwar Jul 2024 (`+0.55 m`, `560` pos):** Nearest-River got **`382`** hits vs Terrain RF `193`.
   - **Bateshwar Aug 2022 (`+0.21 m`, `19` pos):** Nearest-River got **`15`** hits vs Terrain RF `4`.
   - *Why?* When the river rises less than half a metre, water stays right along the main channel banks/sandbars (`WorldCover Class 80`), whereas Terrain RF prioritizes low-lying depressions further out on the floodplain that only flood during large surges. Adding scalar `gauge_rise_m` directly as an 8th tree feature (`compare_gauge_models.py`) failed because 2–3 training events aren't enough for a tree to extrapolate continuous stage behavior.
3. **Failure Mode #2 — The Hamirpur Confluence Collapse (`+6.63 m` Aug 2022):**
   - Both original models collapsed below random guessing (`93.37` random expected hits at 5 km²): Terrain RF got **`46`** hits (`AUC 0.6857`) and Nearest-Yamuna got **`18`** (`AUC 0.5580`).
   - *Why?* **`2,553` of `3,269` (`78.1%`)** detections in Aug 2022 (and **`857` of `1,037` / `82.6%`** in Jul 2023) sat closer to the **Betwa tributary** than the Yamuna! Both models were blind to the Betwa. Adding Betwa to make `Nearest-Either-River` boosted Jul 2023 from `111` → **`240`** hits (`AUC 0.5501 -> 0.7788`), and Aug 2022 `AUC` from `0.5580 -> 0.8778`.

---

## 5. Model 4 — HAND + Full-River Network RF (`analysis/hand_and_tributaries.py`)

To fix both the tributary blind spot and longitudinal river slope, this module replaced Yamuna-only `rel_h` and `yamuna_dist` with **4 network-aware features** trained on Agra July 2023:
1. `hand_river` (`75.46%` feature importance!) — elevation relative to the nearest mapped river pixel (Yamuna + Betwa + Chambal + Sengur).
2. `log1p(dist_full_rivers)` (`20.96%` importance) — distance to the full mapped river network.
3. `hand_d8` (`2.46%` importance) — Priority-Flood D8 height above nearest drainage.
4. `log1p(slope)` (`1.12%` importance).

### Impact
- **Hamirpur Aug 2022 (`+6.63 m`):** Jumped from `50` hits (`AUC 0.670`) to **`200` hits (`AUC 0.885`)** at 5 km² (`4×` Yamuna-RF, `11.1×` Nearest-Yamuna, >2× random `93.37`).
- **Hamirpur Jul 2023 (`+1.68 m`):** Jumped from `173` to **`340` hits (`AUC 0.832`)**.
- **Etawah Jul 2023 (`+5.49 m`):** Improved from `3,207` to **`3,513` hits (`AUC 0.985`)**.

> **Hidden Code Insight (`pure_hand_d8` zero-hits bug):** Look at `hand_transfer_benchmark.json`: `pure_hand_d8` scored **`0` hits** at 5 km² on every reach! Why? Because `drainage_mask = river_mask | (flow_acc >= 250)` marked >5 km² of upland gullies with `hand_d8 == 0.0`. Because `area_limited_recall` never splits a tied score group, the tied `0.0` group exceeded the 5 km² budget and selected 0 cells!

---

## 6. Model 5 — Stage-Conditioned Hybrid Switching Model (`analysis/stage_hybrid_model.py`)

To solve Failure Mode #1 (small rises favoring bank proximity vs. large surges favoring floodplain terrain), `stage_hybrid_model.py` blends two normalized percentile ranks using a smooth **logistic stage gate**:

$$w(\Delta H) = \frac{1}{1 + \exp\left(-\frac{\Delta H - H_0}{s}\right)}, \quad H_0 = 1.0\text{ m}, \; s = 0.25\text{ m}$$

$$\text{Hybrid Score} = (1 - w) \cdot \text{Rank}(-\text{dist\_full\_rivers}) + w \cdot \text{Rank}(\text{LORO HAND RF})$$

- When $\Delta H = 0.17\text{ m}$ (Agra 2024): $w = 0.035$ → **96.5% Bank-Proximity**.
- When $\Delta H = 0.55\text{ m}$ (Bateshwar 2024): $w = 0.142$ → **85.8% Bank-Proximity**.
- When $\Delta H = 1.00\text{ m}$: $w = 0.50$ → **50/50 blend**.
- When $\Delta H \ge 1.6\text{ m}$: $w \ge 0.92$ → **92%–100% Floodplain HAND RF**.

Also uses **Leave-One-Reach-Out (LORO)** training (training on all *other* 5 reaches at `8:1` sampling per episode) and tests a LORO-tuned `(H0, s)` gate.

### Summary Across All 12 Reach-Episodes (`stage_hybrid_benchmark.json`)
| Model | Total 5 km² Hits (All 12 Events) | Key Behavior |
|---|---:|---|
| `nearest_full_rivers` | `5,257` | Strong only on tiny `< 0.6 m` rises |
| `nearest_yamuna` | `6,114` | Collapses at Hamirpur (`18` & `111` hits) |
| `loro_hand_rf` | `13,855` | Strong on major floods, weak on tiny rises (`38`, `197`, `4`) |
| `hybrid_loro_gate` | `14,094` | LORO-tuned `(H0, s)` gate |
| **`hybrid_fixed_gate`** | **`14,162`** | Rescues small rises (`38→67`, `197→409`, `4→15`) & keeps major flood gains (`378` Hamirpur 2023, `797` Auraiya 2023) |
| `agra_hand_rf` *(trained on Agra 2023)* | `14,741` | Highest raw total (especially Etawah `3,513` & Agra in-sample `4,128`) |
