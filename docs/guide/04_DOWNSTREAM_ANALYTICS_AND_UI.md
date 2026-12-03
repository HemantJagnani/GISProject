# 04 · Downstream Analytics, Exposure, Optical Fusion & Interactive UI

Once terrain probabilities and radar flood masks exist, the project runs **7 downstream modules** to translate pixels into water depth, road closures, population proxies, optical checks, live alerts, and an interactive browser map.

---

## 1. Hydraulic Flood Depth & Volume (`analysis/compute_water_depth.py`)

**Problem:** A flat horizontal pool assumption gives unrealistic water depths along a sloping river (`148.9 m → 146.0 m` across Agra).
**Solution:** Fits a sloped 2D Water Surface Elevation (WSE) plane using **Huber Regression** (robust to DEM outliers):
1. Takes the binary SAR flood mask (`possible_new_water == 1`) and dilates it by a `3×3` square to extract the dry **shoreline boundary ring**.
2. Trims shoreline DEM elevations to the **5th–95th percentile** (filtering out cliff edges or radar noise).
3. Fits $\text{WSE}(x, y) = c_0 + c_x (x - x_0) + c_y (y - y_0)$ using `sklearn.linear_model.HuberRegressor`.
4. Computes water depth inside flooded cells: $d(x,y) = \max(0, \text{WSE}(x,y) - \text{DEM}(x,y))$ and integrates volume in Million Cubic Metres ($\text{MCM}$).

### Measured Outputs (`exposure/hydraulic_depth_results.json`)
- **Agra (Jul 2023, `4,051` shoreline cells):** Bed slope `0.175 m/km`, WSE drops `148.87 → 146.03 m MSL` (`2.84 m` drop), mean depth **`0.82 m`**, max **`3.35 m`**, retained volume **`4.501 MCM`** (`48.87 ha` shallow `<0.5 m`, `77.58 ha` moderate `0.5–1.5 m`, `155.25 ha` deep `>1.5 m`).
- **Kalpi (Jul 2023, `920` shoreline cells):** Bed slope `0.267 m/km` (`cx = -0.000243`, `cy = -0.000110`), WSE drops `96.49 → 95.49 m MSL`, mean depth **`0.20 m`**, max **`2.49 m`**, volume **`0.141 MCM`**.
*(Caveat: Uncalibrated scenario estimates without underwater riverbed bathymetry surveys.)*

---

## 2. Dynamic CWC Stage-Inundation Rating Curves (`analysis/stage_inundation_simulator.py`)

Connects real **Kalpi CWC river stage** (`95.0 m` to `111.0 m MSL` across 22 levels) to 2D flooded area, volume, and road submergence:
1. Applies the calibrated longitudinal gradient (`cx = -0.000243`, `cy = -0.000110`) anchored at the NH-27 bridge (`374500, 2892500` UTM 44N).
2. **8-Connected Hydraulic Filling:** Instead of blindly flooding every low pixel anywhere on the map, uses `scipy.ndimage.label` (3×3 connectivity) and **only keeps flooded zones physically connected to the active riverbed** (`distance <= 40 m`).
3. Samples every road in `regional/kalpi_roads.shp` at 20 m intervals; any point with modeled depth $\ge 0.30\text{ m}$ (vehicle stalling depth) counts toward submerged road length.

### Key CWC Thresholds (`exposure/gauge_stage_inundation_curves.json`)
- **In-Channel (`95.0–99.0 m`):** `244.4 → 562.7 ha`, `2.075 → 18.390 MCM`, `0.50 → 0.58 km` roads cut (`0.7–0.9%`).
- **Warning Level (`107.0 m`):** `894.96 ha`, `73.105 MCM`, `1.97 km` (`2.9%`) roads cut.
- **Danger Level (`108.0 m`):** `1,025.64 ha`, `82.702 MCM`, `2.90 km` (`4.3%`) roads cut.
- **Historic High Flood Level (`110.2 m`):** `1,418.22 ha`, `109.469 MCM`, `4.65 km` (`6.9%`) roads cut.

---

## 3. Topological Evacuation Routing (`analysis/network_evacuation_routing.py`)

Tests whether a low-lying meander hamlet (**Tari Bulanda**, `374960, 2891400`) can reach high-ground shelter (**Kalpi Tehsil HQ**, `373500, 2893500`) as the river rises:
1. Splits `kalpi_roads.shp` at every shared road intersection into a `NetworkX MultiGraph` (**`218` nodes, `254` edges**).
2. Samples elevation every 15 m along each road edge to compute its critical failure stage `h_crit` (where water reaches `>= 0.30 m`).
3. Computes dry shortest path (`7.65 km`), then strips failed edges from `95.0 m` to `111.0 m` in `0.5 m` steps.
- **Honest Result (`exposure/network_evacuation_severance.json`):** Even at the lowest tested stage (`95.0 m`), `2` edges already sit below the `0.30 m` threshold in the 30 m Copernicus DEM, severing connectivity immediately (`first_blocked_test_stage_m = 95.0`, `critical_severance_stage_m = null`). This flags that 30 m DEM resolution cannot resolve raised road embankments/culverts without local elevation verification.

---

## 4. Land Cover, Roads, Critical Facilities & Population Proxies

1. **WorldCover Exposure (`compute_exposure.py` → `exposure/exposure_analysis_results.json`):**
   - **Agra Jul 2023 SAR flood (`542.25 ha`):** `251.28 ha` Cropland, `187.47 ha` Permanent Water (channel margins), `63.90 ha` Grassland, `36.27 ha` Bare/Sparse, `0.27 ha` Built-up.
   - **Kalpi Jul 2023 SAR flood (`69.57 ha`):** `55.53 ha` Permanent Water, `11.07 ha` Cropland, `2.88 ha` Bare/Sparse, `0.09 ha` Grassland, `0.0 ha` Built-up.
2. **Real OSM Road Overlap (`export_exposed_roads.py`, `road_overlap.py` → `exposure/road_infrastructure_exposure_results.json`):**
   - **Agra (`360.03 km`, `555` segments):** **`182.9 m`** (`3` tertiary segments) overlapped Jul 2023 SAR polygons.
   - **Kalpi (`67.41 km`, `128` segments):** **`0.0 m`** overlapped in both Jul 2023 and Aug 2022 SAR polygons.
3. **Critical Facilities & Population Proxy (`facility_population_exposure.py` → `exposure/facility_and_population_exposure.json`):**
   - Queries OSM critical amenities (hospitals, clinics, schools, colleges, shelters, police, fire stations): indexed `16` in Etawah, `3` in Hamirpur, `2` in Auraiya (`0` in Kalpi/Bateshwar windows; Agra bbox hit the OSM `/api/0.6/map` element cap).
   - Uses ESA WorldCover Class 50 Built-up area × `65.0 persons/ha` uncalibrated proxy (or drop-in WorldPop GeoTIFFs at `regional/worldpop/`): estimates **`~95,794`** people in Agra AHP High/Very High (`1,473.75 ha` built-up) vs **`~193`** in top 5 km² RF and **`~18`** in Jul 2023 SAR; **`~21,118`** in Kalpi AHP High/Very High.

---

## 5. Independent Sentinel-2 Optical Audits & Multi-Sensor Fusion

Because monsoon clouds block optical cameras, the project treats Sentinel-2 L2A Scene Classification (`SCL`) strictly as an independent cross-check (`clear = SCL in {4, 5, 6}`):
- **Agra Jul 2024 (`check_optical_corroboration.py`):** Before image had `99.997%` tile cloud cover → `0` of `96` radar hits clear on both dates.
- **Fresh Episodes 5 km² Disagreements (`check_fresh_optical.py`):** Out of `1,258` radar-positive model-disagreement cells across Auraiya 2022 & Bateshwar 2022/2024, **`1,257` (99.92%) were cloud-obscured**.
- **Hamirpur (`evaluate_hamirpur_optical.py`, `multi_sensor_fusion.py`):**
  - Aug 2022 primary: `100%` cloud cover on during-flood date.
  - **Jul 2023 primary (`61.6%` window cloud):** **`230`** of `1,037` radar-positive cells were clear on both dates, and **`201` of `230` (87.4%) confirmed `land_to_water`!**
  - **Multi-Sensor Fusion (`regional/multi_sensor_fusion_results.json`):** Optical also spotted **`242`** true `land_to_water` cells that the `-17 dB / 3 dB` SAR rule missed (flooded crops/sandbars), expanding the combined Hamirpur Jul 2023 flood detection union by **`+23.34%`** (`1,037 → 1,250` cells). Ready to ingest daily MODIS/VIIRS or NISAR layers in `regional/multi_sensor/`.

---

## 6. Live CWC Telemetry & Priority Exporter (`analysis/live_cwc_monitor.py`)

Polls the live CWC HHS API (`ffs.india-water.gov.in`) across all 6 stations, computes `24h`, `72h`, and `12d` stage changes, checks ASF DAAC for recent Sentinel-1 passes, applies the **Stage-Conditioned Hybrid Model** (Bank-Proximity + Agra HAND RF), and exports compact 90 m-blocked WGS84 GeoJSON polygons (`exposure/priority_5km2_<reach>.geojson`) plus `exposure/live_cwc_alert_status.json`.

---

## 7. Interactive Web GIS & QGIS Projects

### 7.1 Six-Reach Interactive Web Dashboard (`analysis/build_all_reaches_map.py` → `interactive_flood_map.html`)
A single self-contained `~5.3 MB` HTML/Leaflet application with:
- **Esri World Imagery** satellite basemap (`dark` glassmorphic HUD).
- **6-Reach Switcher:** Agra, Bateshwar, Etawah, Auraiya, Kalpi, Hamirpur (Betwa).
- **Event Switcher:** Switches SAR `possible-new-water` overlays & benchmark metrics across `2022`, `2023`, and `2024`.
- **Model Toggle + Opacity Slider:** Compares **HAND + Tributary RF** vs. **Yamuna-Only RF** (embedded base64 PNG overlays).
- **Vector Toggles:** Full River Network (Yamuna in blue, Betwa in amber, other tributaries in purple), OSM Roads (Agra & Kalpi), and Top 5 km² Priority Inspection boxes.
- **Live CWC Telemetry Card & 5 km² Benchmark Card.**
- **Click-Anywhere Pixel Probe:** Queries a `~60×60` subsampled JSON grid per reach for coordinates, DEM elevation, relative height, HAND (nearest river), slope, Yamuna vs. full-river distance, both RF scores, and SAR flood labels across all events for that reach.

*(Note: `analysis/build_interactive_map.py` is the older 2-reach Agra/Kalpi builder used by `run_pipeline.py`.)*

### 7.2 QGIS Desktop Workspaces
- `Agra Radar Comparison.qgz`, `Agra Susceptibility.qgz`, and `regional/Lower Yamuna regional study.qgz` (with `.qml` colormaps in `regional/`), maintained via `analysis/update_qgis_projects.py`.

---

## 8. Automated Verification Suites

| Script | Environment Needed | What It Verifies |
|---|---|---|
| `analysis/verify_outputs.py` | QGIS Python (`osgeo.gdal`, `geopandas`) | Raster-to-JSON consistency, `road_overlap.py` fixture, height shift invariance, Agra F1 recovery, stage rating monotonicity, evacuation graph bounds, CWC lag `<1h`, 2024 label reconstruction, 5-reach inventory & AHP |
| `analysis/test_fresh_episodes.py` | QGIS Python | Frozen SHA-256 checksums, zero-positive edge case, tied-score budgets, 4-way disagreement partitions |
| `analysis/test_new_reach.py` | QGIS Python | 12 tests for Hamirpur non-overlap, mask reproduction, `either <= yamuna` distance, gain/loss closure |
| `analysis/test_optical_corroboration.py` | QGIS Python | 6 tests for optical protocol integrity, category closure, shifted-grid rejection |
| **`analysis/test_extensions.py`** | **Standard Python (no GDAL!)** | Coordinate round-trip (`< 1e-6°`), GeoTIFF reader, synthetic D8 HAND valley, dual-pol & SAR+optical fusion fixtures, logistic gate, and existence/sanity of all 6-reach outputs |
| `analysis/check_web_map.py` | Python + Playwright Chromium | Browser click/toggle/pixel-probe smoke test on `interactive_flood_map.html` |
