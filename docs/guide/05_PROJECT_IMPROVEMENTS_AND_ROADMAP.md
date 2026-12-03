# 05 · Improvement Roadmap (Accuracy, Architectures, Features & UI)

This document lays out **concrete, time-prioritized improvements** across modeling accuracy, feature engineering, alternative/combined architectures, data quality, functionality, and the Interactive Web UI—backed by **empirical benchmark experiments** run directly on all 6 reaches and 12 flood episodes.

---

## 1. Empirical Findings: What Actually Improves Accuracy?

Before recommending architectures blindly, we tested **portable morphometric features + multiple ML/Deep Learning architectures** directly across all 12 reach-episodes (both **Agra-only training** and strict **Leave-One-Reach-Out**).

### 1.1 Two Bugs / Traps Uncovered in the Current Models
1. **The `hand_d8` Zero-Tie Bug (`hand_and_tributaries.py`):**
   `drainage_mask = river_mask | (flow_acc >= 250)` marks upland dry gullies with `hand_d8 = 0.0`, creating `> 5 km²` of tied zeros. Because `area_limited_recall` never splits a tied score group, `pure_hand_d8` got **`0` hits at 5 km² on all 12 events**. Computing D8 HAND strictly to mapped rivers (`stream_acc_threshold=inf`) removes the upland zero-ties.
2. **The Yamuna-Only Leakage Trap (Verified Experimentally):**
   When we included `log_dist_yamuna` and `rel_h_yamuna` alongside `hand_river` and `dist_full_rivers` on Agra-only training, LightGBM/RF learned to rely heavily on Yamuna-only distance (`408` splits) and **collapsed on Hamirpur** (`236 → 58` hits) because Agra has no Betwa tributary! Keeping features **strictly river-network-agnostic** (measured relative to `full_rivers`, never `yamuna`-only) avoids this trap completely.
3. **1-Pixel Slope Border NaNs:**
   `agra-pilot-slope-degrees.tif` (`2,312` NaNs) and `auraiya-slope-degrees.tif` (`1,116` NaNs) drop valid edge pixels. A 3×3 local-mean fill restores 100% grid coverage cleanly.

### 1.2 Measured Benchmark: New Features & Architectures (Agra-Only Training, All 12 Events)
We added **7 purely DEM-derived portable morphometric & spatial-context features** (requiring zero external downloads, computed in `< 2s` via `scipy.ndimage`) to create an **11-feature portable set**:
- `hand_river`, `hand_d8_river_only`, `log1p(dist_full_rivers)`, `log1p(slope)`, `slope_mean_3x3`
- **Multi-Scale Topographic Position Index (TPI):** `tpi_150m` (`dem - 5×5 mean`) and `tpi_450m` (`dem - 15×15 mean`) to separate local floodplain depressions/oxbows (`TPI < 0`) from levees/ridges (`TPI > 0`)
- **Neighborhood HAND Context:** `hand_river_mean_3x3`, `hand_river_min_5x5`
- **Effective Slope to River:** `hand_river / (dist_full_rivers + 30.0)`
- **Geomorphic Flood Index (GFI):** `log1p(flow_acc) - log1p(max(hand_river, 0))`

Then we benchmarked **Random Forest (RF)**, **HistGradientBoosting**, **LightGBM**, **XGBoost**, a **PyTorch 2D Dilated Fully-Convolutional Network (35 epochs, receptive field ~450 m)**, **Gaussian spatial smoothing ($\sigma = 0.7$)**, and **Stage-Conditioned Hybrid Ensembles**:

| Model (Trained Strictly on Agra Jul 2023) | Total 5 km² Hits (12 Events) | Strict OOS Hits (11 Unseen Events) | Mean ROC-AUC | Mean AP | Notable Gains vs. Baseline |
|---|---:|---:|---:|---:|---|
| **Baseline 4-feat HAND RF** *(current)* | `14,741` (`14,774` fixed D8) | `10,613` (`10,652` fixed D8) | `0.9416` | `0.2439` | Current benchmark |
| **11-feat Random Forest** | `14,045` | `9,767` | `0.9386` | `0.2398` | Plain RF struggles with correlated 11 feats |
| **11-feat PyTorch 2D Dilated CNN** | `12,444` | `8,964` | `0.9324` | `0.1781` | Beats RF on Kalpi 2022 (`453` vs `310`), needs multi-reach training |
| **11-feat HistGradientBoosting** | `15,183` | `10,798` | `0.9470` | `0.2474` | Pure scikit-learn, no extra dependencies |
| **11-feat XGBoost** | `15,207` | `10,848` | **`0.9510`** | `0.2516` | Best Mean AUC (`+0.0094`); Auraiya 2023: `759 → 1,001` |
| **11-feat LightGBM** | **`15,367`** | `10,881` | `0.9483` | `0.2522` | **+626 Total / +268 OOS hits**; Kalpi 2023: `697 → 759` (`98.2%` recall!), Hamirpur 2023: `340 → 398` |
| **Stage-Hybrid Ensemble (`Bank-Prox` + Smoothed `RF+LGB+XGB`)** | `15,358` | **`10,933`** | `0.9487` | **`0.2570`** | **Best OOS Hits (`+320`) & Best Mean AP (`+0.0131`)**; fixes small rises (`69` Agra 2024, `405` Bateshwar 2024, `15` Bateshwar 2022) |
| **CNN + GBDT Stage-Hybrid** | `14,870` | `10,629` | `0.9462` | `0.2414` | Best on Hamirpur Jul 2023 (`406` hits) & Bateshwar Jul 2024 (`425` hits) |

**Clear Architectural Takeaway:**
1. **Replacing/Combining Depth-10 RF with LightGBM + XGBoost + 11 Portable Morphometric Features + Stage-Conditioned Bank Gate** gives an immediate **+320 strict out-of-sample hits** and boosts Mean AP from `0.2439 → 0.2570` in **< 20 seconds** on CPU.
2. **2D CNN / U-Net alone** overfits when trained on only 1 image (Agra), *but* shines on broad backwater events (Kalpi 2022: `453` hits) and helps when blended (`0.35 CNN + 0.65 GBDT`) or trained multi-reach (LORO).

---

## 2. Time-Constrained Improvement Plan

Because you have a **time constraint**, here are the upgrades split into three realistic tiers:

### Tier 1 — Quick Wins (1–3 Hours Total, Highest Impact / Effort Ratio)
1. **Upgrade the ML Engine to `LightGBM + XGBoost + RF` Rank-Ensemble + 11 Portable Features:**
   - Replace the 4-feature `RandomForestClassifier` in `hand_and_tributaries.py` and `stage_hybrid_model.py` with the 11-feature portable set (`TPI`, `GFI`, `effective slope`, `3×3/5×5 HAND stats`, river-only `hand_d8`) + `RankAvg(RF, LightGBM, XGBoost)` + `logistic_gate` (`+320` OOS hits, `~15s` runtime).
2. **Fix the `1-px` Slope NaNs & `pure_hand_d8` Zero-Ties:**
   - Fill border slope NaNs with 3×3 local mean (`+2,312` cells in Agra, `+1,116` in Auraiya).
   - Compute `hand_d8_river_only` alongside `flow_acc`.
3. **Fix Agra Critical Facility Fetch (`facility_population_exposure.py`):**
   - Agra currently shows `0` facilities because `/api/0.6/map` rejects dense city bboxes. Switching to **Overpass API** (just like `fetch_real_osm_roads.py` already does, querying `node["amenity"~"hospital|school|police|shelter"]` in 4 tiled sub-boxes) will immediately populate Agra's real hospitals, schools, and shelters.
4. **Upgrade the Web UI (`build_all_reaches_map.py` → `interactive_flood_map.html`) with Existing Repo Data That Isn't Shown Yet:**
   Look at all the awesome data already computed on disk that the 6-reach HTML map doesn't even display yet:
   - **Basemap Switcher:** Add **OpenStreetMap** and **CartoDB Dark** toggles alongside Esri Satellite (currently only Esri is loaded in `build_all_reaches_map.py`, whereas the older 2-reach map had 3 basemaps).
   - **AHP 5-Tier Susceptibility Overlay:** Display `ahp-five-levels.tif` for Agra, Bateshwar, Etawah, Auraiya (and `kalpi-agra-ahp-score.tif` for Kalpi) right inside the model switcher!
   - **2D Hydraulic Flood Depth Overlay & Tooltip:** Embed `agra-flood-depth-meters.tif` and `kalpi-flood-depth-meters.tif` (blue depth colormap `0–3.5 m`) and show modeled depth in the Pixel Probe!
   - **Kalpi Interactive Stage Simulator Slider (`95.0–111.0 m`):** Using `exposure/gauge_stage_inundation_curves.json` + precomputed flood-extent masks (or client-side threshold on `DEM - gradient`), let the user drag a river-stage slider from `95 m` to `111 m`, watch flooded hectares, volume (MCM), submerged road km, and CWC **Warning (`107 m`) / Danger (`108 m`) / HFL (`110.2 m`)** badges update live!
   - **Critical Facility Pins & Legend:** Plot `exposure/facilities_cache/*_facilities.json` as clickable hospital/school markers, and add a **continuous color legend bar** (`0.0 → 1.0`) + **Model Comparison Diff Layer** (green = both agree, amber = HAND RF only, purple = Yamuna RF only).

---

### Tier 2 — Medium Scope (1–2 Days, High Scientific & Operational Value)
1. **Run Dual-Pol (`VV + VH`) Radar Processing (`analysis/dual-pol-radar.xml`):**
   - All 8 `.zip` files already contain `VH`. Running ESA SNAP with `dual-pol-radar.xml` and `dual_pol_flood_screen()` will capture **flooded crops/vegetation** (`VH`) that `VV < -17 dB` currently misses (remember the `2,161` near-miss cells in Hamirpur 2022 and `242` optical-only hits in Hamirpur 2023!).
2. **Decouple In-Channel Sandbars (`Class 80`) from Floodplain Inundation:**
   - Extend `regional/{agra,kalpi}-landcover-2021.tif` to Bateshwar, Etawah, Auraiya, and Hamirpur (WorldCover tiles are free). Report two separate scores everywhere: **(a) Total New Water** and **(b) Out-of-Bank Floodplain New Water (`Class != 80`)** so low-stage channel shifts (`85%` Class 80 in Agra 2024) don't distort floodplain metrics.
3. **Smoothed River-Bed HAND (`hand_river_smooth`):**
   - Replace raw `dem[nearest_river_pixel]` (which can hit bridge decks/banks, causing `-12.98 m` HAND in Hamirpur) with the **local 20th-percentile elevation along a 500 m river window** so bridges and embankments don't corrupt HAND.
4. **Extend OSM Roads, WorldCover & Evacuation Routing to All 6 Reaches:**
   - Currently only Agra and Kalpi have OSM road shapefiles (`fetch_real_osm_roads.py`), hydraulic depth, and evacuation graphs. Running Overpass road queries + `compute_water_depth.py` + `network_evacuation_routing.py` for **Bateshwar, Etawah, Auraiya, and Hamirpur** makes all 6 reaches uniform in the UI.
5. **Multi-Reach LORO 2D Dilated CNN / U-Net Ensemble:**
   - Train the PyTorch 2D Dilated FCN across 5 reaches (LORO) instead of 1 reach (Agra) with focal + dice loss (`pos_weight` capped), and ensemble it (`0.30 CNN + 0.70 LightGBM/XGBoost`).

---

### Tier 3 — Larger Extensions (3–5+ Days, If Time Permits Later)
1. **Swap Copernicus DSM for Bare-Earth FABDEM (`regional/fabdem/`):**
   - `label_cleanup_and_dem_audit.py` already has a drop-in slot for `regional/fabdem/*.tif` and proved Copernicus DSM has `+1.22 m` to `+2.46 m` bias on trees and buildings (`26%–29%` of Agra & Kalpi). Dropping in FABDEM removes canopy/building elevation artifacts and improves urban flood detection and road-elevation checks.
2. **Drop in WorldPop 100 m Rasters (`regional/worldpop/`) & Multi-Sensor NISAR/VIIRS (`regional/multi_sensor/`):**
   - Both directories already have plug-in hooks in `facility_population_exposure.py` and `multi_sensor_fusion.py`.
3. **Stage-Aware Hydraulic + ML Hybrid:**
   - Instead of only blending `bank_rank` and `RF` via `logistic_gate(rise)`, compute a **physically constrained HAND threshold mask** (`hand_river <= stage_rise + margin` connected to the river) and use ML to rank pixels *within* the hydraulically reachable corridor.
4. **Lightweight FastAPI / Local Server Backend (Optional):**
   - Currently `interactive_flood_map.html` is a static file (`~5.3 MB`) with pre-rendered `60×60` probe grids. Moving to a tiny FastAPI + Leaflet backend (or GeoTIFF tile endpoint) would give full **30 m native pixel probing**, live on-demand CWC polling from a browser "Refresh Gauge" button, and interactive origin→shelter click-to-route evacuation paths.

---

## 3. Recommended Action Plan Under Tight Deadline

If you only have **half a day to 1 day**, do these **3 high-ROI items first**:
1. **Model Accuracy:** Adopt **11-feature Portable Morphometry + LightGBM/XGBoost + Stage-Hybrid Gate** (`+320` OOS hits, `+0.013` Mean AP, zero extra data needed).
2. **Data/Facility Gap:** Patch `facility_population_exposure.py` to use tiled Overpass API so Agra's hospitals/schools appear.
3. **Web UI:** Upgrade `build_all_reaches_map.py` to add **Basemap switcher, Colorbar legend, AHP & Depth layers, Facility pins, and the Kalpi 95–111 m Stage Simulator slider**—turning the current static viewer into a rich, interactive decision-support dashboard!
