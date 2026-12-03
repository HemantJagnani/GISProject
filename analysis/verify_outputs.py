import json
import numpy as np
from osgeo import gdal
from pathlib import Path
from sklearn.metrics import roc_auc_score, average_precision_score

r = Path("regional")
metrics = json.loads((r / "advanced_ml_benchmark_results.json").read_text())

def raster(name):
    return gdal.Open(str(r / name)).ReadAsArray()

cm = raster("kalpi-spatial-confusion-matrix.tif")
scores = raster("kalpi-random-forest-prob.tif")
labels = raster("kalpi-possible-new-water.tif")
keep = cm > 0
assert keep.sum() == metrics["testing_samples"]
pred = scores[keep] >= np.float32(metrics["optimal_decision_threshold"])
positive = labels[keep] == 1
assert np.array_equal(cm[keep], np.select([pred & positive, ~pred & ~positive, pred & ~positive], [1, 2, 3], default=4))
assert np.isclose(roc_auc_score(positive, scores[keep]), metrics["kalpi_holdout_auc"]["Random Forest"], atol=.0001)
assert np.isclose(average_precision_score(positive, scores[keep]), metrics["average_precision"]["Random Forest"], atol=.0001)
print("1. Independent raster and metric checks passed")

import geopandas as gpd
from shapely.geometry import LineString, box
from road_overlap import intersect_roads

roads = gpd.GeoDataFrame(geometry=[LineString([(0,0),(100,0)]), LineString([(0,50),(100,50)])], crs=32644)
patches = gpd.GeoDataFrame(geometry=[box(10,-5,30,5), box(20,-5,60,5)], crs=32644)
assert intersect_roads(roads, patches, 32644).overlap_m.tolist() == [50.]

for name, folder in [('agra', Path('pilot-data')), ('kalpi', r)]:
    depth = gdal.Open(str(folder / (name + '-flood-depth-meters.tif'))).ReadAsArray()
    mask = gdal.Open(str(folder / (name + '-possible-new-water.tif'))).ReadAsArray()
    assert np.all(depth[mask != 1] == -9999) and np.all(depth[mask == 1] >= 0)
    exposure = json.loads(Path('exposure/exposure_analysis_results.json').read_text())[name]
    assert sum(c['cells'] for c in exposure['landcover_summary'].values()) == exposure['total_valid_cells']
    assert np.isclose(sum(exposure['flood_by_landcover_ha'].values()), exposure['flood_detected_ha'])
print("2. Road-intersection fixture, depth mask and exposure totals passed")

from train_advanced_ml_and_benchmark import river_relative_height
height = np.array([[98., 100., 110., np.nan]])
distance = np.array([[10., 80., 450., 800.]])
assert np.allclose(river_relative_height(height, distance), [[-1., 1., 11., np.nan]], equal_nan=True)
assert np.allclose(river_relative_height(height + 60, distance), river_relative_height(height, distance), equal_nan=True)

from sklearn.metrics import precision_recall_curve
oof = gdal.Open('pilot-data/agra-ml-held-out-score.tif').ReadAsArray()
train_labels = gdal.Open('pilot-data/agra-possible-new-water.tif').ReadAsArray()
valid = oof >= 0
p, recall, ts = precision_recall_curve(train_labels[valid], oof[valid])
f1 = 2 * p[:-1] * recall[:-1] / np.maximum(p[:-1] + recall[:-1], 1e-12)
assert float(ts[np.argmax(f1)]) == metrics['optimal_decision_threshold']
print("3. River-height invariance and independent Agra threshold recovery passed")

# 4. Dynamic Gauge-Stage Inundation Simulator Assertions
stage_data = json.loads(Path("exposure/gauge_stage_inundation_curves.json").read_text())
stages = stage_data["stages"]
assert len(stages) >= 20
areas = [s["inundated_area_ha"] for s in stages]
vols = [s["storage_volume_mcm"] for s in stages]
# Check monotonic increase
assert all(x <= y for x, y in zip(areas, areas[1:]))
assert all(x <= y for x, y in zip(vols, vols[1:]))
assert stage_data["warning_level_m"] == 107.0
assert stage_data["danger_level_m"] == 108.0
print("4. Dynamic gauge-stage rating curves monotonicity and CWC thresholds passed")

# 5. Network Evacuation Routing Assertions
evac_data = json.loads(Path("exposure/network_evacuation_severance.json").read_text())
assert evac_data["total_nodes"] > 100
assert evac_data["total_edges"] > 100
unreachable = [row["gauge_stage_m"] for row in evac_data["evacuation_simulation"] if not row["is_reachable"]]
expected = unreachable[0] if evac_data["baseline_evac_distance_km"] and unreachable else None
assert evac_data["first_blocked_test_stage_m"] == expected
if expected == evac_data["evacuation_simulation"][0]["gauge_stage_m"]:
    expected = None
assert evac_data["critical_severance_stage_m"] == expected

from network_evacuation_routing import shortest_road_route
import networkx as nx

# Closing a short parallel edge should choose the longer edge before losing connectivity.
fixture = nx.MultiGraph()
fixture.add_edge("village", "junction", key="short", weight=10, edge_id=1)
fixture.add_edge("village", "junction", key="long", weight=14, edge_id=2)
fixture.add_edge("junction", "checkpoint", weight=5, edge_id=3)
assert [edge["edge_id"] for edge in shortest_road_route(fixture, "village", "checkpoint")] == [1, 3]
fixture.remove_edge("village", "junction", key="short")
assert [edge["edge_id"] for edge in shortest_road_route(fixture, "village", "checkpoint")] == [2, 3]
fixture.remove_edge("village", "junction", key="long")
assert shortest_road_route(fixture, "village", "checkpoint") is None

road_edges = {edge["edge_id"]: edge for edge in evac_data["edges"]}
baseline_features = evac_data["baseline_route"]["features"]
assert bool(baseline_features) == (evac_data["baseline_evac_distance_km"] is not None)
assert abs(sum(road_edges[f["properties"]["edge_id"]]["length_m"] for f in baseline_features) -
           (evac_data["baseline_evac_distance_km"] or 0) * 1000) < 6
for stage in evac_data["evacuation_simulation"]:
    assert (stage["route"] is not None) == stage["is_reachable"]
    if stage["route"] is not None:
        for feature in stage["route"]["features"]:
            threshold = road_edges[feature["properties"]["edge_id"]]["h_crit_gauge_m"]
            assert threshold > stage["gauge_stage_m"]
print("5. Network evacuation graph topological routing and early severance passed")

# 6. Web GIS probe grids and authoritative road integrity
kalpi_roads = gpd.read_file("regional/kalpi_roads.shp")
assert len(kalpi_roads) >= 100
assert kalpi_roads.crs.to_epsg() == 32644
k_probe = json.loads(Path("regional/kalpi_probe_grid.json").read_text())
assert k_probe["rows"] > 50 and k_probe["cols"] > 50
for reach, folder, prefix in [("agra", Path("pilot-data"), "agra-pilot"), ("kalpi", r, "kalpi")]:
    probe = json.loads((folder / f"{reach}_probe_grid.json").read_text())
    assert (probe["water_22"] is None) == (reach == "agra")
    dem = gdal.Open(str(folder / f"{prefix}-elevation.tif"))
    height = dem.ReadAsArray().astype(float)
    height[height == dem.GetRasterBand(1).GetNoDataValue()] = np.nan
    distance = gdal.Open(str(folder / f"{prefix}-river-distance-metres.tif")).ReadAsArray()
    reference = np.nanmedian(height[(distance >= 0) & (distance <= 100)])
    assert abs(probe["river_median_elev"] - reference) <= 0.051
assert Path("frontend/public/data/manifest.json").exists()
print("6. Authoritative OSM roads, spatial probe grids, and publication Web GIS verified")



# Each gauge feature must precede its own satellite pass in local time.
from datetime import datetime, timedelta, timezone
stations = {"pilot-data": "001-LYDAGRA", "regional": "006-LYDAGR"}
expected_scenes = {scene.stem: station for folder, station in stations.items()
                   for scene in Path(folder).glob("S1A*.zip")}
matches = json.loads((r / "gauge-scene-matches.json").read_text())["matches"]
assert len(matches) == len(expected_scenes)
assert {m["scene"]: m["station"] for m in matches} == expected_scenes
for m in matches:
    start = datetime.strptime(m["scene"].split("_")[4], "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)
    local = datetime.fromisoformat(m["pass_ist"])
    assert local == start and local.utcoffset() == timedelta(hours=5, minutes=30)
    assert m["observation_day"] == str(local.date() - timedelta(days=1))
    lag = local - datetime.fromisoformat(m["observed_at_ist"])
    assert timedelta(0) <= lag <= timedelta(hours=1) and 0 < m["level_m"] < 200
    assert m["observations"] > 0 and np.isfinite(m["previous_day_mean_m"])
print("Gauge observations match every scene, station and preceding local day.")

comparison = json.loads((r / "event-held-out-gauge-comparison.json").read_text())
assert set(comparison) == {"agra_2023", "kalpi_2023", "kalpi_2022", "agra_2024"}
for event, result in comparison.items():
    assert set(result["training_events"]) == set(comparison) - {event, "agra_2024"}
    assert 0 < result["positive_cells"] < result["test_cells"]
    for model in ("terrain", "terrain_and_gauge"):
        assert all(0 <= result[model][metric] <= 1 for metric in ("average_precision", "roc_auc"))
        if event == "agra_2024":
            counts = result[model]["screen_at_half"]
            assert counts["hits"] + counts["missed"] == result["positive_cells"]
            assert sum(counts[k] for k in ("hits", "false_alarms", "missed", "correct_negatives")) == result["test_cells"]
assert comparison["kalpi_2022"]["test_cells"] == json.loads((r / "event-2022/evaluation.json").read_text())["cells"]
print("Paired models use complete held-out events and valid scores.")

for event, result in comparison.items():
    assert "rules_comparison" in result
    rules = result["rules_comparison"]
    for rname in ("terrain_rf_05", "pure_river_level_rule", "pure_river_level_margin_1m", "gated_terrain_rule", "gated_terrain_margin_1m"):
        assert rname in rules
        rc = rules[rname]
        assert rc["hits"] + rc["missed"] == result["positive_cells"]
        assert rc["hits"] + rc["false_alarms"] + rc["missed"] + rc["correct_negatives"] == result["test_cells"]
        assert 0 <= rc["recall"] <= 1 and 0 <= rc["precision"] <= 1
print("Physical and gated river-level rules verified across all four events.")

opt_file = r / "optical_corroboration_and_candidate_events.json"
assert opt_file.exists()
opt_data = json.loads(opt_file.read_text())
optical = opt_data["optical_comparison"]
radar_grid = gdal.Open("pilot-data/event-2024/agra-possible-new-water.tif").ReadAsArray()
assert optical["radar_positive"] == int((radar_grid == 1).sum())
assert optical["radar_positive"] >= comparison["agra_2024"]["positive_cells"]
assert 0 <= optical["optical_new_water"] <= optical["clear_both"] <= optical["radar_positive"]
catalog = opt_data["sentinel1_candidates"]
assert catalog["relative_orbit"] == 63 and catalog["catalog_matches"]
assert all(c["relative_orbit"] == 63 and c["scene"] in c["url"] for c in catalog["catalog_matches"])

from compare_gauge_models import _area_limited_recall
scores = np.array([0.99, 0.88, 0.88, 0.01])
truth = np.array([0, 1, 0, 1])
fixture = _area_limited_recall(scores, truth, [0, 1, 2, 3, 4], 1)
assert [row["flagged_cells"] for row in fixture] == [0, 1, 1, 3, 4]
for row in fixture:
    chosen = scores >= row["threshold"] if row["threshold"] is not None else np.zeros(4, dtype=bool)
    assert chosen.sum() == row["flagged_cells"] and truth[chosen].sum() == row["hits"]
for name, result in comparison.items():
    path = "pilot-data/agra-pilot-elevation.tif" if name.startswith("agra") else "regional/kalpi-elevation.tif"
    gt = gdal.Open(path).GetGeoTransform()
    area = abs(gt[1] * gt[5]) / 1e6
    assert np.isclose(result["cell_area_km2"], area)
    for rule in result["rules_comparison"].values():
        assert np.isclose(rule["flagged_km2"], rule["flagged_cells"] * area, atol=0.00005)
    for model in ("terrain", "terrain_and_gauge"):
        for row in result[model]["area_limited_recall"]:
            assert np.isclose(row["flagged_km2"], row["flagged_cells"] * area)
            assert row["flagged_km2"] <= row["area_limit_km2"]
print("Raster areas, tied scores, area budgets, optical counts and radar catalog verified.")

# Reconstruct the 2024 reference labels directly from the two aligned radar images.
event_dir = Path("pilot-data/event-2024")
grid = gdal.Open("pilot-data/agra-pilot-elevation.tif")
pair = []
for date in ("20240701", "20240713"):
    ds = gdal.Open(str(event_dir / f"agra-{date}-radar-db.tif"))
    assert ds.GetGeoTransform() == grid.GetGeoTransform()
    assert ds.GetSpatialRef().IsSame(grid.GetSpatialRef())
    pair.append(ds.ReadAsArray())
before, after = pair
valid = (before != -9999) & (after != -9999)
expected_mask = np.where(valid, (before >= -17) & (after < -17) & (after < before - 3), 255)
actual_mask = gdal.Open(str(event_dir / "agra-possible-new-water.tif")).ReadAsArray()
assert np.array_equal(actual_mask, expected_mask)
print("2024 Agra labels independently recovered from both aligned radar scenes.")

# 12. Geographic transfer, reach terrain inputs, five-reach inventory and AHP susceptibility verification
inv_data = json.loads(Path("regional/july-2023-reach-inventory.json").read_text())
assert inv_data["episode"] == "July 2023"
reach_entries = {r["reach"]: r for r in inv_data["reaches"]}
assert set(reach_entries) == {"agra", "bateshwar", "etawah", "auraiya", "kalpi"}
for name, entry in reach_entries.items():
    mpath = Path(entry["map_path"])
    assert mpath.exists()
    ds = gdal.Open(str(mpath))
    arr = ds.ReadAsArray()
    assert entry["valid_cells"] == int(np.isin(arr, [0, 1]).sum())
    assert entry["possible_new_water_cells"] == int((arr == 1).sum())
    assert entry["valid_cells"] + entry["missing_cells"] == arr.size
    assert entry["gauge_rise_m"] is not None and np.isfinite(entry["gauge_rise_m"])

cross_data = json.loads(Path("regional/cross_reach_transfer_comparison.json").read_text())
assert set(cross_data["reaches"]) == {"etawah", "bateshwar", "auraiya"}
for name in ("etawah", "bateshwar", "auraiya"):
    folder = Path("reaches") / name
    t_data = json.loads((folder / "terrain-transfer.json").read_text())
    assert t_data["cells"] == reach_entries[name]["valid_cells"]
    assert t_data["radar_positive"] == reach_entries[name]["possible_new_water_cells"]
    rf = t_data["terrain_forest"]
    nr = t_data["nearest_river"]
    assert 0 <= rf["roc_auc"] <= 1
    rf5 = next(b for b in rf["area_budgets"] if b["area_limit_km2"] == 5)
    nr5 = next(b for b in nr["area_budgets"] if b["area_limit_km2"] == 5)
    for key, row in [("terrain_forest", rf5), ("nearest_river", nr5)]:
        assert cross_data["reaches"][name][key]["5km2_budget"]["hits"] == row["hits"]
    for row in rf["area_budgets"] + nr["area_budgets"]:
        assert row["hits"] + row["missed"] == t_data["radar_positive"]
        assert row["flagged_km2"] <= row["area_limit_km2"]

    # Terrain inputs and river coverage
    elev_ds = gdal.Open(str(folder / f"{name}-elevation.tif"))
    dist_ds = gdal.Open(str(folder / f"{name}-river-distance-metres.tif"))
    slope_ds = gdal.Open(str(folder / f"{name}-slope-degrees.tif"))
    assert dist_ds.GetGeoTransform() == elev_ds.GetGeoTransform()
    assert slope_ds.GetGeoTransform() == elev_ds.GetGeoTransform()
    dist_arr = dist_ds.ReadAsArray()
    assert np.isfinite(dist_arr).all() and dist_arr.min() <= 30

    # AHP susceptibility checks
    ahp_file = Path("susceptibility") / name / "results.json"
    assert ahp_file.exists()
    ahp_res = json.loads(ahp_file.read_text())
    assert ahp_res["consistency_ratio"] < 0.10
    assert sum(ahp_res["cells_by_tier"]) == ahp_res["valid_cells"] == t_data["cells"]
    assert ahp_res["radar_positive"] == t_data["radar_positive"]
    score = gdal.Open(str(ahp_file.parent / "ahp-score.tif")).ReadAsArray()
    labels = gdal.Open(str(folder / f"{name}-possible-new-water.tif")).ReadAsArray()
    keep = (score != -9999) & np.isin(labels, [0, 1])
    assert np.isclose(roc_auc_score(labels[keep], score[keep]), ahp_res["pooled_radar_auc"]["AHP"], atol=1e-6)

print("12. Five-reach inventory, reach terrain transfers and AHP susceptibility verified.")


from test_fresh_episodes import main as verify_fresh_episodes
verify_fresh_episodes()

from test_new_reach import main as verify_new_reach
verify_new_reach()

from test_optical_corroboration import main as verify_optical_corroboration
verify_optical_corroboration()



from build_kalpi_response import OUTPUT as response_path, build_response
assert json.loads(response_path.read_text(encoding="utf-8")) == json.loads(json.dumps(build_response()))
print("Kalpi response exercise reproduces from the archived radar and road layers.")

from build_response_queues import OUTPUT as queue_path, build_queues

queue_pairs = set()
for queue in build_queues():
    pair = (queue["reach"], queue["event"])
    file = queue_path / f"{pair[0]}-{pair[1]}.json"
    assert json.loads(file.read_text(encoding="utf-8")) == json.loads(json.dumps(queue))
    assert len({site["id"] for site in queue["sites"]}) == len(queue["sites"])
    network = queue["access_network"]
    assert all(0 <= edge["a"] < len(network["nodes"]) and 0 <= edge["b"] < len(network["nodes"])
               and edge["metres"] > 0 for edge in network["edges"])
    assert all(0 <= edge_id < len(network["edges"]) for edge_id in network["radar_overlap"])
    for site in queue["sites"]:
        assert 0 <= site["radar_cells"] <= site["observed_cells"] <= site["survey_cells"]
        exposed = site["residents_exposed"]
        if exposed is not None:
            assert 0 <= exposed <= site["residents_in_search"]
            assert site["observed_cells"] == site["survey_cells"]
        if site["repeat_cells"] is not None:
            assert 2 * site["repeat_cells"] <= sum(event["detections"] for event in site["historical_checks"])
    queue_pairs.add(pair)
assert len(queue_pairs) == 12 and len({reach for reach, _ in queue_pairs}) == 6
print("Settlement queues reproduced for six reaches and all twelve archived reach-events.")
