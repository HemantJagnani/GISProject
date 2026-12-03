# Lower Yamuna Flood Analysis — Complete Project Guide, Methodology & Results

> **Audience:** Written for someone with **zero prior background** in Geographic Information Systems (GIS), radar satellite remote sensing, hydrology, or this specific codebase. Every concept, dataset, script, experiment, and result in the repository is explained from the ground up.

---

## Table of Contents

1. [What This Project Is About (Plain-English Overview)](#1-what-this-project-is-about-plain-english-overview)
2. [Essential Background Concepts (Zero Prior Knowledge Needed)](#2-essential-background-concepts-zero-prior-knowledge-needed)
3. [Project Evolution: From Course Proposal to Multi-Reach Benchmark](#3-project-evolution-from-course-proposal-to-multi-reach-benchmark)
4. [Study Area: The Six Reaches Along the Yamuna River](#4-study-area-the-six-reaches-along-the-yamuna-river)
5. [Datasets & Data Sources Used](#5-datasets--data-sources-used)
6. [End-to-End Technical Methodology (How the Pipeline Works)](#6-end-to-end-technical-methodology-how-the-pipeline-works)
7. [Complete Results Across All Experiments](#7-complete-results-across-all-experiments)
   - [7.1 July 2023 Five-Reach Radar Inventory](#71-july-2023-five-reach-radar-inventory)
   - [7.2 AHP Multi-Criteria Susceptibility & Sensitivity Results](#72-ahp-multi-criteria-susceptibility--sensitivity-results)
   - [7.3 Agra → Kalpi 7-Feature ML Benchmark, Feature Importance & Ablation](#73-agra--kalpi-7-feature-ml-benchmark-feature-importance--ablation)
   - [7.4 Multi-Event & Gauge-Aware Comparison (4-Event Leave-One-Out)](#74-multi-event--gauge-aware-comparison-4-event-leave-one-out)
   - [7.5 Geographic Transfer Across July 2023 Reaches (Etawah, Bateshwar, Auraiya)](#75-geographic-transfer-across-july-2023-reaches-etawah-bateshwar-auraiya)
   - [7.6 Fresh Out-of-Episode Tests (2022 & 2024)](#76-fresh-out-of-episode-tests-2022--2024)
   - [7.7 New-Reach Spatial Transfer (Hamirpur) & The Betwa Tributary Discovery](#77-new-reach-spatial-transfer-hamirpur--the-betwa-tributary-discovery)
   - [7.8 Independent Sentinel-2 Optical Corroboration](#78-independent-sentinel-2-optical-corroboration)
   - [7.9 Land-Cover Exposure, Hydraulic Depth, Roads, Stage Curves & Evacuation Routing](#79-land-cover-exposure-hydraulic-depth-roads-stage-curves--evacuation-routing)
8. [Interactive Map, QGIS Projects & Automated Verification Suite](#8-interactive-map-qgis-projects--automated-verification-suite)
9. [Key Scientific Takeaways, Honest Limitations & Open Gaps](#9-key-scientific-takeaways-honest-limitations--open-gaps)
10. [Repository File Map & How to Run Things](#10-repository-file-map--how-to-run-things)

---

## 1. What This Project Is About (Plain-English Overview)

Every monsoon season (roughly June–September), the **Yamuna River** in northern India swells from intense rainfall and upstream water releases. In **July 2023**, the Yamuna reached historic flood levels (peaking at **208.66 m** at Delhi), submerging farmland, roads, and settlements downstream.

To prepare for floods, disaster planners usually rely on physics-based hydraulic simulators (such as HEC-RAS), which require detailed riverbed bathymetry surveys, cross-sections, and flow measurements across hundreds of kilometres—data that is rarely available across large river corridors.

This project asks three linked, practical questions using **free satellite data and open-source GIS/Python tools**:

1. **Terrain Susceptibility ("Where does the shape of the land make flooding likely?"):** Using elevation, slope, river distance, and drainage data, can we score every 30 m × 30 m square of land so emergency teams know which areas to inspect or prioritize first?
2. **Satellite Flood Detection ("Where did water actually appear on specific flood dates?"):** Using all-weather **Sentinel-1 radar satellites**, where did land turn into open water between a pre-flood date and a flood-peak date?
3. **Model Transfer & Infrastructure Exposure ("Do models trained in one city work elsewhere, and what is at risk?"):** If we train a Machine Learning model on **Agra** (July 2023), does it accurately rank flood-prone land hundreds of kilometres downstream in **Bateshwar, Etawah, Auraiya, Kalpi, and Hamirpur** across different flood years (**2022, 2023, 2024**)—and does it beat a dead-simple baseline that just checks the land nearest the river first? Finally, which crops, buildings, and roads overlap the flood maps?

**Core Design Principle:** Rather than claiming to predict exact daily floodwater boundaries, the project frames scoring models as **prioritization/ranking tools under fixed inspection budgets** (for example: *"If you only have resources to inspect 5 km² of land in a reach, how many actual satellite-detected flood cells do you catch?"*), and rigorously audits those models against **blind, SHA-256 frozen predictions**, **river gauge readings**, and **optical satellite imagery**.

---

## 2. Essential Background Concepts (Zero Prior Knowledge Needed)

If you are new to GIS or satellite flood mapping, here is every technical term used in this project:

- **GIS & QGIS:** A Geographic Information System (GIS) links data to exact coordinates on Earth. **QGIS** is the free, open-source desktop software used to view, process, and style these maps (`.qgz` files in this repo).
- **Raster vs. Vector Data:**
  - A **raster** (`.tif` GeoTIFF) is a grid of pixels (squares), like a digital photograph where each pixel stores a number (e.g., elevation in metres, or flood probability from `0.0` to `1.0`). In this project, every analysis grid uses **30 m × 30 m pixels** (`900 m²` = `0.09 hectares` = `0.0009 km²`) in coordinate system **EPSG:32644 (WGS 84 / UTM Zone 44N)**, where distances are measured in metres.
  - A **vector** (`.shp` Shapefile or `.geojson`) stores points (river gauges), lines (river centrelines, roads), or polygons (flood patches, study boundaries).
- **DEM (Digital Elevation Model):** A raster where each pixel's value is the ground height above mean sea level (MSL) in metres. Used to derive **slope** (steepness in degrees), **flow accumulation**, and **Topographic Wetness Index (TWI)**.
- **SAR (Synthetic Aperture Radar — Sentinel-1):** Unlike a camera (optical satellite), radar sends microwave pulses down to Earth and measures how strongly they bounce back (**backscatter**, measured in decibels, **dB**).
  - **Crucial advantage:** Radar sees right through thick monsoon clouds and works day or night.
  - **Why water looks dark in radar:** Rough land, crops, and buildings scatter radar signals back toward the satellite (higher dB, e.g., `-8` to `-14 dB`). Calm, flat open water acts like a mirror, reflecting the radar beam *away* from the satellite, producing a very weak return (low dB, e.g., `< -17 dB`).
  - **"Possible New Water" (our ground-truth label):** By comparing a *before* radar image and a *during/after* radar image on the exact same grid, pixels that drop from land-like (`>= -17 dB`) to water-like (`< -17 dB`) by more than `3 dB` are labeled `1` (**possible new water**). Pixels labeled `0` include *both* dry land and **unchanged permanent water** (like the main river channel that was already water in both images). Pixels outside satellite coverage are `255` (missing).
- **Optical Imagery (Sentinel-2 L2A SCL):** Normal sunlight-reflecting satellites. They cannot see through monsoon clouds, so they often fail during floods—but wherever both dates happen to be cloud-free, Sentinel-2's **Scene Classification Layer (SCL)** independently tells us whether a pixel was vegetation/bare land (`4`/`5`) or water (`6`). This serves as an independent cross-check on radar detections.
- **River Gauge (CWC):** A physical water-level measuring station operated by India's Central Water Commission (CWC), reporting river surface height in metres above MSL.
- **AHP (Analytic Hierarchy Process):** A structured expert-weighting method where pairs of terrain factors (e.g., river distance vs. slope) are compared to produce mathematically checked weights summing to `1.0` (with a **Consistency Ratio CR < 0.10** ensuring logical consistency).
- **Random Forest (RF) & GBDT:** Machine learning models built from ensembles of decision trees that learn non-linear combinations of terrain features associated with past radar flood detections.
- **Evaluation Metrics Under Rare Events (Class Imbalance):** Typically only **0.3% to 2.9%** of pixels in a study window are flooded (`1`). Because ~97–99.7% are `0`:
  - **ROC-AUC** (0.5 = random, 1.0 = perfect) measures how often a randomly chosen flooded cell scores higher than a randomly chosen non-flooded cell. *Warning:* ROC-AUC can look very high (> 0.95) even when a threshold produces many false alarms!
  - **Average Precision (AP / PR-AUC)** measures how well true flood cells concentrate at the very top of the ranking (baseline = prevalence, e.g., `0.01`).
  - **Area-Budget Recall (e.g., 5 km² budget):** Flags the top-scoring `5 km²` (`~5,555` pixels of `0.0009 km²`) of each model and counts how many actual radar detections (`hits`) fall inside that fixed area. This puts Terrain ML and the "Nearest River First" baseline on a strictly fair, equal-area footing.

---

## 3. Project Evolution: From Course Proposal to Multi-Reach Benchmark

### Original Proposal (`docs/GIS_Project_Proposal_Project2.tex`)
- **Title:** *Multi-Criteria Flood Susceptibility Zonation and Inundation Extent Mapping Using AHP, Sentinel-1 SAR, and QGIS: A Case Study of Lower Yamuna River Basin*
- **Team:** Hemant Jagnani (`BT2024226`), Ayush Patel (`BT2024171`), Vraj Vashi (`BT2024062`), Aangir Doshi (`BT2024078`)
- **Initial Scope:** Extract morphometric parameters from a 12.5 m ALOS PALSAR DEM, build a 5-tier AHP susceptibility map, validate against July 2023 Sentinel-1 SAR (`AUC > 0.80` target), and quantify road/farmland/settlement exposure.

### How the Project Actually Grew Beyond the Proposal
While keeping the 5-tier AHP map, July 2023 SAR validation, ROC-AUC, and exposure accounting as the submitted core, the team executed an extensive engineering and scientific expansion documented in `docs/Lower Yamuna expansion plan.md`:

1. **DEM Resolution Correction:** 30 m **Copernicus GLO-30 DEM** was used consistently across all reaches instead of 12.5 m ALOS PALSAR (and documented transparently).
2. **Strict Train/Test Geographic Separation:** **Agra** was locked as the development/training area and **Kalpi** as an untouched holdout reach (`regional/study-design.txt`), later expanded to **4 more reaches** (**Bateshwar, Etawah, Auraiya, Hamirpur**).
3. **Machine Learning + Strong Baselines:** Added Random Forest, HistGradientBoosting, Logistic Regression, and tested them against a simple **Nearest-River-First** baseline and physical river-level rules under equal area budgets (`1, 2, 5, 10, 20 km²`).
4. **Cross-Reach Portability Trick:** Discovered that raw elevation fails across reaches (Agra river is ~146 m MSL; Kalpi is ~94 m MSL; Hamirpur is ~89 m MSL), so elevation was converted to **height relative to the reach's median river elevation** (pixels within 100 m of the mapped Yamuna).
5. **Pre-Registered / Frozen Blind Testing:** Before opening radar flood masks for new events (Kalpi Aug 2022, Auraiya Aug 2022, Bateshwar Jul 2024 & Aug 2022, Hamirpur Aug 2022 & Jul 2023), the frozen model predictions were hashed with **SHA-256** in experiment manifests so zero parameter tuning or leakage could occur after seeing test labels.
6. **CWC Gauge Integration & Multi-Episode Testing:** Matched every Sentinel-1 pass to real CWC telemetry within ~15–17 minutes of satellite overpass (`2022`, `2023`, `2024`).
7. **Tributary Confluence Investigation:** Testing on Hamirpur revealed that distance to the Yamuna alone misses flooding along the **Betwa** tributary, motivating a **Nearest-Either-River** analysis.
8. **Independent Optical Audits:** Evaluated Sentinel-2 L2A SCL scenes to test whether radar detections were optically corroborated and exposed how severe monsoon cloud cover limits optical checks.
9. **Hydraulic Depth, Stage Rating Curves & Graph Routing:** Upgraded depth estimation from a flat-pool quantile to a 2D Huber-regularized hydraulic slope surface, fetched real OpenStreetMap roads via Overpass, built CWC stage-damage curves (`95–111 m`), and ran NetworkX evacuation severance simulations.

---

## 4. Study Area: The Six Reaches Along the Yamuna River

All six study windows lie along the Middle-to-Lower Yamuna corridor in Uttar Pradesh, projected to **EPSG:32644 (UTM 44N)** at **30 m × 30 m** cell size (`0.0009 km²/cell`):

| Reach (Upstream → Downstream) | Role in Study | CWC Gauge ID | Bounds (Lon/Lat EPSG:4326) | Valid Cells (July 2023 / Primary) | Median Near-River Elev (≤100 m) | Key Geographic Context |
|---|---|---|---|---:|---:|---|
| **1. Agra** | **Training / Dev Reach** | `001-LYDAGRA` | `~78.03°E–78.16°E, 27.10°N–27.27°N` *(from radar/probe)* | 315,240 (ML/AHP) / 317,552 (radar inv.) | **146.0 m** | Urban + agricultural floodplain (Yamuna Kinara Marg, Taj corridor); Orbit 63 |
| **2. Bateshwar** | **Transfer Reach** | `033-LYDAGRA` | `[78.51, 26.88, 78.64, 27.00]` | 198,428 (`452 × 439`) | **128.0 m** | Downstream of Agra; Orbit 63 (2023/2024) & Orbit 129 (Aug 2022) |
| **3. Etawah** | **Transfer Pilot** | `002-LYDAGRA` | `[78.92, 26.69, 79.05, 26.81]` | 197,100 (`450 × 438`) | **117.0 m** | Chambal & Sengur waterways excluded from mainstem distance; Orbit 63 |
| **4. Auraiya** | **Transfer Reach** | `005-LYDAGRA` | `[79.42, 26.37, 79.55, 26.49]` | 195,776 (`448 × 437`) | **104.0 m** | Sengur & canals excluded from mainstem distance; Orbit 129 |
| **5. Kalpi** | **Primary Holdout Reach** | `006-LYDAGR` | `[79.70, 26.10, 79.80, 26.16]` | 73,621 (inside holdout poly) / 73,845 (radar inv.) | **94.0 m** | Reserved holdout rectangle; NH-27 bridge & Tari Bulanda hamlet; Orbit 129 |
| **6. Hamirpur** | **New-Reach Spatial Transfer** | `016-LYDAGRA` | `[80.09, 25.90, 80.22, 26.02]` | 194,497 (Aug 2022) / 194,290 (Jul 2023) | *(from DEM near Yamuna)* | **Yamuna–Betwa confluence**; non-overlapping with all prior windows; Orbit 129 |

*Note on Kalpi missing cells:* In July 2023, Kalpi had `1,530` missing cells (`255`) out of `75,375` grid cells (`73,845` valid radar cells; `73,621` valid joint terrain+holdout cells). Bateshwar, Etawah, and Auraiya had `0` missing cells in July 2023.

---

## 5. Datasets & Data Sources Used

### 5.1 Sentinel-1A Radar Archives (8 Scenes, Stored via Git LFS)
All radar inputs are **Sentinel-1A IW GRDH (Interferometric Wide Swath, Ground Range Detected High-Resolution)**, VV polarization, 12-day repeat cycle:

| Episode | Relative Orbit & Direction | Before Scene (UTC / IST) | During Scene (UTC / IST) | Reaches Covered |
|---|---|---|---|---|
| **August 2022** | Orbit `129` (Ascending) | `2022-08-09 12:46:42 UTC` (`18:16:42 IST`) | `2022-08-21 12:46:43 UTC` (`18:16:43 IST`) | Bateshwar, Auraiya, Kalpi, Hamirpur |
| **June–July 2023** | Orbit `63` (Descending) | `2023-06-25 00:44:51 UTC` (`06:14:51 IST`) | `2023-07-19 00:44:52 UTC` (`06:14:52 IST`) | Agra, Bateshwar, Etawah |
| **June–July 2023** | Orbit `129` (Ascending) | `2023-06-17 12:46:44 UTC` (`18:16:44 IST`) | `2023-07-11 12:46:45 UTC` (`18:16:45 IST`) | Auraiya, Kalpi, Hamirpur |
| **July 2024** | Orbit `63` (Descending) | `2024-07-01 00:44:51 UTC` (`06:14:51 IST`) | `2024-07-13 00:44:51 UTC` (`06:14:51 IST`) | Agra, Bateshwar |

### 5.2 CWC River Gauge Measurements Matched to Each Pass
Matched using the archived CWC daily dataset (`diagram-chasing/cwc-flood-forecasts`, SHA-256 verified) and hourly CWC HHS API (`ffs.india-water.gov.in`):

| Reach (Station ID) | Episode | Before Level (m) | During Level (m) | Measured Rise (m) | Time Lag Before Pass |
|---|---|---:|---:|---:|---|
| **Agra** (`001-LYDAGRA`) | July 2023 | 146.46 | 151.94 | **+5.48 m** | 14.9 min (`06:00` vs `06:14:51 IST`) |
| **Agra** (`001-LYDAGRA`) | July 2024 | 146.30 | 146.47 | **+0.17 m** | 14.9 min |
| **Bateshwar** (`033-LYDAGRA`) | Aug 2022 | 130.68 | 130.89 | **+0.21 m** | 16.7 min |
| **Bateshwar** (`033-LYDAGRA`) | July 2023 | 127.54 | 133.54 | **+6.00 m** | 14.9 min |
| **Bateshwar** (`033-LYDAGRA`) | July 2024 | 127.25 | 127.80 | **+0.55 m** | 14.9 min |
| **Etawah** (`002-LYDAGRA`) | July 2023 | 115.65 | 121.14 | **+5.49 m** | 14.9 min |
| **Auraiya** (`005-LYDAGRA`) | Aug 2022 | 103.67 | 108.22 | **+4.55 m** | 16.7 min |
| **Auraiya** (`005-LYDAGRA`) | July 2023 | 100.32 | 101.87 | **+1.55 m** | 16.7 min |
| **Kalpi** (`006-LYDAGR`) | Aug 2022 | 98.61 | 103.86 | **+5.25 m** | 16.7 min *(prev-day mean rose +8.21 m to 106.50 m)* |
| **Kalpi** (`006-LYDAGR`) | July 2023 | 94.54 | 96.16 | **+1.62 m** | 16.7 min *(Warning=107.0 m, Danger=108.0 m, HFL=110.2 m)* |
| **Hamirpur** (`016-LYDAGRA`) | Aug 2022 | 92.72 | 99.35 | **+6.63 m** | 16.7 min |
| **Hamirpur** (`016-LYDAGRA`) | July 2023 | 88.55 | 90.23 | **+1.68 m** | 16.7–16.8 min |

### 5.3 Terrain, Hydrology, Land Cover, Roads & Optical Datasets
- **Elevation:** Copernicus GLO-30 DEM (`Copernicus_DSM_COG_10_*`), bilinearly resampled to 30 m in EPSG:32644; **Slope** computed in degrees via `gdal.DEMProcessing(..., "slope")`.
- **Local Drainage:** GRASS GIS 8.5 `r.watershed` inside a 0.05° buffered DEM window (`analysis/grass_reach_drainage.py`), outputting **Flow Accumulation** (`flow`) and **Topographic Wetness Index** (`wetness` / TCI). Negative flow accumulation flags cells receiving runoff from outside the buffered DEM window (e.g., 2.6% in Bateshwar, 3.1% in Etawah, 5.7% in Auraiya).
- **Regional Hydrology (Agra & Kalpi):** HydroSHEDS Asia 15-arcsecond (~400–460 m) upstream drainage area (`hyd_as_aca_15s.zip`) and D8 flow directions (`hyd_as_dir_15s.zip`), used to compute **upstream hectares** and **drainage density** (km/km² over links ≥ 1,000 ha in a 5×5 window).
- **River Geometry & Roads:** OpenStreetMap via OSM API (`prepare_reach_terrain.py`) for named **Yamuna** centrelines (explicitly filtering out tributaries like Chambal and Sengur for mainstem distance, and separately including **Betwa** for Hamirpur's confluence analysis), and Overpass API (`fetch_real_osm_roads.py`) for real road networks (`motorway`, `trunk`, `primary`, `secondary`, `tertiary`, `residential`, `unclassified`).
- **Land Cover:** **ESA WorldCover 2021 v200**, nearest-neighbour resampled to 30 m (`10` Tree Cover, `20` Shrubland, `30` Grassland, `40` Cropland, `50` Built-up, `60` Bare/Sparse, `80` Permanent Water, `90` Herbaceous Wetland).
- **Optical Corroboration:** **Sentinel-2 Level-2A** Scene Classification Layer (`SCL.tif`, 20 m native) via AWS Element84 Earth Search STAC API, nearest-neighbour aligned to 30 m.

---

## 6. End-to-End Technical Methodology (How the Pipeline Works)

### Step 1: Radar Preprocessing & Flood Labeling (`analysis/prepare_radar.py`, `analysis/build_reach.py`)
1. **ESA SNAP Graph (`*-radar.xml`):**
   - `Read` raw Sentinel-1 `.zip` → `Subset` to buffered reach polygon → `Calibration` (VV $\sigma^0$ linear backscatter) → `Terrain-Correction` (External Copernicus DEM with EGM correction, 20 m spacing, `EPSG:32644`) → `Write` GeoTIFF.
2. **Grid Alignment & Speckle Filtering:**
   - Warped to the exact 30 m reach DEM grid via GDAL `average` resampling.
   - Smoothed with a **3×3 median filter** (`scipy.ndimage.median_filter`) to suppress radar speckle noise.
   - Converted to decibels: $\sigma^0_{\text{dB}} = 10 \log_{10}(\text{smooth})$.
3. **Fixed Water-Change Screening Rule:**
   ```python
   possible_new_water = (before >= -17.0) & (after < -17.0) & (after < before - 3.0)
   ```
   - `1` = Newly water-like radar return on the later image.
   - `0` = Either persistently dry land, persistently inundated/permanent water, or drop ≤ 3 dB.
   - `255` = Missing radar coverage (`-9999` on either date).

### Step 2: Portable Feature Engineering (`analysis/train_advanced_ml_and_benchmark.py`, `analysis/evaluate_reach_transfer.py`)
Two feature sets are used in the project:
- **Full 7-Feature Set (Agra ↔ Kalpi benchmark):**
  1. `river_relative_height` = `elevation - median(elevation where 0 <= distance <= 100 m)`
  2. `log1p(max(distance, 0))` (metres to mapped Yamuna)
  3. `log1p(max(slope, 0))` (degrees)
  4. `wetness` (GRASS TWI)
  5. `log1p(abs(flow))` (GRASS flow accumulation magnitude)
  6. `log1p(max(upstream_ha, 0))` (HydroSHEDS)
  7. `drainage_density` (HydroSHEDS km/km²)
- **Portable 3-Feature Set (Cross-Reach Transfer across all 6 reaches):**
  Uses only the three features consistently available without HydroSHEDS/GRASS boundary artifacts:
  1. `river_relative_height` (m)
  2. `log1p(distance)` (m)
  3. `log1p(slope)` (degrees)
  *(Note: A 5-feature variant adding GRASS `wetness` and `log1p(|flow|)` was also tested on Bateshwar, Etawah, and Auraiya.)*

### Step 3: AHP Susceptibility Mapping (`susceptibility/build.py`, `analysis/transfer_ahp.py`)
- Uses 5 factors oriented toward flood proneness: `river_distance` (`low`), `elevation` (`low`), `slope` (`low`), `wetness` (`high`), `flow_magnitude` (`absolute_high`).
- Each factor is converted to percentile ranks `[0, 1]` within the reach (or mapped onto Agra's empirical percentile distribution in `transfer_ahp.py` for Kalpi).
- Pairwise comparison matrix upper triangle `[[2,3,3,5], [2,2,4], [1,2], [2]]` yields principal-eigenvector weights:
  - **River Distance:** `41.12%` (`0.4112`)
  - **Elevation:** `25.29%` (`0.2529`)
  - **Slope:** `13.33%` (`0.1333`)
  - **Wetness (TWI):** `13.33%` (`0.1333`)
  - **Flow Magnitude:** `6.94%` (`0.0694`)
  - **Consistency Ratio (CR):** `0.0041` (well below the `0.10` threshold).
- **Five Susceptibility Tiers:** Fixed equal-interval cuts on the weighted score: `< 0.2` (Tier 1: Very Low), `0.2–0.4` (Tier 2: Low), `0.4–0.6` (Tier 3: Moderate), `0.6–0.8` (Tier 4: High), `>= 0.8` (Tier 5: Very High).
- **Sensitivity Check:** Multiplies each factor's weight by `0.8` and `1.2` (10 perturbation trials, re-normalized to sum to 1) and measures how often `High/Very High` cells stay `High/Very High` (`high_stays_high`) and how often *any* cell keeps its exact tier (`same_tier_all_trials`).

### Step 4: Machine Learning Training, Spatial Folding & Freeze Protocol
- **Settings (`analysis/model-settings.json`):** `seed = 42`, `background_to_positive_ratio = 8` (for 7-feature Agra benchmark), `spatial_folds = 4` with `buffer_columns = 17` (~510 m buffer strips), `RandomForestClassifier(n_estimators=50, max_depth=10, class_weight="balanced")`, `HistGradientBoostingClassifier(max_iter=80, learning_rate=0.08, max_depth=5)`.
- **Decision Threshold Selection (Agra ↔ Kalpi):** Uses 4-fold spatially buffered out-of-fold predictions on Agra to maximize F1, yielding `tau = 0.8236`.
- **Pre-Registration / Prediction Freezing (`freeze_reach_predictions.py`, `build_hamirpur_terrain_and_freeze.py`):**
  1. Trains the 3-input RF on Agra July 2023.
  2. Verifies exact bit-for-bit reproduction of July 2023 baseline hits.
  3. Generates full-grid probability rasters (`*-terrain-rf-prob.tif`) and nearest-river rank rasters (`*-river-distance-rank.tif`) and records their **SHA-256 checksums** in JSON manifests *before* processing new test radar scenes.
- **Equal-Area Inspection Budget Evaluation (`compare_gauge_models.py`):** Ranks cells from highest to lowest score and selects the largest complete set of score-tied groups whose cumulative area is `<= 1, 2, 5, 10, 20 km²` (e.g., `5 km²` ≈ `5,555` cells).

### Step 5: Hydraulic Depth, Exposure & Evacuation Graph Modeling
- **Hydraulic Depth (`compute_water_depth.py`):** Finds dry shoreline pixels immediately adjacent (`3×3` dilation) to SAR-flooded cells, trims 5th–95th elevation percentiles, fits a robust 2D plane $\text{WSE}(x, y) = c_0 + c_x (x - x_0) + c_y (y - y_0)$ using **Huber Regression**, and computes $d(x,y) = \max(0, \text{WSE}(x,y) - \text{DEM}(x,y))$.
- **Stage-Inundation Rating Curves (`stage_inundation_simulator.py`):** Steps Kalpi gauge stage from `95.0 m` to `111.0 m MSL` along the calibrated hydraulic slope (`cx = -0.000243`, `cy = -0.000110`), keeping only cells **8-connected** to the active riverbed (`distance <= 40 m`) to avoid falsely flooding disconnected interior pits. Flags roads submerged to `>= 0.30 m` (vehicle stalling depth).
- **Topological Evacuation Routing (`network_evacuation_routing.py`):** Splits Kalpi OSM road ways at shared junction vertices into a `NetworkX MultiGraph` (`218` nodes, `254` edges), computes each edge's critical gauge failure stage `h_crit` (where any 15 m sample along the road reaches depth `>= 0.30 m`), and tests shortest-path reachability from **Tari Bulanda Hamlet** (`374960, 2891400`) to **Kalpi Tehsil HQ** (`373500, 2893500`) across stages `95.0–111.0 m` in `0.5 m` steps.

### Step 6: Optical Corroboration (`evaluate_hamirpur_optical.py`, `check_fresh_optical.py`)
- Selects closest Sentinel-2 L2A tile covering the reach within `±3 days` of each radar pass (plus `±5 days` sensitivity check if cloud cover `>= 90%`).
- Clear pixels are `SCL in {4 (vegetation), 5 (bare/non-vegetated), 6 (water)}`.
- Classifies cells clear on *both* dates into: `land_to_water` (confirms new water), `water_both_dates` (pre-existing permanent water), `clear_land_both` (persistent dry land), `water_to_land` (receding). All others are `unresolved` (cloud/shadow/missing).
- Also reports **unique 20 m source SCL pixels** sampled by the 30 m grid cells so spatially correlated duplicate pixels aren't overcounted.

---

## 7. Complete Results Across All Experiments

### 7.1 July 2023 Five-Reach Radar Inventory
*(Source: `regional/july-2023-reach-inventory.json`)*

| Reach | Radar Dates | Valid Cells | Missing Cells | Observed Area (km²) | Possible New Water Cells | Possible New Water (km²) | Gauge Rise (m) |
|---|---|---:|---:|---:|---:|---:|---:|
| **Agra** | 2023-06-25 → 2023-07-19 | 317,552 | 0 | 285.80 | 6,067 | **5.4603** | +5.48 m |
| **Bateshwar** | 2023-06-25 → 2023-07-19 | 198,428 | 0 | 178.59 | 5,669 | **5.1021** | +6.00 m |
| **Etawah** | 2023-06-25 → 2023-07-19 | 197,100 | 0 | 177.39 | 5,312 | **4.7808** | +5.49 m |
| **Auraiya** | 2023-06-17 → 2023-07-11 | 195,776 | 0 | 176.20 | 1,379 | **1.2411** | +1.55 m |
| **Kalpi** | 2023-06-17 → 2023-07-11 | 73,845 | 1,530 | 66.46 | 773 | **0.6957** | +1.62 m |

Notice the downstream timing difference: Orbit 63 (July 19, 2023) captured the massive flood wave peak at Agra (+5.48 m), Bateshwar (+6.00 m), and Etawah (+5.49 m), whereas Orbit 129 (July 11, 2023) passed 8 days earlier over Auraiya (+1.55 m) and Kalpi (+1.62 m) before the main wave arrived (Kalpi seasonal peak remained below its 107.0 m warning level on July 11).

---

### 7.2 AHP Multi-Criteria Susceptibility & Sensitivity Results
*(Source: `susceptibility/{agra,bateshwar,etawah,auraiya}/results.json`)*

All four AHP builds share the exact same pairwise matrix (`CR = 0.0041 < 0.10`):

| Reach | Valid Cells | Tier 1 (Very Low) | Tier 2 (Low) | Tier 3 (Mod) | Tier 4 (High) | Tier 5 (Very High) | High Stays High (±20% wt) | Same Tier All Trials | Pooled AHP AUC | Pooled Distance AUC |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Agra** | 315,240 | 8,581 | 94,523 | 118,128 | 77,589 | 16,419 | **92.02%** | **85.18%** | **0.9706** | 0.9836 |
| **Bateshwar** | 198,428 | 3,943 | 60,871 | 78,718 | 42,666 | 12,230 | **92.06%** | **85.61%** | **0.9554** | 0.9480 |
| **Etawah** | 197,100 | 4,885 | 56,581 | 83,666 | 39,113 | 12,855 | **90.29%** | **85.33%** | **0.9222** | 0.8043 |
| **Auraiya** | 195,776 | 8,458 | 58,945 | 69,103 | 45,758 | 13,512 | **92.57%** | **86.91%** | **0.8887** | 0.8627 |

*(Note: Pooled radar AUC in `susceptibility/build.py` compares `before > -16 & after < -18 & after < before - 3` positives against `before > -15 & after > -15` unambiguous negatives. On Agra, the top-20% AHP vs. top-20% held-out ML overlap IoU was `0.20`, while pooled ML AUC was `0.9964`.)*

On **Kalpi** (using Agra-transferred AHP weights and scales in `advanced_ml_benchmark_results.json`), Fixed 5-Factor AHP achieved **ROC-AUC = 0.9044** across all `73,621` valid holdout cells.

---

### 7.3 Agra → Kalpi 7-Feature ML Benchmark, Feature Importance & Ablation
*(Source: `regional/advanced_ml_benchmark_results.json`, `regional/ablation_study_results.json`, `exposure/xai_physical_response_curves.json`)*

Trained on **54,225** balanced Agra samples (`6,025` flooded + `48,200` dry at 8:1 ratio) and evaluated strictly out-of-sample on all **73,621** valid Kalpi holdout cells (`773` flooded, `1.050%` prevalence):

| Model | Agra In-Sample ROC-AUC | Kalpi Holdout ROC-AUC | Kalpi Average Precision (AP) |
|---|---:|---:|---:|
| **HistGradientBoosting (GBDT)** | 0.9974 | **0.9723** | **0.1944** |
| **Random Forest (RF)** | **0.9976** | **0.9687** | **0.1766** |
| **Logistic Regression** | 0.9892 | 0.9569 | 0.0994 |
| **River Distance Alone** | 0.9704 | 0.9414 | 0.0818 |
| **Fixed 5-Factor AHP** | — | 0.9044 | — |

- **Binary Confusion Matrix at Agra F1-Optimal Threshold (`tau = 0.8236`):**
  - `TP = 582`, `FP = 3,913`, `TN = 68,935`, `FN = 191`
  - **Sensitivity (Recall):** `75.29%`, **Specificity:** `94.63%`, **Precision:** `12.95%`
  - *Takeaway:* Even with `ROC-AUC = 0.9687`, `~87%` of flagged cells at `tau = 0.8236` are false alarms because true flood prevalence is only `1.05%`.
- **Random Forest Feature Importance (MDI / Gini):**
  1. **Height relative to reach river median (m):** **48.61%**
  2. **Log(Distance to Yamuna):** **29.04%**
  3. **Drainage Density (HydroSHEDS):** **18.03%**
  4. **Log(Upstream Drainage ha):** `1.45%`
  5. **Log(|Flow|):** `1.11%`
  6. **Topographic Wetness (TWI):** `0.98%`
  7. **Log(Slope):** `0.78%`
- **Partial Dependence (XAI) Physical Response Curves:**
  - Relative height drives a steep drop in predicted flood score: from **0.425** at `+0.92–2.16 m` above river median, halving to **0.240** at `+3.39 m`, **0.129** at `+4.63 m`, **0.041** at `+5.87 m`, and flattening to **0.008** above `+10.8 m`.
  - Log(Distance) stays near **0.146–0.150** up to ~365 m (`log=5.90`), then drops sharply to **0.043** by ~1,115 m (`log=7.02`).
- **Feature Ablation Study (Kalpi Holdout):**
  - `terrain` (4 features: rel. height, slope, TWI, flow): `ROC-AUC = 0.9713`, `AP = 0.1844`
  - `plus_distance` (5 features): `ROC-AUC = 0.9693`, `AP = 0.1744`
  - `plus_upstream` (6 features): `ROC-AUC = 0.9669`, `AP = 0.1501`
  - `full` (7 features): `ROC-AUC = 0.9687`, `AP = 0.1766`
  *(Showing that local terrain + relative height already carry almost all the predictive signal on Kalpi, and coarse HydroSHEDS features slightly dilute AP.)*

---

### 7.4 Multi-Event & Gauge-Aware Comparison (4-Event Leave-One-Out)
*(Source: `regional/multi_event_benchmark_results.json`, `regional/event-held-out-gauge-comparison.json`)*

#### A. Kalpi 2023 vs. Kalpi 2022 (Frozen Agra RF)
- **Kalpi July 2023 (`+1.62 m` gauge rise):** `773` flooded cells (`69.57 ha`), mean distance `212.6 m` from river. Frozen RF gets `ROC-AUC = 0.9687`, `AP = 0.1766`, recall `75.29%` at `tau = 0.8236`.
- **Kalpi August 2022 (`+5.25 m` gauge rise):** `881` flooded cells (`79.29 ha`), mean distance `321.6 m` (further out on the floodplain). Frozen RF gets `ROC-AUC = 0.9283` (vs. Distance `0.9093`), `AP = 0.0822`. At Agra's `tau = 0.8236`, recall drops to `38.48%` (`339/881`), showing that fixed probability thresholds do not transfer well across different flood magnitudes (an exploratory post-hoc threshold of `0.0604` reaches `85.93%` recall at `10.2%` precision).

#### B. Leave-One-Event-Out Comparison: Does Adding Gauge Rise Help? (`Agra 2023, Kalpi 2023, Kalpi 2022, Agra 2024`)
For each target event, models trained on the remaining earlier events (never training on the reserved `agra_2024` benchmark):

| Held-Out Event (Gauge Rise, Flood Cells) | Model | Average Precision | ROC-AUC | 5 km² Budget Hits (Recall) | 10 km² Budget Hits (Recall) |
|---|---|---:|---:|---:|---:|
| **Agra July 2023** (`+5.48 m`, `6,025` pos) | Distance Only | 0.2603 | — | 1,651 (27.40%) | **3,477 (57.71%)** |
| | **Terrain (7-feat)** | **0.2825** | **0.9696** | **1,780 (29.54%)** | 3,162 (52.48%) |
| | Terrain + Gauge | 0.2411 | 0.9677 | 1,471 (24.41%) | 2,994 (49.69%) |
| **Kalpi July 2023** (`+1.62 m`, `773` pos) | Distance Only | 0.0818 | — | 502 (64.94%) | 773 (100.00%) |
| | Terrain (7-feat) | **0.0972** | **0.9502** | 548 (70.89%) | 773 (100.00%) |
| | **Terrain + Gauge** | 0.0792 | 0.9452 | **562 (72.70%)** | 773 (100.00%) |
| **Kalpi August 2022** (`+5.25 m`, `881` pos) | Distance Only | 0.0565 | — | 260 (29.51%) | 805 (91.37%) |
| | **Terrain (7-feat)** | 0.0776 | 0.9018 | **472 (53.58%)** | 808 (91.71%) |
| | Terrain + Gauge | **0.0778** | **0.9215** | 422 (47.90%) | **820 (93.08%)** |
| **Agra July 2024** (`+0.17 m`, `93` pos) | **Distance Only** | **0.0159** | — | **78 (83.87%)** | **80 (86.02%)** |
| *(Reserved small-rise benchmark)* | Terrain (7-feat) | 0.0069 | 0.9481 | 36 (38.71%) | 75 (80.65%) |
| | Terrain + Gauge | 0.0029 | 0.9351 | 8 (8.60%) | 33 (35.48%) |

**Key Insight:**
1. **Adding scalar gauge rise did NOT consistently help** (with only 2–3 training events, the tree model cannot generalize a continuous stage-to-extent function, and on Agra July 2024 it collapsed 5 km² hits from `36` down to `8`).
2. **Terrain beat Distance Only on all 3 major/moderate events** at 5 km² (`1780 vs 1651`, `548 vs 502`, `472 vs 260`).
3. **Distance Only beat Terrain on the tiny `+0.17 m` rise (Agra July 2024):** `78` hits (`83.87%`) vs. `36` hits (`38.71%`). When water barely rises in-channel, changes stay right along the riverbanks rather than spilling into outer low-lying floodplain depressions.
4. **Physical Rule Check (`rules_comparison`):** A simple physical rule `rel_height <= gauge_rise` achieved `F1 = 0.5003` (`98.4%` recall) on Agra 2023, `F1 = 0.1493` on Kalpi 2022, and `F1 = 0.0313` on Agra 2024, but collapsed to `11.6%` recall (`F1 = 0.0451`) on Kalpi 2023 because the river stage was measured in-channel below the floodplains.

---

### 7.5 Geographic Transfer Across July 2023 Reaches (Etawah, Bateshwar, Auraiya)
*(Source: `regional/cross_reach_transfer_comparison.json`, `reaches/*/terrain-transfer*.json`)*

Using the **frozen 3-input Random Forest** (trained solely on **Agra July 2023**: `river_relative_height`, `log1p(dist)`, `log1p(slope)`):

| Reach (July 2023) | Gauge Rise | Radar Positives (Prevalence) | Nearest-River ROC-AUC / AP | Terrain RF ROC-AUC / AP | Nearest-River 5 km² Hits (Recall) | Terrain RF 5 km² Hits (Recall) | Terrain RF + Drainage (5-feat) 5 km² Hits |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Bateshwar** | +6.00 m | 5,669 (2.86%) | 0.9480 / 0.2105 | **0.9873 / 0.6668** | 802 (14.15%) | **3,767 (66.45%)** | 3,770 (66.50%) |
| **Etawah** | +5.49 m | 5,312 (2.70%) | 0.8043 / 0.2044 | **0.9785 / 0.5676** | 1,416 (26.66%) | **3,256 (61.30%)** | 3,292 (61.97%) |
| **Auraiya** | +1.55 m | 1,379 (0.70%) | 0.8627 / 0.0595 | **0.9289 / 0.1325** | 346 (25.09%) | **815 (59.10%)** | 800 (58.01%) |

**Result:** On all three unseen July 2023 reaches, the 3-input Terrain RF **more than doubled to quadrupled** the 5 km² detections compared to Nearest River (`4.7×` in Bateshwar, `2.3×` in Etawah, `2.36×` in Auraiya). Adding GRASS `wetness` and `flow` made almost no difference (`±15–36` hits).

---

### 7.6 Fresh Out-of-Episode Tests (2022 & 2024)
*(Source: `regional/fresh_episode_evaluation_results.json`, `regional/fresh_episode_experiment_manifest.json`)*

To test against **new flood dates outside July 2023** without leakage, Bateshwar and Auraiya predictions were frozen with SHA-256 checksums before processing three fresh radar pairs:

| Reach & Episode | Gauge Rise | Radar Positives (Prevalence) | Terrain RF ROC-AUC / AP | Nearest-River ROC-AUC / AP | Terrain RF 5 km² Hits (Recall) | Nearest-River 5 km² Hits (Recall) | 4-Way 5 km² Breakdown (Both / RF-only / NR-only / Missed) |
|---|---:|---:|---:|---:|---:|---:|---|
| **Auraiya Aug 2022** | +4.55 m | 1,331 (0.68%) | **0.9770 / 0.1799** | 0.9614 / 0.0831 | **759 (57.02%)** | 533 (40.05%) | `278 / 481 / 255 / 317` |
| **Bateshwar Jul 2024** | +0.55 m | 560 (0.28%) | 0.9643 / 0.0357 | **0.9785 / 0.0625** | 193 (34.46%) | **382 (68.21%)** | `34 / 159 / 348 / 19` |
| **Bateshwar Aug 2022** | +0.21 m | 19 (0.01%) | 0.8838 / 0.0007 | **0.9779 / 0.0029** | 4 (21.05%) | **15 (78.95%)** | `2 / 2 / 13 / 2` |

*Interpretation:* Across fresh episodes, Terrain RF clearly won the major `+4.55 m` rise at Auraiya (`759 vs 533`), whereas Nearest-River won both small-rise Bateshwar tests (`+0.55 m` and `+0.21 m`). However, because Bateshwar Aug 2022 only had `19` positive cells and shared satellite passes with Auraiya, the sample is too small to establish a universal gauge-threshold switching law.

---

### 7.7 New-Reach Spatial Transfer (Hamirpur) & The Betwa Tributary Discovery
*(Source: `reaches/hamirpur/evaluation.json`, `reaches/hamirpur/either_river_comparison_2022.json`, `reaches/hamirpur/event-2023/evaluation.json`, `regional/multi_reach_transfer_summary.json`)*

Hamirpur (`016-LYDAGRA`) is a completely non-overlapping new reach at the **confluence of the Yamuna and Betwa rivers**.

#### Initial Test: August 2022 (`+6.63 m` gauge rise, `3,269` radar positives / `1.68%` prevalence)
- **Surprising Failure of Both Original Models:**
  - Expected hits from **uniform random guessing** of `5,555` cells (`5 km²`) = **93.37 hits**.
  - **Terrain RF (Agra-trained):** Only **46 hits** (`1.41%` recall; `ROC-AUC = 0.6857`, `AP = 0.0337`) — *worse than random at 5 km²!*
  - **Nearest Yamuna:** Only **18 hits** (`0.55%` recall; `ROC-AUC = 0.5580`, `AP = 0.0199`) — *5× worse than random at 5 km²!*
  - **4-Way Breakdown:** `7` found by both, `39` RF-only, `11` Yamuna-only, **`3,212` missed by both**!

#### Why Did Both Models Miss 98.6% of the Flood? (Tributary Proximity Audit)
When the team split Hamirpur's cells by whether they were closer to the **Yamuna** or the **Betwa** tributary:
- **August 2022:** **`2,553` of `3,269` detections (78.1%) were closer to the Betwa**, not the Yamuna! Both original models missed **all `2,553`** Betwa detections at `5 km²`. Even along the Yamuna (`716` detections), Terrain RF missed `670` and Nearest Yamuna missed `698`.
- **Why?** The `distance` feature only measured proximity to named Yamuna ways, ignoring the Betwa! Meanwhile, Terrain RF also had `river_relative_height` anchored to the Yamuna's median elevation and heavily prioritized `distance <= 500 m` from the Yamuna.

#### Testing "Nearest Either River (min(d_Yamuna, d_Betwa))" Across Two Episodes:

| Hamirpur Episode | Gauge Rise | Total Radar Positives | Expected Random (5 km²) | Nearest Yamuna 5 km² Hits | Terrain RF 5 km² Hits | Nearest Either River 5 km² Hits | ROC-AUC (RF / Yamuna / Either) | 10 km² / 20 km² Highlights |
|---|---|---:|---:|---:|---:|---:|---|---|
| **August 2022** | +6.63 m | 3,269 (2,553 Betwa / 716 Yamuna) | 93.37 | 18 | **46** | **39** *(+29 Betwa gained, -8 Yamuna lost, net +21)* | `0.6857 / 0.5580 /` **`0.8778`** | At **20 km²**: Either = **1,427** (43.7%) vs RF `1,320` vs Yamuna `704` |
| **July 2023** | +1.68 m | 1,037 (857 Betwa / 180 Yamuna) | 29.65 | 111 (3.7× random) | 173 (5.8× random) | **240** *(8.1× random; +209 Betwa gained, -80 Yamuna lost, net +129)* | **`0.8197`** `/ 0.5501 / 0.7788` | At **10 km²**: Either = **549** (52.9%) vs RF `264` vs Yamuna `172` |

*Key Scientific Lesson:* At a major tributary confluence, **river network topology matters as much as terrain**: ignoring the Betwa tributary caused `78%` (Aug 2022) and `83%` (Jul 2023) of all flood detections to sit near an unmodeled river branch. Even with Nearest-Either-River, in Aug 2022 (`+6.63 m` surge) the water pushed further out than `5 km²` (`93.37` random benchmark wasn't beaten until the `10–20 km²` budgets).

---

### 7.8 Independent Sentinel-2 Optical Corroboration
*(Sources: `optical_corroboration_and_candidate_events.json`, `fresh_episode_optical_disagreement.json`, `hamirpur_optical_corroboration_summary.json`, `optical_corroboration_2022.json`, `optical_corroboration_2023.json`)*

Monsoon cloud cover severely limits optical validation—a fact the project documents quantitatively rather than hiding:

1. **Agra July 2024 (`96` radar-positive cells):** Sentinel-2 "before" image (`2024-06-29`) had **99.997% tile cloud cover**. Result: **`0` of `96` cells** were clear on both dates (`6` showed water on the later image `2024-07-14`, `0` confirmed `land_to_water` transitions).
2. **Fresh Episodes Disagreement Cells (5 km²):** Across Auraiya Aug 2022 (`736` disagreements), Bateshwar Jul 2024 (`507`), and Bateshwar Aug 2022 (`15`) — **`1,258` total disagreement cells**:
   - **`1,257` of `1,258` (99.92%) were unresolved** due to clouds/shadows! Only **`1` cell** (in Auraiya Aug 2022) was clear on both dates, and it was already water on the earlier date (`0` new optical water).
3. **Hamirpur Primary & Sensitivity Optical Audits (MGRS Tile `44RMP`):**
   - **August 2022 Primary (`2022-08-09` & `2022-08-21`):** During-flood image was **100.0% cloud-covered** in the study window (`0` clear cells). All `3,269` radar positives were `unresolved`.
   - **August 2022 Sensitivity (`2022-08-09` & `2022-08-19`, -55h before radar):** `20.15%` of the window was clear (`39,279` cells). Among `75` clear radar-positive cells: **`4` confirmed `land_to_water`**, `13` `water_both_dates`, `58` `clear_land_both` (expected partly because the optical pass was 2.3 days *before* the radar flood peak!). None of the 29 Betwa gains or 8 losses were clear.
   - **July 2023 Primary (`2023-06-17` & `2023-07-12`, +16.6h after radar):** `31.46%` of the study window was clear (`61,322` cells; `61.6%` cloud cover on July 12).
     - Across **all `1,037` radar-positive cells**: **`230`** were clear on both dates (230 unique 20 m SCL pixels), and **`201` of `230` (87.4%) confirmed `land_to_water`!** (`23` were `water_both_dates`, `6` were `clear_land_both`, `807` unresolved).
     - All `201` optically confirmed new-water cells were in the `missed_both` group (`226` clear, `201` `land_to_water`, `19` `water_both_dates`, `6` `clear_land_both`).
     - In `gained_by_betwa` (`209` cells): only `4` were clear on both dates, and all `4` were `water_both_dates` (pre-existing Betwa channel water, not new flooding).
     - **Important false-negative insight (Optical vs. Radar):** Among cells selected at 5 km² where radar said `0` (negative), optical still detected `land_to_water` in **`12`** Nearest-Yamuna negatives, **`15`** Nearest-Either negatives, and **`16`** Terrain-RF negatives (in the July 2023 sensitivity check on `2023-07-10`, Terrain-RF negatives had `34` `land_to_water` cells)—showing that the `-17 dB / 3 dB` radar rule itself has false negatives (e.g., flooded vegetation or emergent sandbars).

---

### 7.9 Land-Cover Exposure, Hydraulic Depth, Roads, Stage Curves & Evacuation Routing

#### A. Land-Cover Composition & Overlap (`exposure/exposure_analysis_results.json`)
- **Agra (`28,371.6 ha` total valid; `56.9%` Cropland, `18.0%` Built-up, `14.2%` Grassland, `7.9%` Tree Cover, `1.9%` Permanent Water):**
  - **July 2023 SAR Flood (`542.25 ha` / `6,025` cells):** `251.28 ha` Cropland, `187.47 ha` Permanent Water *(channel edges/sandbars transitioning)*, `63.90 ha` Grassland, `36.27 ha` Bare/Sparse, `1.62 ha` Wetland, `1.44 ha` Tree Cover, `0.27 ha` Built-up.
  - **AHP High + Very High Tiers (`8,460.72 ha` combined):** Contains `4,640.94 ha` of Cropland and `1,473.75 ha` of Built-up land.
- **Kalpi (`6,625.89 ha` total valid; `45.8%` Cropland, `22.7%` Tree Cover, `17.9%` Grassland, `6.7%` Permanent Water, `6.0%` Built-up):**
  - **July 2023 SAR Flood (`69.57 ha` / `773` cells):** `55.53 ha` Permanent Water, `11.07 ha` Cropland, `2.88 ha` Bare/Sparse, `0.09 ha` Grassland, `0.0 ha` Built-up.
  - **AHP High + Very High Tiers (`5,091.48 ha` combined):** Contains `2,565.09 ha` of Cropland and `324.90 ha` of Built-up land.

#### B. Exploratory Flood Depth & Volume (`exposure/hydraulic_depth_results.json` vs. `flood_depth_volume_results.json`)
*Disclaimer: Uncalibrated scenario estimates derived from 30 m Copernicus DEM without surveyed bathymetry.*

| Reach | Method | Water Surface Elevation (m MSL) | Bed Slope (m/km) | Mean Depth (m) | Max Depth (m) | Retained Volume (MCM) | Depth Breakdown (Shallow <0.5 / Mod 0.5–1.5 / Deep >1.5 m) |
|---|---|---|---:|---:|---:|---:|---|
| **Kalpi** | **2D Huber Hydraulic Slope** (`hydraulic_depth_results.json`) | **95.49 – 96.49 m** (1.00 m drop) | 0.267 | **0.20 m** | 2.49 m | **0.141 MCM** | 9.36 / 7.47 / 2.34 ha *(remaining cells = 0 m)* |
| **Kalpi** | Flat-Pool 75th Pct (`flood_depth_volume_results.json`) | 97.20 m (uniform) | 0.000 | 0.71 m | 3.70 m | 0.4932 MCM | 14.22 / 25.20 / 9.27 ha |
| **Agra** | **2D Huber Hydraulic Slope** (`hydraulic_depth_results.json`) | **146.03 – 148.87 m** (2.84 m drop) | 0.175 | **0.82 m** | 3.35 m | **4.501 MCM** | 48.87 / 77.58 / 155.25 ha |
| **Agra** | Flat-Pool 75th Pct (`flood_depth_volume_results.json`) | 149.91 m (uniform) | 0.000 | 2.40 m | 5.41 m | 13.1292 MCM | 32.85 / 129.87 / 346.77 ha |

#### C. Real OpenStreetMap Road Exposure (`exposure/road_infrastructure_exposure_results.json`)
- **Kalpi (`67.41 km` across `128` OSM road segments):** **`0.0 m`** submerged in both July 2023 and August 2022 SAR flood polygons (the mapped trunk/primary/tertiary/residential/unclassified roads sit above those moderate flood extents).
- **Agra (`360.03 km` across `555` OSM road segments):** **`182.9 m`** (`3` **tertiary** road segments) intersected July 2023 SAR flood polygons; `0.0 m` on motorways, trunk, primary, and secondary roads.

#### D. Kalpi CWC Stage-Inundation Rating Curves (`exposure/gauge_stage_inundation_curves.json`)
Simulated from `95.0 m` to `111.0 m` MSL using 8-connected hydraulic flooding from the river channel:
- **In-Channel (`95.0–99.0 m`):** `244.44 → 562.68 ha` (`2.075 → 18.390 MCM`), `0.50 → 0.58 km` road submergence (`0.7–0.9%`).
- **Bankfull Overtopping (`100.0–106.5 m`):** `594.18 → 840.69 ha` (`24.183 → 68.756 MCM`), road submergence rises from `0.73 km` to `1.85 km` (`2.7%`).
- **CWC Warning Stage (`107.0 m`):** `894.96 ha`, `73.105 MCM`, `1.97 km` (`2.9%`) roads cut.
- **CWC Danger Stage (`108.0 m`):** `1,025.64 ha`, `82.702 MCM`, `2.90 km` (`4.3%`) roads cut.
- **Historic HFL Exceeded (`110.2 m`):** `1,418.22 ha`, `109.469 MCM`, `4.65 km` (`6.9%`) roads cut (`5.36 km` / `7.9%` at `111.0 m`).

#### E. Topological Network Evacuation Severance (`exposure/network_evacuation_severance.json`)
- Constructed a `218`-node, `254`-edge graph from `kalpi_roads.shp`, routing between the mapped road node nearest **Tari Bulanda Hamlet** (`640.7 m` snap distance) and **Kalpi Tehsil Emergency Hub** (`670.6 m` snap distance); dry baseline path = **`7.65 km`**.
- **Result:** Even at the very first tested stage (`95.0 m MSL`), `2` road edges already exceed `0.30 m` modeled depth, severing connectivity (`first_blocked_test_stage_m = 95.0`, `critical_severance_stage_m = null` because failure at the lowest tested level only gives an upper bound—requiring local road-elevation/culvert verification before operational use). *(An earlier narrative scenario file `community_evacuation_isolation_assessment.json` also illustrates Tari Bulanda Hamlet and Yamuna Kinara Urban Corridor isolation recommendations.)*

---

## 8. Interactive Map, QGIS Projects & Automated Verification Suite

- **Interactive Web GIS (`interactive_flood_map.html`, built by `analysis/build_interactive_map.py`):**
  - Self-contained browser application featuring satellite/dark/OSM basemaps, Agra & Kalpi reach switcher, July 2023 vs. August 2022 event switcher, opacity slider for Random Forest probability overlays, SAR flood polygons, high-risk zones, OSM roads, and a **click-anywhere pixel probe** querying elevation, river distance, relative height, ML probability, and SAR status.
- **QGIS Desktop Projects (`Agra Radar Comparison.qgz`, `Agra Susceptibility.qgz`, `regional/Lower Yamuna regional study.qgz`):** Pre-configured QGIS workspaces linking the GeoTIFF rasters, `.qml` style files, and vector layers (updated via `analysis/update_qgis_projects.py`).
- **Automated Verification (`analysis/verify_outputs.py` + 3 dedicated test suites):**
  - `verify_outputs.py`: Runs offline checks verifying raster-to-JSON metric consistency, `road_overlap.py` geometric fixtures, river-relative height shift invariance, Agra F1 threshold recovery, rating-curve monotonicity, evacuation graph bounds, probe-grid integrity, CWC gauge timestamp lags (`<= 1 hour` before pass), physical rule confusion sums, 2024 radar label bit-for-bit reconstruction, and 5-reach AHP/transfer checks.
  - `test_fresh_episodes.py`: Verifies frozen prediction checksums, zero-positive edge cases, tied-score budgets, and 4-way disagreement partitions for Auraiya & Bateshwar.
  - `test_new_reach.py` (12 tests): Verifies Hamirpur non-overlap, mask reproduction, SHA-256 checksums, `min(d_Yamuna, d_Betwa) <= d_Yamuna` inequality, gain/loss partition closure, and edge-case rejection (shifted grid, tampered raster, nodata, zero-positive).
  - `test_optical_corroboration.py` (6 tests): Verifies Hamirpur optical protocol integrity, mathematical closure of all optical categories, synthetic cloud/water fixtures, shifted-grid detection, and source-vs-cache repeatability.

---

## 9. Key Scientific Takeaways, Honest Limitations & Open Gaps

### What Works Well
1. **Relative Elevation Enables Cross-Reach Transfer:** Subtracting each reach's median near-river elevation (`<= 100 m` from Yamuna) makes a 3-input Random Forest trained solely on **Agra** generalize cleanly to **Bateshwar (`AUC 0.987`)**, **Etawah (`AUC 0.979`)**, **Auraiya (`AUC 0.929–0.977`)**, and **Kalpi (`AUC 0.969`)** during major/moderate fluvial floods, outperforming Nearest-River by **2.3× to 4.7×** under a 5 km² inspection budget.
2. **Pre-Registered SHA-256 Freezing Prevents Leakage:** Freezing predictions and hashes before opening radar labels exposed genuine failure modes (small-rise events and tributary confluences) rather than hiding them behind post-hoc tuning.

### Honest Limitations & Open Scientific Gaps
1. **High ROC-AUC ≠ High Precision:** Because flooding covers only `0.01%–2.9%` of a reach window, `ROC-AUC > 0.95` can still yield `~87%` false alarms (`12.95%` precision in Kalpi 2023) at a fixed probability cutoff. Equal-area inspection budgets and Average Precision (`AP`) give a much more realistic picture.
2. **Small River Rises Favor Nearest-River Over Terrain RF:** On tiny rises (`Agra Jul 2024 +0.17 m`, `Bateshwar Aug 2022 +0.21 m`, `Bateshwar Jul 2024 +0.55 m`), Nearest-River beat the Agra-trained Terrain RF at 5 km². Simply adding scalar gauge rise to the ML features failed to fix this.
3. **Single-River Distance Fails at Tributary Confluences:** At Hamirpur (Yamuna–Betwa junction), `78%–83%` of detections lay closer to the Betwa tributary; measuring distance only to the Yamuna caused both Nearest-Yamuna and Terrain RF to perform poorly until Betwa geometry was added.
4. **Radar Label Ambiguity & False Negatives:**
   - Class `0` in `possible-new-water` lumps dry land together with **unchanged permanent water**.
   - Single-channel VV `-17 dB / 3 dB` thresholding can miss flooded vegetation or shallow/rough water (evidenced by `12–34` optical `land_to_water` cells inside radar-negative selections at Hamirpur).
   - 12-day satellite repeat intervals miss brief flash peaks between passes.
5. **Monsoon Cloud Cover Severely Limits Optical Validation:** In 3 out of 4 tested fresh/2024 episodes, `99.9%–100%` of radar disagreement cells were cloud-obscured in Sentinel-2. Only Hamirpur July 2023 (`61.6%` cloud) provided substantial clear overlap (`201/230` clear radar positives confirmed as `land_to_water`).
6. **Uncalibrated Depth & Routing Scenarios:** 30 m Copernicus DEM cannot resolve narrow flood embankments or bridge deck clearances vs. culverts. The depth rasters, stage rating curves, and Tari Bulanda evacuation severance results are **uncalibrated scenario tools**, not operational engineering or evacuation advisories.
7. **Manifest Timestamp Caveat:** As documented in `README.md`, the archived Hamirpur manifests were updated/rewritten during evaluation, so repeat runs verify cryptographic **reproducibility** of the frozen files rather than proving the historical freeze timestamp on their own.

---

## 10. Repository File Map & How to Run Things

### Directory Structure
- `run_pipeline.py` — Master orchestrator running the core Agra/Kalpi pipeline (`--from-raw-radar` to re-run ESA SNAP, or omit to reuse saved radar rasters).
- `analysis/` — 46 Python scripts covering radar processing, terrain prep, GRASS drainage, ML training/transfer, optical checks, exposure, hydraulic depth, routing, web map generation, and automated tests.
- `docs/` — Course proposal (`.tex`/`.pdf`), `Lower Yamuna expansion plan.md`, `Lower Yamuna Flood Mapping Plan.docx`, `Yamuna Flood Mapping Onboarding Guide.docx`.
- `pilot-data/` — Agra (`001-LYDAGRA`) DEM, Sentinel-1 `.zip` scenes (`2023`, `2024`), terrain/drainage/ML/depth/road outputs, and `event-2024/`.
- `regional/` — Kalpi (`006-LYDAGR`) scenes (`2022`, `2023`), holdout polygon, benchmark JSONs, manifests, multi-reach summaries, and `event-2022/`.
- `reaches/` — Individual reach folders for `bateshwar/`, `etawah/`, `auraiya/`, and `hamirpur/` (configs, terrain, gauge matches, frozen predictions, event folders, optical cache).
- `susceptibility/` — `build.py`, factor configs (`.json`), and 5-tier AHP outputs/sensitivity results for `agra/`, `bateshwar/`, `etawah/`, and `auraiya/`.
- `exposure/` — Output JSONs for land-cover exposure, hydraulic depth, road overlap, stage rating curves, evacuation severance, and XAI partial-dependence curves.
- `interactive_flood_map.html` — Standalone interactive Web GIS viewer.

### Key Commands (Windows PowerShell with QGIS Python)
```powershell
# 1. Verify all archived outputs, checksums, and test suites offline
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/verify_outputs.py

# 2. Rebuild the core Agra/Kalpi pipeline (reusing archived radar masks)
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' run_pipeline.py

# 3. Run cross-reach July 2023 transfer & AHP susceptibility
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/evaluate_reach_transfer.py

# 4. Verify fresh episodes (Auraiya 2022, Bateshwar 2022/2024) & Hamirpur offline
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/process_fresh_events.py --reuse-radar
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/test_fresh_episodes.py
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/test_new_reach.py
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/test_optical_corroboration.py
```

---

## 11. Implemented Fixes & Engineering Extensions (Current Workspace Additions)

All eight limitation fixes and extensions have now been implemented as pure-Python/NumPy/scikit-learn modules (using `analysis/geo_io.py`, runnable without GDAL):

1. **HAND & Full River Network Transfer (`analysis/hand_and_tributaries.py` → `regional/hand_transfer_benchmark.json`):**
   - Computes Priority-Flood D8 **Height Above Nearest Drainage (`hand_d8`)** + nearest mapped river relief (`hand_river`) across all mapped `waterway=river` channels (Yamuna + Betwa + Chambal + Sengur).
   - **Hamirpur August 2022 (`+6.63 m`):** `HAND + Full River RF` jumped from `50` hits (`AUC 0.670`) to **`200` hits (`AUC 0.885`)** at `5 km²` (4.0× Yamuna-RF, 11.1× Nearest-Yamuna, and >2× the `93.37` random baseline).
   - **Hamirpur July 2023 (`+1.68 m`):** Jumped from `173` hits to **`340` hits (`AUC 0.832`)** (vs. `111` Nearest-Yamuna and `240` Nearest-Either).
   - **Etawah July 2023:** Improved from `3,207` to **`3,513` hits (`AUC 0.985`)**.
2. **Permanent-Water Cleanup, Dual-Pol SAR & Copernicus DSM Bias Audit (`analysis/label_cleanup_and_dem_audit.py`, `analysis/dual-pol-radar.xml` → `regional/label_cleanup_and_dem_audit.json`):**
   - Verified **`8/8`** local Sentinel-1 archives contain both `VV` and `VH` bands and added a dual-pol SNAP graph (`analysis/dual-pol-radar.xml`) + `dual_pol_flood_screen()` rule (`VV` open water + `VH` flooded vegetation). *(Note: running the raw SNAP graph still requires ESA SNAP `gpt.exe`.)*
   - Quantified ESA WorldCover Class 80 overlap: **85.0%** of `agra_2024` and **79.8%** of `kalpi_2023` raw radar hits sat inside permanent water channels vs. only **12.0%** in `kalpi_2022`.
   - Quantified Copernicus DSM bias vs. neighboring bare ground (`Classes 30/40/60`): `25.9%` of Agra (`+1.22 m` tree / `+1.26 m` built-up median offset) and `28.7%` of Kalpi (`+0.59 m` tree / `+2.46 m` built-up median offset) carry canopy/building elevation offsets, with a drop-in loader ready for bare-earth **FABDEM** tiles at `regional/fabdem/`.
3. **Stage-Conditioned Hybrid Switching Model (`analysis/stage_hybrid_model.py` → `regional/stage_hybrid_benchmark.json`):**
   - Blends bank-proximity (`-dist_full_rivers`) and strict Leave-One-Reach-Out (LORO) HAND RF via a logistic stage gate ($H_0 = 1.0\text{ m}, s = 0.25\text{ m}$).
   - Raises total `5 km²` hits across all 12 reach-episodes from `6,114` (Nearest-Yamuna) and `13,853` (LORO HAND RF) to **`14,160`**, rescuing small rises (`agra_2024`: `38 → 67`, `bateshwar_2024`: `197 → 409`, `bateshwar_2022`: `4 → 15`) while preserving/boosting major-flood gains (`hamirpur_2023`: `378`, `auraiya_2023`: `797`).
4. **Live CWC Monitor & Top 5 km² Priority Trigger (`analysis/live_cwc_monitor.py` → `exposure/live_cwc_alert_status.json`, `exposure/priority_5km2_*.geojson`):**
   - Polled all 6 live CWC stations (`001-LYDAGRA` `146.82 m`, `033-LYDAGRA` `128.16 m`, `002-LYDAGRA` `116.2 m`, `005-LYDAGRA` `100.95 m`, `006-LYDAGR` `95.1 m`, `016-LYDAGRA` `89.12 m`) and exported top `5 km²` priority GeoJSON polygons for every reach.
5. **Facility & Built-up Population Proxy Exposure (`analysis/facility_population_exposure.py` → `exposure/facility_and_population_exposure.json`):**
   - Indexed OSM facilities (`etawah`: 16, `hamirpur`: 3, `auraiya`: 2; dense Agra city bbox exceeded `/api/0.6/map` limit) and built-up population proxies from WorldCover Class 50 (`~95,794` in Agra AHP High/Very High, `~21,118` in Kalpi AHP High/Very High; plug-in ready for WorldPop GeoTIFFs at `regional/worldpop/`).
6. **Multi-Sensor SAR + Optical Fusion (`analysis/multi_sensor_fusion.py` → `regional/multi_sensor_fusion_results.json`):**
   - Fused Sentinel-1 SAR with cached Sentinel-2 L2A SCL at Hamirpur: in July 2023, optical caught **`242`** radar-missed `land_to_water` cells (`+23.34%` union expansion from `1,037` to `1,250` cells), with adapter slots ready for MODIS/VIIRS/NISAR layers at `regional/multi_sensor/`.
7. **6-Reach Interactive Web Dashboard (`analysis/build_all_reaches_map.py` → `interactive_flood_map.html`):**
   - Upgraded the standalone Web GIS viewer to all 6 reaches (`Agra, Bateshwar, Etawah, Auraiya, Kalpi, Hamirpur`), adding HAND+Tributary RF vs. Yamuna-RF overlays, multi-event switchers, Betwa tributary vectors, live CWC telemetry HUD, priority `5 km²` overlays, and a 6-reach pixel probe. Verified in Playwright Chromium via `analysis/check_web_map.py` and `analysis/test_extensions.py`.

