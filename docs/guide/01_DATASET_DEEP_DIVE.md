# 01 · Dataset Deep Dive (Every File, Distribution & Hidden Quirk)

This document breaks down **every dataset** in `c:\GISProject` in detail—what files exist, what each value means, exact statistics measured directly from the rasters, and important quirks discovered during inspection.

---

## 1. Master Inventory of Study Windows & Grids

Every reach is clipped to a rectangular window around a Central Water Commission (CWC) gauge station and stored on a **30 m × 30 m** raster grid (`0.0009 km²` / `0.09 ha` per pixel) in **EPSG:32644 (UTM Zone 44N)**:

| Reach | Directory | Shape (`H × W`) | Total Pixels | Valid Terrain Pixels | Total Window Area (km²) | WGS84 Bounds `[minLat, minLon, maxLat, maxLon]` |
|---|---|---:|---:|---:|---:|---|
| **Agra** | `pilot-data/` | `712 × 446` | `317,552` | `315,240` *(slope border NaNs)* | `285.80` | `[27.10010, 78.01494, 27.28989, 78.15487]` |
| **Bateshwar** | `reaches/bateshwar/` | `452 × 439` | `198,428` | `198,428` | `178.59` | `[26.87991, 78.50736, 26.99995, 78.64253]` |
| **Etawah** | `reaches/etawah/` | `450 × 438` | `197,100` | `197,100` | `177.39` | `[26.69003, 78.91781, 26.80997, 79.05203]` |
| **Auraiya** | `reaches/auraiya/` | `448 × 437` | `195,776` | `195,776` *(1,116 slope NaNs)* | `176.20` | `[26.37006, 79.41836, 26.48998, 79.55138]` |
| **Kalpi** | `regional/` | `225 × 335` | `75,375` | `73,621` *(holdout poly + radar)* | `67.84` | `[26.09993, 79.69934, 26.15999, 79.80049]` |
| **Hamirpur** | `reaches/hamirpur/` | `446 × 437` | `194,902` | `194,497` (`2022`) / `194,290` (`2023`) | `175.41` | `[25.89995, 80.08908, 26.01999, 80.22088]` |

---

## 2. Sentinel-1A Radar Dataset (8 Raw `.zip` Archives → 12 Reach-Episodes)

### 2.1 Raw Archives on Disk (~1 GB each, tracked via Git LFS)
All 8 archives are **Sentinel-1A IW GRDH** (Interferometric Wide Swath, Ground Range Detected High-Resolution, ~20 m native spacing). An audit (`analysis/label_cleanup_and_dem_audit.py`) confirmed **8/8 archives contain both `VV` and `VH` polarization TIFFs**, though the current aligned `*-radar-db.tif` layers only use **`VV`**.

| Folder | Archive Date & Time (UTC → IST) | Orbit / Pass | Used For Reaches |
|---|---|---|---|
| `pilot-data/` | `2023-06-25 00:44:51 UTC` (`06:14:51 IST`) | Orbit `63` Descending | Agra, Bateshwar, Etawah (Before Jul 2023) |
| `pilot-data/` | `2023-07-19 00:44:52 UTC` (`06:14:52 IST`) | Orbit `63` Descending | Agra, Bateshwar, Etawah (Peak Jul 2023) |
| `pilot-data/` | `2024-07-01 00:44:51 UTC` (`06:14:51 IST`) | Orbit `63` Descending | Agra, Bateshwar (Before Jul 2024) |
| `pilot-data/` | `2024-07-13 00:44:51 UTC` (`06:14:51 IST`) | Orbit `63` Descending | Agra, Bateshwar (After Jul 2024) |
| `regional/` | `2022-08-09 12:46:42 UTC` (`18:16:42 IST`) | Orbit `129` Ascending | Bateshwar, Auraiya, Kalpi, Hamirpur (Before Aug 2022) |
| `regional/` | `2022-08-21 12:46:43 UTC` (`18:16:43 IST`) | Orbit `129` Ascending | Bateshwar, Auraiya, Kalpi, Hamirpur (Peak Aug 2022) |
| `regional/` | `2023-06-17 12:46:44 UTC` (`18:16:44 IST`) | Orbit `129` Ascending | Auraiya, Kalpi, Hamirpur (Before Jul 2023) |
| `regional/` | `2023-07-11 12:46:45 UTC` (`18:16:45 IST`) | Orbit `129` Ascending | Auraiya, Kalpi, Hamirpur (During Jul 2023) |

### 2.2 Backscatter (dB) & Label Statistics Across All 12 Reach-Episodes
Recall the fixed screening rule:
`possible_new_water == 1` if `before >= -17.0` AND `after < -17.0` AND `after < before - 3.0`.

By inspecting every `*-radar-db.tif` and `*-possible-new-water.tif` pair directly, we measured not just positives (`1`) and missing (`255`), but also **permanent water** (`before < -17 & after < -17`), **receding / roughening cells** (`before < -17 & after >= -17 & after > before + 3`), and **near-miss cells** (dropped `> 3 dB` into `-17.0..-15.5 dB`—often shallow/vegetated floodwater that narrowly missed `-17.0 dB`):

| Reach | Episode | Gauge Rise (m) | Valid Cells | Missing (`255`) | Positives (`1`) | Prevalence | Perm Water (`<-17` both) | Receding (`<-17 -> >=-17, +3dB`) | Near-Miss (`-17..-15.5, -3dB`) | Median dB (Before → After) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **Agra** | Jul 2023 | `+5.48` | `317,552` | `0` | `6,067` | `1.91%` | `2,526` | `89` | `1,470` | `-9.58 → -9.19` |
| **Agra** | Jul 2024 | `+0.17` | `317,552` | `0` | `96` | `0.03%` | `2,340` | `15` | `31` | `-9.18 → -9.96` |
| **Bateshwar** | Jul 2023 | `+6.00` | `198,428` | `0` | `5,669` | `2.86%` | `3,963` | `52` | `905` | `-8.25 → -8.71` |
| **Bateshwar** | Jul 2024 | `+0.55` | `198,428` | `0` | `560` | `0.28%` | `3,090` | `23` | `209` | `-8.54 → -7.99` |
| **Bateshwar** | Aug 2022 | `+0.21` | `198,428` | `0` | `19` | `0.01%` | `4,156` | `2,018` | `10` | `-8.67 → -8.41` |
| **Etawah** | Jul 2023 | `+5.49` | `197,100` | `0` | `5,312` | `2.70%` | `3,371` | `74` | `746` | `-7.84 → -7.83` |
| **Auraiya** | Jul 2023 | `+1.55` | `195,776` | `0` | `1,379` | `0.70%` | `6,240` | `322` | `349` | `-11.08 → -8.76` |
| **Auraiya** | Aug 2022 | `+4.55` | `195,776` | `0` | `1,331` | `0.68%` | `2,858` | `228` | `425` | `-9.83 → -9.14` |
| **Kalpi** | Jul 2023 | `+1.62` | `73,845` | `1,530` | `773` | `1.05%` | `3,069` | `127` | `36` | `-11.15 → -8.43` |
| **Kalpi** | Aug 2022 | `+5.25` | `73,845` | `1,530` | `881` | `1.19%` | `3,571` | `21` | `306` | `-10.35 → -8.66` |
| **Hamirpur** | Aug 2022 | `+6.63` | `194,497` | `405` | `3,269` | `1.68%` | `4,988` | `552` | `2,161` | `-10.44 → -8.87` |
| **Hamirpur** | Jul 2023 | `+1.68` | `194,290` | `612` | `1,037` | `0.53%` | `6,183` | `3,950` | `330` | `-11.80 → -9.59` |

#### Key Dataset Insights from Radar Backscatter:
1. **Extreme Class Imbalance:** Positives (`1`) make up only **0.01% to 2.86%** of cells.
2. **Near-Miss Floodwater:** In Hamirpur Aug 2022 (`+6.63 m` surge), **2,161 cells** dropped by `> 3 dB` to between `-17.0` and `-15.5 dB`—almost as large as the `3,269` official detections! Single-threshold VV `-17 dB` cuts off partially flooded vegetation or wind-roughened water.
3. **Dry Sand / Soil Darkening vs. Wetting:** Notice Hamirpur Jul 2023 (`3,950` "receding" cells, median `before = -11.80 dB -> after = -9.59 dB`) and Bateshwar Aug 2022 (`2,018` "receding" cells). Smooth dry river sandbars before the monsoon can mimic water backscatter (`< -17 dB`), then become brighter (`> -17 dB`) once wetted by rain or covered in emerging monsoon grass.
4. **Why Kalpi Has `1,530` Missing Cells:** `kalpi-holdout.geojson` masks a rectangle slightly smaller than the `225 × 335` grid (`1,530` cells lie outside the holdout polygon and are marked `255`). Also `regional/kalpi-elevation.tif` has `1,116` NaN cells outside the valid zone (`74,259` valid DEM cells, `73,621` valid joint terrain+holdout+radar cells).
5. **Why Hamirpur Has `405` (`2022`) and `612` (`2023`) Missing Cells:** Sentinel-1 Orbit `129` swath edge slightly clips the eastern corner of Hamirpur (`405` or `612` pixels outside radar coverage = `255`).

---

## 3. Terrain, Elevation & Drainage Datasets

### 3.1 Elevation (`*-elevation.tif`) & Slope (`*-slope-degrees.tif`)
- **Source:** Copernicus GLO-30 DEM (`Copernicus_DSM_COG_10_*` 1°×1° tiles stored in `pilot-data/`, `reaches/`, `regional/`), projected and bilinearly resampled to 30 m in `EPSG:32644`.
- **Slope:** Computed in degrees via `gdal.DEMProcessing(..., "slope")`.

Measured terrain profile across the 6 reaches (upstream → downstream):

| Reach | DEM Range (m MSL) | Median DEM | Near-River Median (≤100 m) | Slope Median / p90 / Max (°) | Mapped Rivers in OSM Cache |
|---|---:|---:|---:|---|---|
| **Agra** | `144.50 – 186.78` | `165.85 m` | `146.00 m` | `0.78° / 2.58° / 22.24°` | Yamuna |
| **Bateshwar** | `122.50 – 168.24` | `152.86 m` | `128.00 m` | `1.56° / 5.65° / 23.65°` | Yamuna |
| **Etawah** | `108.00 – 162.47` | `144.56 m` | `117.00 m` | `1.87° / 5.95° / 23.07°` | Yamuna, Chambal, Sengur, unnamed |
| **Auraiya** | `103.50 – 152.89` | `134.65 m` | `104.00 m` | `0.79° / 3.47° / 26.19°` | Yamuna, Sengur |
| **Kalpi** | `88.67 – 141.95` | `117.66 m` | `94.00 m` | `1.57° / 3.91° / 30.52°` | Yamuna |
| **Hamirpur** | `87.00 – 128.93` | `110.60 m` | `88.00 m` | `0.86° / 3.35° / 27.62°` | Yamuna, Betwa, unnamed |

*(Notice Bateshwar and Etawah have noticeably steeper median slopes—`1.56°` and `1.87°` vs `0.78°` at Agra—due to the famous Yamuna/Chambal badland ravines!)*

### 3.2 River Distance (`*-river-distance-metres.tif`) vs. Full River Network
- **Original `*-river-distance-metres.tif`:** Euclidean distance in metres to **named Yamuna ways only** from OpenStreetMap (`river-source.json` / GeoJSON).
  - Median distance to Yamuna: Agra `3,523 m`, Bateshwar `1,321 m`, Etawah `1,877 m`, Auraiya `3,202 m`, Kalpi `1,859 m`, Hamirpur `2,688 m`.
- **Full River Network (`hand_and_tributaries.py`):** Includes all `waterway=river` ways (Yamuna + Betwa + Chambal + Sengur + unnamed rivers). At **Hamirpur**, median distance drops by half from **`2,687.7 m` to `1,366.2 m`** once the **Betwa** river is included!

### 3.3 GRASS GIS Flow & Wetness (`*-flow.tif`, `*-wetness.tif`)
- Computed using GRASS 8.5 `r.watershed` inside a `0.05°` (~5.5 km) buffered DEM window (`analysis/grass_reach_drainage.py`).
- **Negative Flow Accumulation:** In `r.watershed`, negative values flag cells that receive surface runoff from *outside* the buffered DEM rectangle (Agra `5.7%`, Bateshwar `2.6%`, Etawah `3.1%`, Auraiya `5.7%`, Kalpi `11.3%` negative). Because of this, models take `log1p(abs(flow))` rather than raw `flow`.

### 3.4 HydroSHEDS Regional Hydrology (Agra & Kalpi Only)
- `regional/{agra,kalpi}-upstream-hectares.tif` and `{agra,kalpi}-drainage-km-per-km2.tif`: derived from 15-arcsecond (~400–460 m) HydroSHEDS Asia ACA and D8 grids, measuring upstream catchment area (ha) and drainage density (km/km² for links draining ≥ 1,000 ha over a 5×5 native window). Not generated for the other 4 reaches.

---

## 4. Land Cover, Roads, Facilities & Optical Datasets

### 4.1 ESA WorldCover 2021 (`regional/{agra,kalpi}-landcover-2021.tif`)
Resampled via nearest-neighbour to 30 m (`Agra` & `Kalpi` only):

| Class Code | Land Cover Type | Agra Pixels (%) | Kalpi Pixels (%) |
|---:|---|---:|---:|
| `10` | Tree Cover | `24,968` (`7.9%`) | `17,145` (`22.7%`) |
| `20` | Shrubland | `10` (`0.003%`) | `46` (`0.06%`) |
| `30` | Grassland | `45,033` (`14.2%`) | `13,376` (`17.7%`) |
| `40` | **Cropland** | `180,975` (**`57.0%`**) | `34,627` (**`45.9%`**) |
| `50` | **Built-up** | `57,248` (**`18.0%`**) | `4,485` (`6.0%`) |
| `60` | Bare / Sparse | `3,397` (`1.1%`) | `745` (`1.0%`) |
| `80` | **Permanent Water** | `5,886` (`1.9%`) | `4,951` (`6.6%`) |
| `90` | Herbaceous Wetland | `35` (`0.01%`) | `0` (`0%`) |

### 4.2 OpenStreetMap Roads & Critical Facilities
- **Roads (`pilot-data/agra_roads.*`, `regional/kalpi_roads.*`):** Fetched via Overpass API (`analysis/fetch_real_osm_roads.py`):
  - **Agra:** `555` road segments totaling **`360.03 km`** (motorway, trunk, primary, secondary, tertiary).
  - **Kalpi:** `128` road segments totaling **`67.41 km`** (trunk, primary/secondary, tertiary, residential, unclassified).
- **Facilities (`exposure/facilities_cache/*_facilities.json`):** Fetched via OSM v0.6 `/api/0.6/map` (`analysis/facility_population_exposure.py`):
  - Etawah: `16` facilities (8 hospitals, 5 schools, 2 colleges, 1 clinic); Hamirpur: `3` (2 hospitals, 1 clinic); Auraiya: `2` (2 hospitals); Bateshwar & Kalpi: `0` inside the bbox; Agra: dense city bbox exceeded OSM `/api/0.6/map` element limit (`0` cached).

### 4.3 Sentinel-2 L2A Optical Cache (`reaches/hamirpur/optical_cache/`)
Contains 6 full MGRS `44RMP` Scene Classification Layer (`SCL`) rasters (`5490 × 5490` at 20 m native resolution). Only `SCL` classes `4` (vegetation), `5` (bare soil), and `6` (water) are usable clear pixels; classes `3, 8, 9, 10` are cloud shadows/clouds/cirrus and `0` is no-data:
- `2023-06-17` (before Jul 2023): **`96.2%`** clear across tile!
- `2023-07-12` (during Jul 2023): **`24.9%`** clear across tile (`31.46%` clear inside Hamirpur window when paired with June 17).
- `2022-08-21` (during Aug 2022): **`0.0%`** clear (`99.96%` cloud/cirrus)—completely unusable optically.

### 4.4 CWC River Gauge Telemetry (`regional/gauge-scene-matches.json`, `reaches/*/gauge-matches.json`, `exposure/live_cwc_alert_status.json`)
- Historical archive: `diagram-chasing/cwc-flood-forecasts/daily.parquet` + CWC hourly HHS API (`ffs.india-water.gov.in`).
- Every Sentinel-1 pass has a matched hourly CWC reading taken **14.9 to 16.8 minutes before satellite overpass**, plus the previous Indian calendar day's 24-hour mean.
- Live CWC monitoring (`live_cwc_monitor.py`) pulls real-time hourly readings for all 6 stations (`175k–228k` historical rows per station).

---

## 5. Five Subtle Dataset Quirks & Pitfalls Discovered During Inspection

1. **1-Pixel Slope Border NaNs (`Agra` & `Auraiya`):**
   `agra-pilot-slope-degrees.tif` has **`2,312` NaN pixels** (`(712 + 444) × 2`, an exact 1-pixel border from GDAL slope edge calculation), reducing Agra's usable count from `317,552` to `315,240`. `auraiya-slope-degrees.tif` has **`1,116` NaNs**. The other 4 reaches have `0` slope NaNs.
2. **Negative `HAND River` Values (`-3.06 m` to `-12.98 m`):**
   Because Copernicus GLO-30 is a **DSM** (not bare-earth) and OSM river centrelines can pass over bridges or high riverbanks, `nearest_river_elev` can exceed adjacent low floodplain pixels—producing `hand_river` down to **`-12.98 m`** at Hamirpur and **`-10.79 m`** at Bateshwar.
3. **Permanent Water Contaminates Raw Radar Labels (`Class 80`):**
   Per `regional/label_cleanup_and_dem_audit.json`, **`84.95%`** of `agra_2024` raw radar positives (`79/93`), **`79.82%`** of `kalpi_2023` (`617/773`), and **`34.57%`** of `agra_2023` (`2,083/6,025`) lie inside **ESA WorldCover Class 80 (Permanent Water)**! During low-water events, most radar "new water" hits are shifting exposed sandbars inside the active channel rather than out-of-bank floodplain flooding.
4. **Copernicus DSM Canopy & Building Elevation Bias:**
   On Agra (`25.9%` tree+built-up) and Kalpi (`28.7%` tree+built-up), Copernicus DSM elevations sit **`+1.22 m` to `+2.46 m` higher** (median) and **`+3.44 m` to `+5.95 m` higher** (90th percentile) than neighboring bare-ground cells (`Classes 30/40/60`), causing models to underestimate flood risk inside tree groves and dense towns.
5. **Pillow `read_geotiff()` vs. 64-bit Float TIFFs:**
   `analysis/geo_io.py` uses Pillow (`PIL.Image`) for pure-Python TIFF reading, which works on all `float32` and `uint8` project TIFFs, **but cannot open 64-bit float GRASS outputs** like `pilot-data/agra-pilot-flow.tif` (`UnidentifiedImageError`). Scripts reading GRASS `flow.tif` require `osgeo.gdal` or `rasterio`.
