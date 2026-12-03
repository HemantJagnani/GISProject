# 02 · Data & Terrain Pipeline (Step-by-Step)

This document explains **what happens inside every preprocessing stage**—how giant 1 GB Sentinel-1 `.zip` files and elevation tiles turn into clean 30 m grids, water masks, and terrain features.

---

## 1. Master Orchestrator: `run_pipeline.py`

When you run `run_pipeline.py` (from the QGIS Python environment with `osgeo.gdal`), it executes **19 sequential stages** (or **20** if you pass `--from-raw-radar`):

```text
[--from-raw-radar] ──▶ 0. prepare_radar.py (ESA SNAP gpt.exe on raw .zip files)
1.  transfer_ahp.py                    (Apply Agra AHP percentile scales to Kalpi)
2.  check_grids.py                     (Assert pixel alignment across Agra & Kalpi)
3.  train_advanced_ml_and_benchmark.py (7-feat LogReg/RF/HistGBDT + OOF threshold + XAI)
4.  susceptibility/build.py            (Agra 5-tier AHP overlay + ±20% sensitivity)
5.  evaluate_frozen_event.py           (Kalpi 2022 radar validation)
6.  stage_aware_modeling.py            (Kalpi 2023 vs 2022 multi-event analysis)
7.  compare_gauge_models.py            (4-event leave-one-out + gauge & physical rules)
8.  check_optical_corroboration.py     (Agra Jul 2024 Sentinel-2 check + ASF catalog)
9.  vectorize_sar_flooding.py          (Raster masks → dissolved GeoJSON/SHP polygons)
10. fetch_real_osm_roads.py            (Overpass API road download for Agra & Kalpi)
11. compute_water_depth.py             (2D Huber WSE surface + depth/volume rasters)
12. export_exposed_roads.py            (Geometric road-flood overlap accounting)
13. stage_inundation_simulator.py      (Kalpi 95–111 m 8-connected rating curves)
14. network_evacuation_routing.py      (NetworkX road severance graph for Kalpi)
15. compute_exposure.py                (WorldCover Class overlap for Agra & Kalpi)
16. generate_probe_grids.py            (Downsampled JSON grids for original web map)
17. build_interactive_map.py           (Original 2-reach Agra/Kalpi HTML map)
18. update_qgis_projects.py            (Refresh relative paths inside .qgz files)
19. verify_outputs.py                  (Full offline integrity & assertion suite)
```

*(Note: The newer 6-reach pure-Python expansion modules—`hand_and_tributaries.py`, `stage_hybrid_model.py`, `label_cleanup_and_dem_audit.py`, `multi_sensor_fusion.py`, `live_cwc_monitor.py`, `facility_population_exposure.py`, and `build_all_reaches_map.py`—run standalone via `analysis/geo_io.py` without needing GDAL/QGIS.)*

---

## 2. Step 1 — Raw Sentinel-1 Radar to `possible-new-water.tif`
*(Scripts: `analysis/prepare_radar.py`, `analysis/build_reach.py`, XML graphs `*-radar.xml`)*

Raw Sentinel-1A `.zip` files cannot be compared pixel-by-pixel right out of the box because radar satellites view the ground at an angle (causing terrain distortion) and contain grainy "salt-and-pepper" speckle noise. Here is the exact 5-step conversion:

### 2.1 ESA SNAP Graph (`gpt.exe` + `*-radar.xml`)
1. **Read:** Opens the `.zip` archive.
2. **Subset:** Crops to the buffered study window (`geoRegion`) so we don't process hundreds of kilometres unnecessarily.
3. **Calibration:** Converts raw digital numbers into physically calibrated radar backscatter $\sigma^0$ (sigma-nought, **VV polarization**, linear intensity). *(An experimental `analysis/dual-pol-radar.xml` also selects `VV,VH`.)*
4. **Terrain-Correction:** Uses the local Copernicus DEM (`externalDEMApplyEGM=true`) to project radar pixels onto the flat **EPSG:32644** map grid at **20 m** spacing.
5. **Write:** Saves temporary calibrated linear GeoTIFF.

### 2.2 Grid Alignment, Speckle Filtering & Decibels
In Python (`prepare_radar.py`):
1. **Warping (`gdal.Warp`):** Resamples the 20 m calibrated radar image onto the **exact 30 m DEM grid** using `average` resampling (`srcNodata=0, dstNodata=0`).
2. **Speckle Denoising (`median_filter`):** Applies a **3×3 spatial median filter** (`scipy.ndimage.median_filter(linear, size=3)`). Why? Radar images suffer from granular interference ("speckle"). Taking the median of each 3×3 neighborhood removes isolated noisy pixels while keeping sharp water boundaries.
3. **Decibel (dB) Conversion:** Converts smoothed linear intensity into logarithmic decibels where both raw and smoothed values are `> 0`:
   $$\sigma^0_{\text{dB}} = 10 \cdot \log_{10}(\text{smooth})$$
   Missing coverage cells are saved as `-9999.0` (`Float32`).

### 2.3 The Fixed Water-Change Screening Rule
Given a `before` image and an `after` image on the exact same grid:
```python
possible_new_water = np.where(
    (before != -9999) & (after != -9999),
    (before >= -17.0) & (after < -17.0) & (after < before - 3.0),
    255
).astype("uint8")
```
Let's translate those three conditions into plain English:
1. **`before >= -17.0`:** On the earlier date, the pixel looked like **dry land, crops, or urban ground** (NOT already open water).
2. **`after < -17.0`:** On the later date, the pixel's echo dropped below `-17 dB`, meaning it now acts like a **smooth mirror of open water**.
3. **`after < before - 3.0`:** It didn't just hover near `-17 dB` due to noise (e.g., `-16.9 -> -17.1`); its signal actually **dropped by more than 3 dB** (more than 50% drop in linear radar brightness).

**Output Classes:**
- `1` = Possible New Water
- `0` = Dry land, vegetated flood, OR unchanged permanent water
- `255` = Missing radar coverage

---

## 3. Step 2 — Terrain Preparation & Drainage Networks
*(Scripts: `analysis/prepare_reach_terrain.py`, `analysis/grass_reach_drainage.py`, `analysis/hand_and_tributaries.py`)*

### 3.1 Slope & Yamuna River Distance (`prepare_reach_terrain.py`)
- **Slope:** Computed from the 30 m Copernicus DEM in degrees (`gdal.DEMProcessing(..., "slope")`).
- **Yamuna Centreline Distance:** Downloads OSM `waterway=river` ways inside the window, filters strictly for Yamuna names (`yamuna`, `यमुना`, etc. — explicitly excluding tributaries like Chambal or Sengur for the baseline feature), and computes exact Euclidean distance in metres from every 30 m pixel centre to the river polyline.

### 3.2 GRASS GIS Drainage (`grass_reach_drainage.py`)
- Runs GRASS `r.watershed` on a **0.05° (~5.5 km) buffered DEM** around each reach, then clips back to the reach rectangle.
- Outputs **Flow Accumulation (`flow`)** (how many upstream cells drain through each pixel; negative means runoff enters from outside the 0.05° buffer) and **Topographic Wetness Index (`wetness` / TWI)** = $\ln(a / \tan\beta)$, where higher values mean flat, water-collecting terrain.

### 3.3 The Key Breakthroughs for Cross-Reach Transfer

#### Breakthrough A: River-Relative Height (Baseline Portability)
Agra sits at `~146 m` above sea level while Kalpi sits at `~94 m` and Hamirpur at `~88 m`. If you feed raw elevation (`146 m`) into a Machine Learning model trained in Agra, it predicts **zero** flood risk everywhere in Kalpi because Kalpi is `50 m` lower!
**Solution (`river_relative_height`):**
1. Find all valid pixels within `0 <= distance <= 100 m` of the mapped Yamuna.
2. Take their **median elevation** (`146.0 m` in Agra, `128.0 m` in Bateshwar, `117.0 m` in Etawah, `104.0 m` in Auraiya, `94.0 m` in Kalpi).
3. Subtract that constant from every pixel in the reach: `rel_height = elevation - median_river_elev`.
Now `0 m` means "level with the river channel" in *every* city! (Verified by a shift-invariance test in `verify_outputs.py`: adding `+60 m` to the DEM leaves `rel_height` unchanged.)

#### Breakthrough B: Priority-Flood D8 HAND & Full River Network (`hand_and_tributaries.py`)
Even `river_relative_height` has two flaws:
1. A reach is ~15 km long, so the river drops ~3–4 m from upstream to downstream inside one box—subtracting a single median makes upstream look artificially "high" and downstream artificially "low".
2. At **Hamirpur**, the **Betwa River** joins the Yamuna at a different elevation and flows across half the study window. Measuring height/distance relative to the Yamuna alone completely misses Betwa flooding!

So `analysis/hand_and_tributaries.py` builds two pure-Python features using **Priority-Flood D8** (Barnes et al., 2014):
1. **Full River Network Mask (`load_full_river_mask`):** Rasterizes *all* `waterway=river` lines in OSM (Yamuna + Betwa + Chambal + Sengur + unnamed rivers) at 5 m sampling density onto the 30 m grid.
2. **Priority-Flood Depression Filling + D8 Flow Tracing (`compute_priority_flood_d8_hand`):**
   - Starts from valid boundary pixels in a min-heap (`heapq`) sorted by elevation, flooding inward with a tiny `1e-4 m` epsilon uphill step across flat areas so every pixel gets an unambiguous downhill parent `(parent_r, parent_c)`.
   - Traverses pixels in reverse topological order to compute **D8 Flow Accumulation** (`flow_acc`).
   - Marks drainage cells as `river_mask | (flow_acc >= 250)`.
   - Traces downhill elevations in forward topological order so every hillside pixel learns the elevation `drain_elev` of the drainage cell it flows into, yielding **`hand_d8 = max(0, dem - drain_elev)`**.
   - Simultaneously computes **`dist_full_rivers`** (Euclidean distance to the full river network via `scipy.ndimage.distance_transform_edt`) and **`hand_river`** (`dem - elevation_of_nearest_mapped_river_pixel`).

---

## 4. Pure-Python GeoTIFF Engine (`analysis/geo_io.py`)

Because standard Python (`pip`) environments on Windows often lack `osgeo.gdal`, the expansion pipeline includes `analysis/geo_io.py`:
- Reads single-band GeoTIFF tags (`33550` pixel scale, `33922` tiepoint, `42113` nodata, `34735` GeoKey `PixelIsArea` vs `PixelIsPoint`) directly via **Pillow (`PIL.Image`)** and **NumPy**.
- Implements full analytical forward & inverse Transverse Mercator equations (`utm44n_to_wgs84` and `wgs84_to_utm44n` for EPSG:32644, accurate to `< 1e-6` degrees, verified in `test_extensions.py`).
- Implements tie-safe **`area_limited_recall(scores, truth, area_limits_km2, cell_area_km2)`**, ensuring equal-score ties are never split arbitrarily when capping flagged area at `1, 2, 5, 10, 20 km²`.
