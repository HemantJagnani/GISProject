# 06 · Final Summary of Implemented Changes (Before vs. After)

This document records **every code change, bug fix, model upgrade, dataset refresh, UI enhancement, and verification result** implemented across `c:\GISProject`.

---

## 1. High-Level Before vs. After Comparison

| Area | Before | After | Measured Impact |
|---|---|---|---|
| **D8 HAND Computation** | `pure_hand_d8` traced to `river_mask \| (flow_acc >= 250)`, causing `> 5 km²` of tied `0.0` values in upland gullies | Added `hand_d8_river` (strict river-only D8 trace) computed in the same Priority-Flood pass | `pure_hand_d8` (`0` hits, AUC `0.7355`, AP `0.0270`) → `pure_hand_d8_river` (**`354` hits**, AUC **`0.8787`**, AP **`0.0554`**) |
| **Border Slope NaNs** | 1-px border NaNs dropped `2,312` Agra cells & `1,116` Kalpi edge cells | Added `_fill_border_nans()` (3×3 local valid mean) inside `extract_portable_features()` | Restores 100% edge morphometry coverage |
| **Portable Feature Set** | 4 features (`hand_river`, `hand_d8`, `log1p(dist)`, `log1p(slope)`) | **11 river-network-agnostic features** adding `hand_d8_river`, `slope_mean_3x3`, `tpi_150m`, `tpi_450m`, `hand_mean_3x3`, `hand_min_5x5`, `eff_slope_to_river`, and Geomorphic Flood Index (`gfi`) | Captures floodplain depressions, levees, and valley context with zero Yamuna-only leakage |
| **ML Architecture** | Single `RandomForestClassifier` (`n_estimators=50, max_depth=10`) | Added **LightGBM (`LGBMClassifier`)**, **XGBoost (`XGBClassifier`)**, **RF (`100, depth=12`)**, and **Rank-Averaged Ensemble** + **Gaussian-smoothed Stage-Hybrid Gate** | **+701 total hits** (`14,741 → 15,442` LightGBM), **+349 strict OOS hits** (`10,613 → 10,962` XGBoost), Mean AUC **`0.9433 → 0.9535`**, Mean AP **`0.2370 → 0.2530`**, Hybrid total **`15,395`** |
| **Critical Facility Fetch (OSM)** | Used `/api/0.6/map` (downloaded all nodes/buildings; failed on Agra city → **`0`** facilities) | Switched to **Overpass API (`out center tags;`)** querying only `amenity/emergency/social_facility` tags | Agra facilities: **`0` → `120`** (`74` hospitals, `19` schools, `8` colleges, `7` clinics, `6` police, `4` pharmacies, `2` doctors; **`23`** inside AHP High/Very High) |
| **Live CWC Priority Exporter** | Used 4-feature `RandomForestClassifier` | Upgraded to **11-feature Portable Morphometry Ensemble (`RF + LGB + XGB`) + Gaussian smoothing + `logistic_gate`** | Regenerated `exposure/priority_5km2_*.geojson` for all 6 reaches |
| **6-Reach Web GIS (`interactive_flood_map.html`)** | 2 models (`HAND RF`, `Yamuna RF`), 1 basemap (Esri), no legend, no AHP/Depth, no Kalpi stage slider, 0 Agra facilities | **6 model/layer modes**, **3 basemaps**, **Kalpi 95–111 m Stage Simulator (22 frames)**, **114 Agra + 21 other reach facility markers**, **Submerged roads**, **Dynamic Legend**, **Exposure card**, **Upgraded Pixel Probe** | Self-contained `10,265.5 KB` dashboard; `node --check` & all DOM/JSON checks passed |

---

## 2. Modified Files & Exact Changes

### 2.1 [analysis/hand_and_tributaries.py](file:///c:/GISProject/analysis/hand_and_tributaries.py)
- **`compute_priority_flood_d8_hand()`:** Now computes both `hand_d8` and **`hand_d8_river`** (tracing D8 flow strictly to `river_mask & valid`) in a single Priority-Flood pass, fixing the upland `flow_acc >= 250` zero-tie issue without duplicating runtime.
- **New helpers:** `PORTABLE_FEATURE_NAMES`, `_fill_border_nans()`, `extract_portable_features()`, `pct_rank()`.
- **`run_hand_benchmark()`:** Trains and evaluates `portable_morph_rf`, `portable_morph_lgb`, `portable_morph_xgb`, `portable_morph_ensemble`, and `pure_hand_d8_river` alongside all original baseline models, saving updated metrics and LightGBM feature importances to [regional/hand_transfer_benchmark.json](file:///c:/GISProject/regional/hand_transfer_benchmark.json).

### 2.2 [analysis/stage_hybrid_model.py](file:///c:/GISProject/analysis/stage_hybrid_model.py)
- Preserved all existing 4-feature evaluations (`agra_hand_rf`, `loro_hand_rf`, `hybrid_fixed_gate`, `hybrid_loro_gate`).
- Added 11-feature Portable Morphometry Ensemble training (both Agra-only and strict 6-reach Leave-One-Reach-Out) with $\sigma = 0.7$ Gaussian spatial smoothing (`gaussian_filter`) and logistic stage gating (`agra_morph_ensemble`, `loro_morph_ensemble`, `hybrid_agra_morph_fixed_gate`, `hybrid_loro_morph_fixed_gate`, `hybrid_loro_morph_loro_gate`), saving full results to [regional/stage_hybrid_benchmark.json](file:///c:/GISProject/regional/stage_hybrid_benchmark.json).

### 2.3 [analysis/live_cwc_monitor.py](file:///c:/GISProject/analysis/live_cwc_monitor.py)
- Upgraded `run_monitor()` priority exporter from the 4-feature RF to the **11-feature Portable Morphometry Ensemble (`RF + LightGBM + XGBoost`) + Gaussian smoothing + `logistic_gate`**.
- Re-executed `--no-asf` to refresh [exposure/live_cwc_alert_status.json](file:///c:/GISProject/exposure/live_cwc_alert_status.json) and all 6 `exposure/priority_5km2_*.geojson` files.

### 2.4 [analysis/facility_population_exposure.py](file:///c:/GISProject/analysis/facility_population_exposure.py)
- Replaced the `/api/0.6/map` XML endpoint with **Overpass API (`out center tags;`)** across three fallback endpoints (`overpass-api.de`, `overpass.kumi.systems`, `lz4.overpass-api.de`) with `--refresh` and `--offline` CLI flags.
- Added fallback polygon containment for `priority_5km2_<reach>.geojson` when a reach lacks a standalone `*-terrain-rf-prob.tif` (e.g., Etawah).
- Re-populated [exposure/facilities_cache/agra_facilities.json](file:///c:/GISProject/exposure/facilities_cache/agra_facilities.json) (`120` facilities) and updated [exposure/facility_and_population_exposure.json](file:///c:/GISProject/exposure/facility_and_population_exposure.json).

### 2.5 [analysis/build_all_reaches_map.py](file:///c:/GISProject/analysis/build_all_reaches_map.py) → [interactive_flood_map.html](file:///c:/GISProject/interactive_flood_map.html) & React Frontend (`frontend/`)
- **6 Overlay Modes:** `Morph Ens (LGB+XGB+RF)` *(default)*, `HAND + Trib RF`, `Yamuna-Only RF`, `5 km² Diff (Ens vs Yam)`, `AHP 5-Tier` (Agra, Bateshwar, Etawah, Auraiya, Kalpi), and `2D Flood Depth (m)` (Agra & Kalpi).
- **3 Basemaps:** `Satellite` (Esri World Imagery), `Streets` (OpenStreetMap), `Dark` (CartoDB Dark Matter).
- **Kalpi Interactive CWC Stage Simulator:** Pre-renders all 22 8-connected flood masks (`95.0–111.0 m MSL`) with slider + jump presets (`96m Obs`, `107m Warn`, `108m Danger`, `110.2m HFL`), displaying area, volume, depth, submerged road km, and Tari Bulanda evacuation severance status.
- **Critical Facilities & Submerged Roads:** Renders category-colored facility markers (`114` in Agra, `16` in Etawah, `3` in Hamirpur, `2` in Auraiya) with exposure popups, plus coral-red submerged road highlights.
- **Dynamic Legend, Exposure Card & Upgraded Pixel Probe:** Adds `TPI (150 m)`, `Morphometry Ens Score`, `AHP Tier`, and `2D Hydraulic Depth` to click-anywhere probing, while preserving every DOM selector expected by [check_web_map.py](file:///c:/GISProject/analysis/check_web_map.py).
- **ROC-AUC, Average Precision (AP), & Area-Budget Recall Plots:**
  - Exported exact sampled ROC `(FPR, TPR)` curves, Precision-Recall `(Recall, Precision)` curves, and `1, 2, 5, 10, 20 km²` Area-Budget Recall curves across all 12 reach-episodes to [regional/evaluation_curves.json](file:///c:/GISProject/regional/evaluation_curves.json).
  - Embedded interactive SVG charts directly inside [interactive_flood_map.html](file:///c:/GISProject/interactive_flood_map.html) (`ROC / AP / Budget Plots` drawer).
- **Modular React + TypeScript + Vite Frontend (`frontend/`, no backend required):**
  - Created maintainable component architecture (`TopNavbar`, `SidebarControls`, `FloodMap`, `AnalyticsPanel` with Recharts, `ExposureCard`, `LegendCard`, `PixelProbeCard`, `useFloodData`, `types/flood.ts`) consuming static JSON + PNG assets exported by `build_all_reaches_map.py` into `frontend/public/data/`.
  - Verified clean TypeScript + Vite production build (`tsc -b && vite build`).

---

## 3. Detailed Before vs. After Benchmark Numbers

### 3.1 Agra-Trained Models Across All 12 Reach-Episodes (5 km² Equal-Area Budget)
*(Source: [regional/hand_transfer_benchmark.json](file:///c:/GISProject/regional/hand_transfer_benchmark.json))*

| Model | Total Hits (12 Events) | Strict OOS Hits (11 Unseen) | Mean ROC-AUC | Mean AP |
|---|---:|---:|---:|---:|
| `nearest_yamuna` *(Baseline)* | `6,114` | `4,463` | `0.8679` | `0.0887` |
| `nearest_full_rivers` | `5,257` | `3,548` | `0.9158` | `0.0950` |
| `pure_hand_d8` *(Before fix)* | `0` | `0` | `0.7355` | `0.0270` |
| `pure_hand_d8_river` *(After fix)* | **`354`** | **`354`** | **`0.8787`** | **`0.0554`** |
| `baseline_yamuna_rf` *(3-feat RF)* | `14,063` | `10,052` | `0.9200` | `0.2157` |
| `hand_full_river_rf` *(Previous best 4-feat RF)* | `14,741` | `10,613` | `0.9433` | `0.2370` |
| `portable_morph_ensemble` *(RF+LGB+XGB)* | **`15,276`** | **`10,825`** | `0.9517` | `0.2523` |
| `portable_morph_xgb` *(11-feat XGBoost)* | `15,294` | **`10,962`** | **`0.9535`** | **`0.2530`** |
| `portable_morph_lgb` *(11-feat LightGBM)* | **`15,442`** | `10,956` | `0.9494` | `0.2516` |

### 3.2 Stage-Conditioned Hybrid Benchmark (12 Reach-Episodes)
*(Source: [regional/stage_hybrid_benchmark.json](file:///c:/GISProject/regional/stage_hybrid_benchmark.json))*

| Model | Total 5 km² Hits (12 Events) | Change vs. Prior Equivalent |
|---|---:|---|
| `loro_hand_rf` *(Prior LORO RF)* | `13,855` | — |
| `hybrid_fixed_gate` *(Prior LORO Hybrid)* | `14,162` | — |
| `hybrid_loro_morph_fixed_gate` *(New LORO Morph Ens Hybrid)* | **`14,235`** | **`+73` over `hybrid_fixed_gate`, `+380` over `loro_hand_rf`** |
| `agra_hand_rf` *(Prior Agra 4-feat RF)* | `14,741` | — |
| `agra_morph_ensemble` *(New Agra 11-feat Ensemble)* | **`15,276`** | **`+535`** |
| **`hybrid_agra_morph_fixed_gate`** *(New Agra Morph Ens + Stage Gate)* | **`15,395`** | **`+654`** |

### 3.3 Reach-by-Reach Highlights (Before `hand_full_river_rf` → After New Models)
- **Agra Jul 2023 (`+5.48 m`):** `4,128` → **`4,486`** (`portable_morph_lgb`) / `4,451` (`portable_morph_ensemble`)
- **Agra Jul 2024 (`+0.17 m`):** `31` → **`67`** (`hybrid_agra_morph_fixed_gate`)
- **Bateshwar Jul 2023 (`+6.00 m`):** `3,778` → **`3,895`** (`portable_morph_xgb`) / `3,893` (`portable_morph_ensemble`)
- **Bateshwar Jul 2024 (`+0.55 m`):** `245` → **`418`** (`hybrid_loro_morph_fixed_gate`) / `406` (`hybrid_agra_morph_fixed_gate`)
- **Bateshwar Aug 2022 (`+0.21 m`):** `5` → **`15`** (`hybrid_agra_morph_fixed_gate` & `hybrid_loro_morph_fixed_gate`)
- **Auraiya Jul 2023 (`+1.55 m`):** `759` → **`981`** (`portable_morph_xgb`) / `943` (`hybrid_agra_morph_fixed_gate`)
- **Auraiya Aug 2022 (`+4.55 m`):** `693` → **`844`** (`hybrid_loro_morph_fixed_gate`)
- **Kalpi Jul 2023 (`+1.62 m`):** `697` → **`754`** (`portable_morph_lgb`, **`97.5%` recall** of `773` cells in 5 km²)
- **Kalpi Aug 2022 (`+5.25 m`):** `352` → **`544`** (`hybrid_loro_morph_fixed_gate`) / `440` (`portable_morph_xgb`)
- **Hamirpur Aug 2022 (`+6.63 m`):** `200` → **`248`** (`portable_morph_ensemble`, vs `50` Yamuna-RF and `18` Nearest-Yamuna)
- **Hamirpur Jul 2023 (`+1.68 m`):** `340` → **`402`** (`portable_morph_xgb`) / `398` (`portable_morph_lgb`)

---

## 4. Verification Status (All Executed From Terminal, No Browser)

1. **`python -m analysis.test_extensions`** → **`ALL EXTENSION UNIT & ARTIFACT TESTS PASSED!`**
2. **`node --check` on extracted `<script>` of `interactive_flood_map.html`** → **`PASSED`** (zero JavaScript syntax errors).
3. **Terminal DOM, PNG, Probe, Facility & Stage Simulator JSON Verification:**
   - Every `getElementById(...)` ID in JavaScript verified present in HTML, including `check_web_map.py` selectors (`#btn-reach-agra`, `#btn-reach-kalpi`, `#chk-roads`, `#probe-body`).
   - All embedded PNG overlays decoded and verified (`\x89PNG`), all `probe` grids verified shape-consistent, all `22` Kalpi stage simulator frames verified, and all `114` Agra + `16` Etawah + `3` Hamirpur + `2` Auraiya facility markers verified.
