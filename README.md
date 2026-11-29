# Lower Yamuna flood analysis

This third-year GIS project maps possible new water along the Lower Yamuna using satellite radar. It compares terrain models with distance to the river and checks detections against optical imagery and gauge readings across six study reaches.

## Get the project

Install Git and Git LFS before cloning. The full checkout includes eight Sentinel-1 archives. Allow about 18 GB for the working files and local LFS cache, plus temporary space for radar processing.

~~~powershell
git lfs install
git clone https://github.com/HemantJagnani/GISProject.git
cd GISProject
git lfs pull
~~~

## Start here

- New to GIS? Read the [onboarding guide](docs/Yamuna%20Flood%20Mapping%20Onboarding%20Guide.docx).
- Open `interactive_flood_map.html` to explore the results in a browser, or open an included `.qgz` project in QGIS.
- The six study reaches are Agra, Bateshwar, Etawah, Auraiya, Kalpi and Hamirpur. Results describe possible new water inferred from radar. Optical imagery offers a separate check where both dates are clear.

## Verify the included results

From the repository root, run the following command with your QGIS Python launcher. It checks the archived maps, model comparisons and optical results offline. Keep the full checkout, including the original scene archives, because some checks read the scene metadata inside those ZIP files.

~~~powershell
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/verify_outputs.py
~~~

## Rebuild the main pipeline

Run from the project directory in PowerShell using the QGIS Python environment with NumPy, SciPy, scikit-learn, GeoPandas, Shapely, Matplotlib, NetworkX, Requests and GDAL installed. The standard rebuild also needs network access for external imagery catalogs and OpenStreetMap data.

```powershell
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' run_pipeline.py --from-raw-radar
```

Omit `--from-raw-radar` to reuse the aligned radar images and water masks. The raw option uses ESA SNAP and the local Sentinel-1 archives. Set `SNAP_GPT` if SNAP is installed outside its default Windows location. Both modes use the prepared terrain, river-distance, HydroSHEDS and WorldCover inputs.

## Project layout

- `docs/` holds the proposal, plans and onboarding guide.
- `reaches/` holds additional reach experiments and their saved outputs.
- `analysis/` contains the processing stages, regression checks and editable ML settings.
- `pilot-data/` contains Agra observations, terrain and map layers.
- `regional/` contains Kalpi observations, regional hydrology, the holdout polygon, test outputs and benchmark metrics.
- `susceptibility/` contains the AHP judgments, weighted-overlay builder and Agra sensitivity outputs.
- `exposure/` contains the land-cover overlap, exploratory depth scenario and numerical feature-response curves.
- QGIS projects use the existing data paths. Run the pipeline before opening a project when regenerating layers on Windows.

## Interpretation and extension

The target is newly water-like radar return on the July acquisition. Zero includes unchanged permanent water. Neither class establishes observed damage. The fixed screening rule uses a July signal below -17 dB, a June signal at least -17 dB and a drop exceeding 3 dB. Sampling uses Agra only. The operating threshold uses buffered spatial folds within Agra. Evaluation includes all valid, labelled Kalpi cells inside the reserved reach. Repeated analysis of this benchmark makes a new event or reach important for future model selection.

Forest outputs are ranking scores from class-weighted, sampled training data. Evaluate average precision, prevalence and the confusion matrix alongside ROC-AUC. Numerical partial-dependence curves describe the fitted forest. They do not establish physical thresholds. The exploratory depth layer uses a single assumed water level from the adjacent terrain. Its values are scenario estimates without gauge or field calibration.

For road exposure, run `analysis/road_overlap.py ROADS WATER OUTPUT.gpkg` with sourced road centrelines and a radar polygon layer. The output measures geometric overlap. Settlement isolation requires a routable network, destinations and an explicit closure scenario. The pipeline makes no evacuation decisions.

## Gauge observations and road routing

The eight Sentinel-1 scenes have preceding-day gauge summaries in
`regional/gauge-scene-matches.json`. Each pass also includes the latest CWC HHS gauge reading within the preceding hour. Each mean uses 24 readings from the
previous complete Indian calendar day at the corresponding station. To refresh
the file, run `python analysis/match_gauge_scenes.py PATH_TO_DAILY_PARQUET`
in a Python environment with PyArrow. This fetches the two station histories from CWC. The JSON records the source, attribution
and checksum. The terrain model still trains on a single Agra event.

The routing scenario connects road ways at shared mapped vertices. Its endpoints
are the mapped road nodes nearest two approximate locations. The output records
the distance from each requested location to the road. A closure at the first
tested level gives an upper bound on the scenario threshold.

The July 2024 Agra pair is a reserved test. Both comparison models train on the three earlier events. The radar labels and aligned images are in pilot-data/event-2024. The paired comparison records ranking metrics and counts at a fixed score of 0.5 in regional/event-held-out-gauge-comparison.json.
## Etawah expansion pilot

The Etawah configuration defines a rectangular study window around CWC station 002-LYDAGRA. It reuses the two Agra orbit-63 archives for June 25 and July 19, 2023. From the project root, run the following commands to regenerate its gauge matches and radar layers.

~~~powershell
python analysis/reach_gauges.py reaches/etawah/config.json
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/build_reach.py reaches/etawah/config.json
~~~

The builder checks catalog footprints, prepares a projected 30 m Copernicus terrain grid, runs SNAP and independently reconstructs the labels. In the resulting possible-new-water layer, 1 means the radar change rule was met, 0 means it was not met, and 255 marks missing coverage. Etawah shares the July 2023 flood episode with the existing reaches.

Etawah drainage and AHP use GRASS flow accumulation and topographic wetness
computed inside the buffered elevation window. Negative accumulation flags
possible contributions from outside that window. See the drainage layer before
interpreting high scores near upstream boundaries. The Etawah AHP config uses
the saved binary radar labels and the Agra factor weights. Its scores are
ranked within Etawah. The transfer comparison adds wetness and flow to the
three-input forest and stores the paired results in
reaches/etawah/terrain-transfer-with-drainage.json.
## July 2023 reach inventory

Bateshwar reuses the Agra radar pair on orbit 63. Auraiya reuses the Kalpi pair on orbit 129. Each has a rectangular gauge-centred window, stored in its reach configuration. Regenerate the radar and matched readings using the Etawah commands above with the corresponding configuration path.

Run the following command in the QGIS Python environment after the five maps are available.

~~~powershell
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/build_reach_inventory.py
~~~

The inventory records usable area, missing cells, possible new water and gauge change per reach. The July images were acquired on different dates during the same flood episode. Use the dates when comparing reaches, and retain the local coverage footprints when displaying results.

## Lower Yamuna reach transfer and susceptibility

Terrain inputs (slope in degrees, Euclidean distance in metres to the mapped Yamuna centreline, and GRASS flow accumulation / topographic wetness) and 3-input model transfer evaluations are generated with the commands below:

~~~powershell
# 1. Prepare slope, river distance, relative height, and buffered drainage
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/prepare_reach_terrain.py

# 2. Evaluate Agra-trained 3-input RF and Nearest-River transfer across reaches
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/evaluate_reach_transfer.py

# 3. Build five-class AHP susceptibility maps for Bateshwar and Auraiya
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' susceptibility/build.py susceptibility/bateshwar.json reaches/bateshwar susceptibility/bateshwar
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' susceptibility/build.py susceptibility/auraiya.json reaches/auraiya susceptibility/auraiya

# 4. Regenerate five-reach inventory and run full verification
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/build_reach_inventory.py
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/verify_outputs.py
~~~

The cross-reach comparison records ROC-AUC, average precision, and area-budget recall (1, 2, 5, 10, 20 km²) in `regional/cross_reach_transfer_comparison.json`. River centrelines are filtered specifically for named Yamuna ways from OpenStreetMap, excluding tributaries such as the Sengur and Chambal rivers.

## Fresh flood episode testing

To test the frozen Agra July 2023 three-input Random Forest and nearest-river baseline against fresh flood events outside July 2023 without data leakage:

~~~powershell
# 1. Verify baseline, freeze predictions and generate dated experiment manifest
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/freeze_reach_predictions.py

# 2. Process fresh Sentinel-1 radar pairs and evaluate area budgets and disagreement
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/process_fresh_events.py

# 3. Check Sentinel-2 optical corroboration at model disagreement locations
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/check_fresh_optical.py

# 4. Run automated test suite for fresh episode evaluations
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/test_fresh_episodes.py
~~~

Predictions are frozen in `*-terrain-rf-prob.tif` and `*-river-distance-rank.tif` with SHA-256 checksums logged before opening new radar labels. Results, gauge observations, and 4-way 5 km² disagreement decompositions are stored in `regional/fresh_episode_evaluation_results.json` and event subdirectories (`reaches/auraiya/event-2022`, `reaches/bateshwar/event-2024`, `reaches/bateshwar/event-2022`).




For a repeat audit, the freeze command retrains the model in memory and compares newly generated rasters in a temporary folder with the archived checksums. The original manifest remains in place. Checksums establish that the scores can be reproduced. They cannot independently date the original freeze. To reuse the saved radar images, add `--reuse-radar` to the processing command. This still retrieves gauge readings for the exact satellite passes. The project-wide verifier checks the archived outputs offline.

At a 5 km² budget the terrain model found more radar detections in Auraiya in August 2022. River distance found more in both Bateshwar tests. The two August tests share satellite passes, and Bateshwar had only 19 positive cells that August. These comparisons cannot establish that river rise causes either model to win. Across the three events, only one of the 1,258 radar-positive cells where the methods disagreed had clear optical classifications on both dates. It was already classified as water on the earlier date.

## New reach spatial transfer testing (Hamirpur)

To test whether the frozen Agra July 2023 three-input Random Forest transfers to a genuinely new river reach on the Lower Yamuna mainstem outside the five previous study windows:

~~~powershell
# 1. Build Hamirpur reach terrain inputs and freeze predictions before radar processing
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/build_hamirpur_terrain_and_freeze.py

# 2. Process Hamirpur radar pair, retrieve CWC gauge observations, and evaluate models
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/process_hamirpur_event.py

# 3. Generate cross-reach summary and run automated test suite including edge cases
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/build_multi_reach_summary.py
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/test_new_reach.py
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/verify_outputs.py
~~~

Hamirpur covers `[80.09, 25.90, 80.22, 26.02]` (EPSG:32644) centered on CWC telemetry station `016-LYDAGRA` (`[80.15389, 25.96028]`) at the Betwa confluence on the Lower Yamuna, completely non-overlapping with prior windows. The August 2022 Orbit 129 ascending pair (`20220809` and `20220821`) on disk captured a +6.63 m gauge rise (from 92.72 m to 99.35 m, both measured within 17 minutes preceding the pass). 

The archived prediction files reproduce the SHA-256 checksums recorded in `regional/hamirpur_experiment_manifest.json`. At a 5 km² inspection budget across 194,497 usable cells, the terrain Random Forest detected 46 of 3,269 radar-positive cells (ROC-AUC 0.6857, AP 0.0337) compared to 18 detections for Nearest River (ROC-AUC 0.5580, AP 0.0199). The 4-way disagreement decomposition identified 7 cells found by both, 39 found only by terrain, 11 found only by nearest-river, and 3,212 missed by both methods.

The original evaluation command wrote its results back into the experiment manifest. Its timestamp and status field cannot establish when the original freeze occurred. Repeat runs now rebuild predictions in a temporary directory and verify both archived checksums. Evaluation writes to the separate results file. Use `--reuse-radar` on the Hamirpur processing command for the offline repeat check.

Both methods found a small share of the radar-positive cells at Hamirpur (1.41% for terrain and 0.55% for river distance). These are detections of possible new water during one shared episode at the Yamuna–Betwa confluence. The distance input measures proximity to the mapped Yamuna only.

## Tributary flood dynamics and multi-river evaluation (Hamirpur confluence)

In August 2022, 2,553 of 3,269 possible-new-water detections were closer to the mapped Betwa. Both original methods missed all 2,553 at the 5 km² budget. Of the 716 detections closer to the Yamuna, terrain missed 670 and nearest-Yamuna missed 698. No usable cells were equidistant at the stored map precision. The river groups describe location only.

Each method selected 5,555 cells in this comparison. Uniform random selection of that many cells has an expected 93.37 detections. All three August counts fell below that benchmark. The archived July manifest was previously rewritten after evaluation, so it cannot establish when predictions were frozen. Repeat runs now verify the archived checksums. Use `--from-raw` to rebuild the July radar images and `--refresh-gauges` to request the station readings again.

~~~powershell
# 1. Run Nearest-Either-River evaluation for August 2022
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/evaluate_hamirpur_either_river.py

# 2. Process and evaluate second episode (July 2023 Orbit 129 ascending, +1.68 m rise at CWC 016-LYDAGRA)
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/run_hamirpur_july_2023.py

# 3. Update summary and execute comprehensive test suite
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/build_multi_reach_summary.py
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/test_new_reach.py
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/verify_outputs.py
~~~

### Two-episode comparison results at 5 km² budget:

1. **August 2022 (+6.63 m gauge rise, 3,269 detections, expected random = 93.37 hits):**
   - Nearest Yamuna: 18 hits (missed 3,251)
   - Terrain RF (Agra-trained): 46 hits (missed 3,223)
   - Nearest Either River: 39 hits (missed 3,230)
   - Gain/Loss (Nearest Either vs Nearest Yamuna): gained 29 Betwa detections, lost 8 Yamuna detections, net gain of +21 hits.
   - At 20 km² budget: Nearest-Either captured **1,427 hits** (ROC-AUC 0.8778) vs 704 for Nearest-Yamuna and 1,320 for Terrain RF.

2. **July 2023 (+1.68 m gauge rise, 1,037 detections, expected random = 29.65 hits):**
   - Nearest Yamuna: 111 hits (3.7× random, missed 926)
   - Terrain RF (Agra-trained): 173 hits (5.8× random, missed 864)
   - Nearest Either River: **240 hits** (8.1× random, 2.16× Nearest Yamuna, missed 797)
   - Gain/Loss (Nearest Either vs Nearest Yamuna): gained 209 Betwa detections, lost 80 Yamuna detections, **net gain of +129 hits**.
   - At 10 km² budget: Nearest-Either found **549 hits** (52.9% recall) vs 172 for Nearest-Yamuna and 264 for Terrain RF.

## Independent optical corroboration (Sentinel-2 L2A SCL)

To check whether satellite radar change detections ('possible new water') are corroborated by optical land-to-water transitions, Sentinel-2 Level-2A Scene Classification Layer (SCL) rasters covering MGRS tile `44RMP` were evaluated following `regional/hamirpur_optical_protocol.json`:

~~~powershell
# 1. Download / cache Sentinel-2 L2A SCL rasters
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/cache_optical_data.py

# 2. Evaluate optical corroboration across gain/loss groups and radar-negative selections
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/evaluate_hamirpur_optical.py

# 3. Run automated optical verification and full project test suite
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/test_optical_corroboration.py
& 'C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat' analysis/verify_outputs.py
~~~

### Optical results at Hamirpur

| Primary optical comparison | Radar detections gained by adding Betwa | Gained cells clear on both dates | Radar detections lost | Lost cells clear on both dates |
|---|---:|---:|---:|---:|
| August 2022 | 29 | 0 | 8 | 0 |
| July 2023 | 209 | 4 | 80 | 0 |

All four clear July gains were classified as water on both dates. Across the full July reach, 201 of the 230 clear radar-positive cells showed land becoming water. All 201 were among the cells missed by both distance methods at 5 km². The three methods also selected radar-negative cells showing optical land-to-water change (12 for Yamuna, 15 for either river, 16 for terrain). Their selections can overlap.

An August comparison using 19 August found four land-to-water changes among 75 clear radar-positive cells. None of the gains or losses was clear. The July primary scene had 61.6% study-window cloud cover, below the protocol’s 90% trigger. The alternate July pair is retained as exploratory. The archived protocol contains observed cloud conditions, so its date alone cannot establish a blind registration.

Pass `--refresh` to the cache command to verify fresh source downloads. The offline verifier checks the six image hashes. Numerical outputs include scene time offsets, coverage, distinct clear source pixels on each date, and unresolved categories. Distinct image pixels can still be spatially correlated.
