# 00 · Overview, Architecture Map & Plain-English Glossary

> **Who this guide is for:** Anyone who wants to understand **every single part** of `c:\GISProject`—from raw satellite radar files all the way to machine learning models, river-level alerts, evacuation road graphs, and the interactive browser map—explained in **simple, clear language** without skipping technical details.

---

## 1. The Big Idea in Two Minutes

Every monsoon, the **Yamuna River** in northern India rises dramatically and overflows onto surrounding farmland, roads, and towns. Government engineers usually predict floods using physics simulators (like HEC-RAS), which need underwater riverbed depth surveys every few hundred metres. Collecting those surveys across hundreds of kilometres is expensive and slow.

This project asks: **Can we use free satellite data, elevation maps, and machine learning to map flood risk and detect actual floodwater across 6 stretches ("reaches") of the Lower Yamuna River—and test honestly where those models work and where they fail?**

It answers four linked questions:

1. **Where is the land naturally flood-prone?** (Terrain Susceptibility using **AHP** & **Machine Learning**)
2. **Where did floodwater actually appear on specific monsoon dates?** (All-weather **Sentinel-1 radar**, cross-checked with **Sentinel-2 optical** imagery and **CWC river gauges**)
3. **If we train a model in one city (Agra), does it work in 5 other cities downstream across different flood years (2022, 2023, 2024)?** (Strict blind spatial & temporal transfer testing)
4. **What infrastructure and people are in harm's way?** (Farmland, buildings, hospitals/schools, water depth estimates, and road evacuation cutoffs)

---

## 2. How the Whole System Fits Together

Think of the project as **two connected pipelines**:

1. **The Core Agra ↔ Kalpi Capstone Pipeline** (`run_pipeline.py`) — Runs the 19-stage original workflow using GDAL/QGIS Python (`susceptibility/`, `pilot-data/`, `regional/`, `exposure/`).
2. **The Multi-Reach Pure-Python Expansion & Live Atlas** (`analysis/hand_and_tributaries.py`, `analysis/stage_hybrid_model.py`, `analysis/label_cleanup_and_dem_audit.py`, `analysis/multi_sensor_fusion.py`, `analysis/live_cwc_monitor.py`, `analysis/facility_population_exposure.py`, `analysis/build_all_reaches_map.py`) — Uses `analysis/geo_io.py` (pure Python + NumPy + Pillow, no GDAL required) to cover **all 6 reaches** and **12 flood episodes**, powering the upgraded 6-reach `interactive_flood_map.html`.

```text
  [Raw Data Sources]
   ├── Sentinel-1A Radar (.zip) ──▶ ESA SNAP + 3x3 Median + (-17 dB / 3 dB rule) ──▶ Possible New Water (0 / 1 / 255)
   ├── Copernicus GLO-30 DEM ────▶ Slope, GRASS Flow/TWI, Priority-Flood D8 HAND, TPI
   ├── OpenStreetMap (OSM) ──────▶ River Centrelines (Yamuna + Betwa/Chambal/Sengur), Roads, Hospitals/Schools
   ├── HydroSHEDS & WorldCover ──▶ Upstream Area, Drainage Density, Land Cover (8 classes)
   ├── CWC River Gauges ─────────▶ Historical (2022–2024) + Live Hourly Water Levels
   └── Sentinel-2 L2A Optical ───▶ Cloud-masked Scene Classification (SCL) Cross-Check
            │
            ▼
  [Modeling & Scoring Layer]
   ├── 1. 5-Factor AHP Weighted Overlay (expert weights + ±20% stability check)
   ├── 2. 7-Feature Agra→Kalpi Benchmark (LogReg, Random Forest, HistGBDT + XAI curves)
   ├── 3. Portable 3-Feature Cross-Reach RF (frozen with SHA-256 checksums)
   ├── 4. HAND + Full-River Network RF (fixes Betwa tributary failure at Hamirpur)
   └── 5. Stage-Conditioned Hybrid Model (blends Bank-Proximity at low rise + HAND RF at high rise)
            │
            ▼
  [Downstream Impact & Visualization]
   ├── 2D Huber Hydraulic Depth & Volume (Agra & Kalpi)
   ├── Kalpi CWC Stage-Inundation Rating Curves (95.0–111.0 m MSL)
   ├── NetworkX Evacuation Severance Graph (Tari Bulanda Hamlet → Kalpi Tehsil HQ)
   ├── WorldCover, Road & Critical Facility Exposure + Top 5 km² Priority GeoJSONs
   └── 6-Reach Interactive Web GIS (interactive_flood_map.html) & QGIS Desktop Projects (.qgz)
```

---

## 3. The Six Study Reaches (Upstream to Downstream)

All 6 reaches sit along the Lower Yamuna River in Uttar Pradesh, India. Every raster grid is projected to **EPSG:32644 (WGS 84 / UTM Zone 44N)** with **30 m × 30 m** square cells (`1 cell = 900 m² = 0.09 ha = 0.0009 km²`).

| # | Reach | CWC Gauge Code | Main Role | Grid Size (Rows × Cols) | Valid Area (km²) | Near-River Elevation | Notable Geography |
|---|---|---|---|---:|---:|---:|---|
| 1 | **Agra** | `001-LYDAGRA` | Primary Training Reach | `712 × 446` (`317,552`) | `283.72` (ML) / `285.80` (radar) | `146.0 m` | Dense urban + cropland (Taj corridor) |
| 2 | **Bateshwar** | `033-LYDAGRA` | Transfer Reach | `452 × 439` (`198,428`) | `178.59` | `128.0 m` | Meander bend downstream of Agra |
| 3 | **Etawah** | `002-LYDAGRA` | Transfer Reach | `450 × 438` (`197,100`) | `177.39` | `117.0 m` | Near Chambal & Sengur tributaries |
| 4 | **Auraiya** | `005-LYDAGRA` | Transfer Reach | `448 × 437` (`195,776`) | `176.20` | `104.0 m` | Near Sengur tributary & canals |
| 5 | **Kalpi** | `006-LYDAGR` | Primary Holdout Reach | `225 × 335` (`75,375`) | `66.26` (holdout) / `66.46` (radar) | `94.0 m` | NH-27 bridge & Tari Bulanda hamlet |
| 6 | **Hamirpur** | `016-LYDAGRA` | New-Reach Confluence Test | `446 × 437` (`194,902`) | `174.86`–`175.05` | `88.0 m` | **Yamuna–Betwa River confluence** |

---

## 4. Plain-English Glossary of Every Term

- **Raster (`.tif` / GeoTIFF):** A grid of equal-sized squares (pixels), like an Excel spreadsheet laid over a map. Every square holds one number—such as ground height in metres or flood probability from `0.0` to `1.0`.
- **Vector (`.geojson` / `.shp`):** Shapes drawn using coordinates: **points** (hospitals, gauges), **lines** (rivers, roads), and **polygons** (flooded patches, city boundaries).
- **EPSG:32644 (UTM Zone 44N):** A flat map coordinate system measured in **metres** (Eastings and Northings) instead of latitude/longitude degrees, so distances and pixel areas (`30 m × 30 m`) stay accurate.
- **DEM (Digital Elevation Model) vs. DSM (Digital Surface Model):** A **bare-earth DEM** measures ground height. Copernicus GLO-30 is technically a **DSM**—meaning tree canopies and building roofs make the elevation look ~1–2 m higher than the bare ground underneath.
- **SAR (Synthetic Aperture Radar — Sentinel-1):** A satellite that shoots microwave beams down to Earth and listens for the echo (**backscatter**, measured in decibels **dB**). Because microwaves pass right through clouds and darkness, radar works during heavy monsoon storms.
  - **Rough land/crops/buildings** bounce radar waves back strongly (`-8` to `-14 dB`, bright).
  - **Calm flat water** acts like a mirror and reflects the radar wave *away* from the satellite (`< -17 dB`, dark).
- **Possible New Water (`0 / 1 / 255`):** Our radar flood label comparing a *before* image and an *after/during* image:
  - `1` = Was land-like (`>= -17 dB`) before, became water-like (`< -17 dB`) after, AND dropped by more than `3 dB`.
  - `0` = Everything else valid (dry land AND unchanged permanent water like the middle of the river).
  - `255` = Missing radar coverage / NoData.
- **HAND (Height Above Nearest Drainage):** How many vertical metres a pixel sits *above the nearest river/drainage channel* rather than above sea level. This lets a model trained at Agra (146 m above sea level) work directly at Kalpi (94 m) or Hamirpur (88 m).
- **CWC Gauge:** A physical water-level sensor operated by India's Central Water Commission, reporting river surface elevation in metres above Mean Sea Level (MSL).
- **AHP (Analytic Hierarchy Process):** Turning expert rankings of 5 terrain factors into consistent percentage weights that add up to `100%`.
- **Prevalence & Class Imbalance:** In our study windows, only **0.01% to 2.86%** of pixels turn into new water (`1`). Because 97%–99.99% of pixels are `0`, standard accuracy is misleading, so we use **ROC-AUC**, **Average Precision (AP)**, and **Equal-Area Inspection Budgets (5 km² hits)**.
- **5 km² Inspection Budget:** Imagine an emergency team only has enough drones/boats/staff to inspect **5 km²** (`~5,555` pixels of `30 m × 30 m`) in a reach. Each model picks its top-scoring `5 km²`, and we count how many actual radar-detected flood cells (`hits`) it catches.
- **SHA-256 Frozen Prediction:** A cryptographic fingerprint saved *before* opening new flood labels, proving the model did not peek at the test answers.

---

## 5. Guide Reading Order

| Document | What You Will Learn |
|---|---|
| **[00 · Overview & Glossary](00_OVERVIEW_AND_GLOSSARY.md)** *(this file)* | Big picture, architecture diagram, 6 reaches, and plain-English glossary |
| **[01 · Dataset Deep Dive](01_DATASET_DEEP_DIVE.md)** | Every dataset, file inventory, dB distributions, optical cloud stats, and real data quirks |
| **[02 · Radar & Terrain Pipeline](02_DATA_AND_TERRAIN_PIPELINE.md)** | SNAP calibration, speckle filtering, water labeling, HAND, and `run_pipeline.py` |
| **[03 · Models & Evaluation Explained](03_MODELS_AND_EVALUATION_EXPLAINED.md)** | AHP, RF, HistGBDT, LogReg, HAND RF, Stage-Hybrid Gate, metrics, and edge cases |
| **[04 · Downstream Analytics & UI](04_DOWNSTREAM_ANALYTICS_AND_UI.md)** | Depth, stage curves, road routing, exposure, optical fusion, live CWC, web map, tests |
| **[05 · Improvement Roadmap](05_PROJECT_IMPROVEMENTS_AND_ROADMAP.md)** | Tested LightGBM/XGBoost/2D-CNN benchmarks, UI upgrades, bug fixes, time-tiered plan |
| **[06 · Before & After Changelog](06_BEFORE_AND_AFTER_CHANGELOG.md)** | Final summary of all implemented code changes, UI upgrades, and Before/After results |
