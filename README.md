# Lower Yamuna Flood Intelligence Atlas

An end-to-end GIS, satellite remote sensing, and machine learning system for **flood susceptibility mapping**, **all-weather satellite flood detection**, **cross-city model transfer**, and **infrastructure exposure & evacuation routing** across six stretches ("reaches") of the Lower Yamuna River Basin in Uttar Pradesh, India.

---

## 1. Problem Statement & What We Are Solving

Every monsoon season (June–September), the **Yamuna River** swells from heavy rainfall and upstream water releases, submerging farmland, roads, and settlements.

Normally, flood prediction relies on **physics-based hydraulic simulators** (such as HEC-RAS), which need detailed underwater riverbed depth surveys across hundreds of kilometres—data that is expensive, slow to collect, and rarely available. Meanwhile:
- **Normal camera satellites (optical)** cannot see through thick monsoon clouds during peak floods.
- **Simple "closest to the river" rules** miss low-lying floodplain pockets and **tributaries** (smaller rivers feeding into the main river, like the Betwa).
- **Models trained in one city** often fail in another city because absolute elevation changes downstream (Agra's river sits at ~146 m above sea level, while Kalpi sits at ~94 m and Hamirpur at ~88 m).

**Our Goal:** Using **free satellite data, elevation maps, river-level sensors, and honest blind testing**, answer four practical questions:
1. **Where is the land naturally flood-prone?** (Terrain Susceptibility)
2. **Where did floodwater actually appear on specific flood dates?** (All-weather Sentinel-1 Radar + Optical cross-checks)
3. **Does a model trained in one city (Agra) work in 5 other cities downstream across 2022, 2023, and 2024?** (Zero-leakage transfer testing)
4. **What crops, roads, hospitals, and schools are at risk—and when do evacuation routes get cut off?** (Downstream impact + Interactive Web Atlas)

---

## 2. Study Area: The 6 Reaches (Upstream → Downstream)

Every map uses a standardized **30 m × 30 m** pixel grid (`1 cell = 900 m² = 0.0009 km²`) in **EPSG:32644 (UTM Zone 44N)**, where distances are measured in metres:

| # | Reach | Role in Study | CWC Gauge ID | Key Context |
|---|---|---|---|---|
| 1 | **Agra** | Training / Dev Reach | `001-LYDAGRA` | Urban + agricultural floodplain (~146 m river elevation) |
| 2 | **Bateshwar** | Transfer Reach | `033-LYDAGRA` | Meander bend downstream of Agra (~128 m) |
| 3 | **Etawah** | Transfer Reach | `002-LYDAGRA` | Near Chambal & Sengur tributaries (~117 m) |
| 4 | **Auraiya** | Transfer Reach | `005-LYDAGRA` | Near Sengur tributary & canals (~104 m) |
| 5 | **Kalpi** | Primary Holdout Reach | `006-LYDAGR` | Reserved test reach; NH-27 bridge & Tari Bulanda hamlet (~94 m) |
| 6 | **Hamirpur** | New-Reach Confluence Test | `016-LYDAGRA` | **Yamuna–Betwa River confluence** (~88 m); non-overlapping with all prior windows |

---

## 3. Quick Start (Run Locally)

### Prerequisites
- **Git & Git LFS** (`git lfs pull` to download the `.tif` rasters and Sentinel-1 `.zip` scenes)
- **Python 3.10+** with `numpy`, `scipy`, `scikit-learn`, `lightgbm`, `xgboost`, `matplotlib`, `pillow`, `requests` *(plus QGIS 3.44+ Python / GDAL & ESA SNAP only if rebuilding raw radar or GRASS layers from scratch)*
- **Node.js 18+** & `npm` (for the interactive web app)

### Launch the Interactive Web Atlas (`frontend/`)

The atlas opens on the July 2023 Kalpi response exercise. The reach and episode selectors cover twelve archived reach-events. Select a settlement to review radar evidence, modeled population overlap, mapped roads, and what a field team would need to verify. Choose **Explore maps** for the research layers and benchmark charts.
```powershell
# 1. (Optional) Re-export static JSON & PNG overlays into frontend/public/data/
python -m analysis.build_all_reaches_map

# 2. Install & start the React + Vite dev server
cd frontend
npm install
npm run dev
```
Open **http://localhost:5173/** in your browser.

### Run Verification Tests
```powershell
# Pure-Python unit & artifact tests (no GDAL/QGIS required)
python -m analysis.test_extensions

# Full QGIS/GDAL offline verification (requires QGIS Python launcher)
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/verify_outputs.py
```

---

## 4. Full Project Order (End-to-End Pipeline)

The project was built and validated in **7 sequential stages**:

### Stage 1 — Data Preparation & Radar Flood Labeling
- **What happens:** Raw Sentinel-1A radar archives (`.zip`) are calibrated and terrain-corrected using ESA SNAP, aligned to each reach's 30 m grid, and smoothed with a `3×3` median filter to remove grainy radar noise ("speckle").
- **How floodwater is detected:** Calm open water acts like a mirror, reflecting radar beams away from the satellite (dark, `< -17 dB`), whereas rough land/crops bounce radar back (brighter, `>= -17 dB`). Any pixel that switches from land-like to water-like by more than `3 dB` between the "before" and "during" dates is labeled **`1` (possible new water)**.
- **Terrain & Gauges:** Computes 30 m slope, river distances, GRASS drainage/wetness, and matches every satellite pass to Central Water Commission (CWC) river-gauge readings within `15–17 minutes` of overpass.

### Stage 2 — 5-Factor AHP Susceptibility Mapping
- **What happens:** Combines 5 expert-weighted terrain factors into a `0–1` flood-proneness score split into **5 Tiers** (Very Low to Very High):
  - River Distance (`41.12%`), Elevation (`25.29%`), Slope (`13.33%`), Topographic Wetness (`13.33%`), Flow Magnitude (`6.94%`), with Consistency Ratio `CR = 0.0041` (`< 0.10` = logically consistent).
- **Result:** Under `±20%` weight perturbation checks, **90%–93%** of High/Very High cells remain High/Very High across Agra, Bateshwar, Etawah, and Auraiya.

### Stage 3 — Agra → Kalpi Machine Learning Benchmark & Explainability
- **The Portability Trick:** Subtracting each reach's median near-river elevation converts raw height above sea level into **river-relative height**, allowing an Agra-trained model to transfer downstream.
- **Benchmark:** Trained on Agra (July 2023) and tested out-of-sample on Kalpi (`73,621` cells): `HistGradientBoosting` (`ROC-AUC 0.9723`), `Random Forest` (`0.9687`), `Logistic Regression` (`0.9569`), vs. `Nearest River` (`0.9414`) and `AHP` (`0.9044`).
- **Why Equal-Area Budgets Matter:** Because only `0.01%–2.86%` of cells flood, high ROC-AUC can still hide false alarms. We evaluate every model under a fair **5 km² inspection budget** (~5,555 top-ranked cells): *"If a response team can only inspect 5 km², how many real flood cells does each model catch?"*

### Stage 4 — Multi-Reach Blind Transfer & The Hamirpur Betwa Discovery
- **July 2023 Transfer:** On Bateshwar, Etawah, and Auraiya, the Agra-trained 3-input RF caught **2.3× to 4.7× more flood cells** at `5 km²` than Nearest-River.
- **SHA-256 Frozen Blind Tests (`2022` & `2024`):** Predictions were cryptographically hashed *before* opening new test radar labels. This exposed two honest failure modes:
  1. **Tiny river rises (`+0.17 m` to `+0.55 m`):** Water stays along the immediate riverbank, so **Nearest-River** beats Terrain ML.
  2. **Hamirpur Confluence Failure:** Both original models performed worse than random guessing at Hamirpur (`46` and `18` hits vs. `93.37` expected random in Aug 2022) because **78%–83% of Hamirpur's flood detections were along the Betwa tributary**, which our Yamuna-only distance feature ignored.
- **Optical Cross-Check (Sentinel-2 L2A SCL):** Confirmed `201/230` (`87.4%`) clear radar-positive cells as `land_to_water` in Hamirpur July 2023, while documenting that `99.9%–100%` of cells in 3 of 4 other events were cloud-blocked.

### Stage 5 — Portable Morphometry, HAND, Stage-Hybrid & Multi-Sensor Upgrades
- **HAND + Full River Network:** Computed Priority-Flood D8 **Height Above Nearest Drainage (`hand_d8_river`)** across all mapped rivers (**Yamuna + Betwa + Chambal + Sengur**), fixing the upland zero-tie bug (`0 → 354` hits) and 1-pixel border NaNs.
- **11-Feature Portable Morphometry Ensemble (`RF + LightGBM + XGBoost`):** Added neighborhood terrain context (`TPI` at 150 m & 450 m, Geomorphic Flood Index, effective river slope). Across all **12 reach-episodes** at a `5 km²` budget: jumped from `6,114` (Nearest-Yamuna) and `14,063` (Yamuna RF) to **`15,442` hits (LightGBM)** and **`15,276` hits (Ensemble)**—and boosted Hamirpur Aug 2022 from `50 → 248` hits.
- **Stage-Conditioned Hybrid Gate:** Blends bank proximity for small rises (`< 1 m`) with the HAND Ensemble for larger rises (`> 1 m`), rescuing small-rise events (`Agra 2024: 38 → 67`, `Bateshwar 2024: 197 → 409`, `Bateshwar 2022: 4 → 15`).
- **SAR/DEM Audits & Optical Fusion:** Verified `8/8` Sentinel-1 archives contain both `VV` and `VH` bands (with dual-pol support), quantified Copernicus DSM canopy/building elevation bias (`+1.22 m` to `+2.46 m`), and fused Sentinel-1 + Sentinel-2 (`+23.34%` union expansion at Hamirpur July 2023).

### Stage 6 — Downstream Exposure, Hydraulic Depth & Evacuation Routing
- **2D Huber Hydraulic Depth:** Estimates uncalibrated flood depth in Agra (mean `0.82 m`, max `3.35 m`) and Kalpi (mean `0.20 m`, max `2.49 m`) by fitting a sloped water surface to shoreline elevations.
- **Kalpi Stage-Inundation Curves (`95.0–111.0 m MSL`) & Evacuation Graph:** Simulates 22 river heights using **8-connected flooding** from the riverbed and tests shortest-path road reachability (`218` nodes, `254` edges) from **Tari Bulanda Hamlet** to **Kalpi Tehsil HQ** (`>= 0.30 m` stalling depth).
- **Critical Facilities & Live CWC Alerts:** Indexed **141 OSM facilities** (`120` in Agra, `16` in Etawah, `3` in Hamirpur, `2` in Auraiya) via Overpass API, polled live CWC levels for all 6 stations, and exported top `5 km²` priority GeoJSON polygons.

### Stage 7 — Interactive 6-Reach Web Atlas (`frontend/`)
- Exports all reach JSONs, PNG overlays, probe grids, Kalpi 22-frame stage masks, and ROC/PR/Budget curves into `frontend/public/data/`.
- The **React + TypeScript + Vite** app (`frontend/`) provides:
  - 6-reach & multi-event switchers, 6 model/layer overlays, and 3 API-key-free basemaps (Satellite, Streets, Dark).
  - Click-anywhere **Pixel Probe**, **Kalpi CWC Stage Simulator** (`95–111 m`), OSM roads/submerged highlights, and clickable hospital/school markers.
  - **4-Tab Recharts Analytics Drawer** (`ROC-AUC & AP Curves`, `Area-Budget Recall`, `12-Event Comparison`, `Stage & Feature Importances`).

---

## 5. Plain-English Glossary

- **SAR (Synthetic Aperture Radar):** A satellite (Sentinel-1) that shoots microwaves to Earth and measures the echo (**backscatter** in **dB**). Works through clouds and at night.
- **Possible New Water (`0 / 1 / 255`):** `1` = turned from land-like to water-like (`< -17 dB`, drop `> 3 dB`); `0` = dry land or unchanged permanent water; `255` = missing radar coverage.
- **DEM vs. DSM:** A **DEM** measures bare-earth ground height; a **DSM** (Copernicus GLO-30) includes tree tops and building roofs.
- **HAND (Height Above Nearest Drainage):** Vertical height (in metres) above the nearest river/stream—making models portable across cities at different elevations.
- **TPI / TWI / GFI:** **TPI** (Topographic Position Index) spots local depressions vs. ridges; **TWI** (Topographic Wetness Index) shows where water collects; **GFI** (Geomorphic Flood Index) combines drainage area and HAND.
- **AHP (Analytic Hierarchy Process):** Converts expert pairwise rankings into percentage weights with a mathematical **Consistency Ratio (`CR < 0.10`)**.
- **ROC-AUC & Average Precision (AP):** Ranking metrics for rare flood events (`0.01%–2.86%` prevalence); **5 km² Hits** measures how many real flood cells fall inside a fixed `5 km²` inspection budget.
- **SHA-256 Frozen Prediction:** Cryptographic fingerprint saved *before* viewing test flood labels to guarantee zero data leakage.

---

## 6. Repository Layout

- `frontend/` — React + TypeScript + Vite Web GIS Atlas (`public/data/` holds exported static JSON/PNG assets).
- `analysis/` — Python processing, ML, transfer, hydraulic, routing, monitoring, and test scripts (`geo_io.py` enables GDAL-free execution for all core extensions).
- `pilot-data/` — Agra (`001-LYDAGRA`) DEM, Sentinel-1 `.zip` scenes, terrain, ML, depth, and road layers.
- `regional/` — Kalpi (`006-LYDAGR`) scenes, holdout polygon, benchmark JSONs, manifests, and multi-reach summaries.
- `reaches/` — Study windows, configs, terrain, frozen predictions, and optical caches for `bateshwar/`, `etawah/`, `auraiya/`, and `hamirpur/`.
- `susceptibility/` — AHP configs, weighted-overlay builder (`build.py`), and 5-tier susceptibility outputs.
- `exposure/` — Land-cover overlap, hydraulic depth, stage rating curves, evacuation severance, live CWC alerts, priority GeoJSONs, and facility caches.
- `docs/` — Course proposal, expansion plan, onboarding guide, and detailed technical walkthroughs (`docs/guide/00_OVERVIEW_AND_GLOSSARY.md` – `06_BEFORE_AND_AFTER_CHANGELOG.md`).
- `run_pipeline.py` — Master orchestrator for the core Agra–Kalpi QGIS/GDAL pipeline.
- `PROJECT_OVERVIEW.md` — Comprehensive single-document reference of methodology, experiments, and results.
- `Agra Radar Comparison.qgz`, `Agra Susceptibility.qgz` — Pre-configured QGIS desktop workspaces.
