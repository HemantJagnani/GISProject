"""Automated verification suite and edge-case tests for the new reach (Hamirpur) and tributary investigations."""
import hashlib
import json
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
import numpy as np
from osgeo import gdal, osr
import shapely
from sklearn.metrics import roc_auc_score, average_precision_score

from compare_gauge_models import _area_limited_recall, cell_area_km2
from freeze_reach_predictions import get_sha256
from train_advanced_ml_and_benchmark import read

ROOT = Path(__file__).resolve().parents[1]


def test_hamirpur_spatial_and_grid_integrity():
    print("1. Testing Hamirpur spatial alignment, bounds separation, and grid integrity...")
    reach_dir = ROOT / "reaches/hamirpur"
    elev_ds = gdal.Open(str(reach_dir / "hamirpur-elevation.tif"))
    rf_ds = gdal.Open(str(reach_dir / "hamirpur-terrain-rf-prob.tif"))
    rank_ds = gdal.Open(str(reach_dir / "hamirpur-river-distance-rank.tif"))
    either_rank_ds = gdal.Open(str(reach_dir / "hamirpur-either-river-distance-rank.tif"))
    mask_ds = gdal.Open(str(reach_dir / "hamirpur-possible-new-water.tif"))

    # Dimension match
    assert (elev_ds.RasterXSize, elev_ds.RasterYSize) == (rf_ds.RasterXSize, rf_ds.RasterYSize) == (mask_ds.RasterXSize, mask_ds.RasterYSize) == (rank_ds.RasterXSize, rank_ds.RasterYSize) == (either_rank_ds.RasterXSize, either_rank_ds.RasterYSize)
    # GeoTransform match
    assert elev_ds.GetGeoTransform() == rf_ds.GetGeoTransform() == rank_ds.GetGeoTransform() == mask_ds.GetGeoTransform() == either_rank_ds.GetGeoTransform()
    # Spatial reference match
    assert elev_ds.GetSpatialRef().IsSame(mask_ds.GetSpatialRef())
    assert elev_ds.GetSpatialRef().GetAuthorityCode(None) == "32644"

    # Cell area
    gt = elev_ds.GetGeoTransform()
    area = abs(gt[1] * gt[5]) / 1e6
    assert np.isclose(area, 0.0009)

    # Check bounds separation with other reaches
    cfg = json.loads((reach_dir / "config.json").read_text())
    from build_hamirpur_terrain_and_freeze import verify_study_window
    verify_study_window(cfg)
    print("   Spatial alignment, cell resolution, and reach boundary separation passed.")


def test_hamirpur_mask_cell_for_cell_reproduction():
    print("2. Testing cell-for-cell independent reconstruction of Hamirpur radar water mask...")
    reach_dir = ROOT / "reaches/hamirpur"
    before_ds = gdal.Open(str(reach_dir / "hamirpur-20220809-radar-db.tif"))
    after_ds = gdal.Open(str(reach_dir / "hamirpur-20220821-radar-db.tif"))
    actual_mask = gdal.Open(str(reach_dir / "hamirpur-possible-new-water.tif")).ReadAsArray()

    before = before_ds.ReadAsArray()
    after = after_ds.ReadAsArray()

    valid = (before != -9999) & (after != -9999)
    # Fixed screening rule: before >= -17 dB, after < -17 dB, drop > 3 dB
    expected_mask = np.where(valid, (before >= -17.0) & (after < -17.0) & (after < before - 3.0), 255).astype(np.uint8)

    assert np.array_equal(actual_mask, expected_mask), "Actual mask must match independent reconstruction cell-for-cell"
    print("   Independent radar mask cell-for-cell reconstruction passed.")


def test_hamirpur_frozen_checksums_and_leakage_prevention():
    print("3. Testing frozen prediction checksums against experiment manifests...")
    reach_dir = ROOT / "reaches/hamirpur"
    rf_file = reach_dir / "hamirpur-terrain-rf-prob.tif"
    rank_file = reach_dir / "hamirpur-river-distance-rank.tif"
    either_rank_file = reach_dir / "hamirpur-either-river-distance-rank.tif"

    # Check August 2022 manifest
    manifest_22 = json.loads((ROOT / "regional/hamirpur_experiment_manifest.json").read_text())
    assert get_sha256(rf_file) == manifest_22["frozen_predictions"]["rf_probability_sha256"]
    assert get_sha256(rank_file) == manifest_22["frozen_predictions"]["river_distance_rank_sha256"]

    # Check July 2023 manifest
    manifest_23 = json.loads((ROOT / "regional/hamirpur_july_2023_manifest.json").read_text())
    assert get_sha256(rf_file) == manifest_23["frozen_predictions"]["rf_probability_sha256"]
    assert get_sha256(rank_file) == manifest_23["frozen_predictions"]["river_distance_rank_sha256"]
    assert get_sha256(either_rank_file) == manifest_23["frozen_predictions"]["either_river_distance_rank_sha256"]
    print("   Frozen score raster SHA-256 verification passed for all manifests.")


def test_hamirpur_recomputing_hits_and_4way_decomposition():
    print("4. Testing independent recomputation of 5 km² hits and 4-way disagreement breakdown...")
    reach_dir = ROOT / "reaches/hamirpur"
    eval_data = json.loads((reach_dir / "evaluation.json").read_text())

    rf_scores_grid = gdal.Open(str(reach_dir / "hamirpur-terrain-rf-prob.tif")).ReadAsArray()
    rank_grid = gdal.Open(str(reach_dir / "hamirpur-river-distance-rank.tif")).ReadAsArray()
    labels = gdal.Open(str(reach_dir / "hamirpur-possible-new-water.tif")).ReadAsArray()

    valid = np.isin(labels, [0, 1]) & np.isfinite(rf_scores_grid) & (rf_scores_grid != -9999) & np.isfinite(rank_grid) & (rank_grid != -9999)
    truth = labels[valid].astype(int)
    rf_scores = rf_scores_grid[valid]
    nr_scores = rank_grid[valid]
    pos_count = int(truth.sum())

    area = cell_area_km2(reach_dir / "hamirpur-possible-new-water.tif")
    rf_5km = _area_limited_recall(rf_scores, truth, [5], area)[0]
    nr_5km = _area_limited_recall(nr_scores, truth, [5], area)[0]

    assert rf_5km["hits"] == eval_data["five_km2_disagreement_breakdown"]["terrain_forest_hits"] == 46
    assert nr_5km["hits"] == eval_data["five_km2_disagreement_breakdown"]["nearest_river_hits"] == 18

    # 4-way breakdown
    rf_sel = rf_scores >= rf_5km["threshold"]
    nr_sel = nr_scores >= nr_5km["threshold"]
    truth_pos = (truth == 1)

    both_found = int((rf_sel & nr_sel & truth_pos).sum())
    only_terrain = int((rf_sel & (~nr_sel) & truth_pos).sum())
    only_distance = int(((~rf_sel) & nr_sel & truth_pos).sum())
    both_missed = int(((~rf_sel) & (~nr_sel) & truth_pos).sum())

    bd = eval_data["five_km2_disagreement_breakdown"]
    assert bd["both_found"] == both_found == 7
    assert bd["only_terrain_found"] == only_terrain == 39
    assert bd["only_river_distance_found"] == only_distance == 11
    assert bd["both_missed"] == both_missed == 3212
    assert both_found + only_terrain + only_distance + both_missed == pos_count == 3269
    assert both_found + only_terrain == rf_5km["hits"]
    assert both_found + only_distance == nr_5km["hits"]
    print(f"   Recomputed hits: Terrain RF={rf_5km['hits']}, Nearest River={nr_5km['hits']}.")


def test_either_river_distance_inequality():
    print("5. Testing either-river distance inequality min(d_Y, d_B) <= d_Y everywhere...")
    reach_dir = ROOT / "reaches/hamirpur"
    yamuna_dist_ds = gdal.Open(str(reach_dir / "hamirpur-river-distance-metres.tif"))
    either_dist_ds = gdal.Open(str(reach_dir / "hamirpur-either-river-distance-metres.tif"))

    d_yamuna = yamuna_dist_ds.ReadAsArray()
    d_either = either_dist_ds.ReadAsArray()

    valid = (d_yamuna != -9999) & (d_either != -9999)
    assert np.all(d_either[valid] <= d_yamuna[valid] + 1e-4), "min(d_Y, d_B) must be <= d_Y everywhere"

    # Spot checks at representative points
    gt = yamuna_dist_ds.GetGeoTransform()
    srs = yamuna_dist_ds.GetSpatialRef()
    wgs = osr.SpatialReference()
    wgs.ImportFromEPSG(4326)
    wgs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    tr = osr.CoordinateTransformation(wgs, srs)

    def get_val_at_lonlat(arr, lon, lat):
        px, py = tr.TransformPoint(lon, lat)[:2]
        col = int((px - gt[0]) / gt[1])
        row = int((py - gt[3]) / gt[5])
        return arr[row, col]

    # 1. Point on Yamuna upstream: (80.1033683, 25.9913724)
    val_y_yamuna = get_val_at_lonlat(d_yamuna, 80.1033683, 25.9913724)
    val_e_yamuna = get_val_at_lonlat(d_either, 80.1033683, 25.9913724)
    assert val_y_yamuna < 30.0 and val_e_yamuna < 30.0

    # 2. Point on Betwa upstream: (80.0965547, 25.9364732)
    val_y_betwa = get_val_at_lonlat(d_yamuna, 80.0965547, 25.9364732)
    val_e_betwa = get_val_at_lonlat(d_either, 80.0965547, 25.9364732)
    assert val_e_betwa < 30.0
    assert val_y_betwa > val_e_betwa + 5000.0, "Near Betwa, Yamuna distance should be several kilometers larger"

    # 3. Confluence vertex: (80.2148938, 25.9198192)
    val_y_conf = get_val_at_lonlat(d_yamuna, 80.2148938, 25.9198192)
    val_e_conf = get_val_at_lonlat(d_either, 80.2148938, 25.9198192)
    assert val_y_conf < 10.0 and val_e_conf < 10.0
    print("   Distance inequality verified across the entire raster and at representative geometry points.")


def test_gain_loss_math_august_2022():
    print("6. Testing gain/loss decomposition for August 2022 (Nearest Either vs Nearest Yamuna)...")
    reach_dir = ROOT / "reaches/hamirpur"
    comp = json.loads((reach_dir / "either_river_comparison_2022.json").read_text())
    gl = comp["five_km2_gain_loss_vs_yamuna"]

    labels = gdal.Open(str(reach_dir / "hamirpur-possible-new-water.tif")).ReadAsArray()
    ny_scores_grid = gdal.Open(str(reach_dir / "hamirpur-river-distance-rank.tif")).ReadAsArray()
    ne_scores_grid = gdal.Open(str(reach_dir / "hamirpur-either-river-distance-rank.tif")).ReadAsArray()

    valid = np.isin(labels, [0, 1]) & (ny_scores_grid != -9999) & (ne_scores_grid != -9999)
    truth = labels[valid].astype(int)
    pos_count = int(truth.sum())
    ny_scores = ny_scores_grid[valid]
    ne_scores = ne_scores_grid[valid]

    cell_area = cell_area_km2(reach_dir / "hamirpur-possible-new-water.tif")
    ny_5km = _area_limited_recall(ny_scores, truth, [5], cell_area)[0]
    ne_5km = _area_limited_recall(ne_scores, truth, [5], cell_area)[0]

    ny_sel = ny_scores >= ny_5km["threshold"]
    ne_sel = ne_scores >= ne_5km["threshold"]
    truth_pos = (truth == 1)

    gained = int((ne_sel & (~ny_sel) & truth_pos).sum())
    lost = int(((~ne_sel) & ny_sel & truth_pos).sum())
    both = int((ne_sel & ny_sel & truth_pos).sum())
    neither = int(((~ne_sel) & (~ny_sel) & truth_pos).sum())

    assert gained == gl["gained_detections"] == 29
    assert lost == gl["lost_detections"] == 8
    assert both == gl["both_found"] == 10
    assert neither == gl["neither_found"] == 3222
    assert gained - lost == gl["net_gain"] == ne_5km["hits"] - ny_5km["hits"] == 21
    assert gained + lost + both + neither == pos_count == 3269
    print(f"   August 2022 gain/loss math verified: gained={gained}, lost={lost}, net={gained-lost}, total={pos_count}.")


def test_gain_loss_math_july_2023():
    print("7. Testing gain/loss decomposition for July 2023 (Nearest Either vs Nearest Yamuna)...")
    event_dir = ROOT / "reaches/hamirpur/event-2023"
    eval_data = json.loads((event_dir / "evaluation.json").read_text())
    gl = eval_data["five_km2_gain_loss_vs_yamuna"]

    labels = gdal.Open(str(event_dir / "hamirpur-possible-new-water.tif")).ReadAsArray()
    ny_scores_grid = gdal.Open(str(ROOT / "reaches/hamirpur/hamirpur-river-distance-rank.tif")).ReadAsArray()
    ne_scores_grid = gdal.Open(str(ROOT / "reaches/hamirpur/hamirpur-either-river-distance-rank.tif")).ReadAsArray()

    valid = np.isin(labels, [0, 1]) & (ny_scores_grid != -9999) & (ne_scores_grid != -9999)
    truth = labels[valid].astype(int)
    pos_count = int(truth.sum())
    ny_scores = ny_scores_grid[valid]
    ne_scores = ne_scores_grid[valid]

    cell_area = cell_area_km2(event_dir / "hamirpur-possible-new-water.tif")
    ny_5km = _area_limited_recall(ny_scores, truth, [5], cell_area)[0]
    ne_5km = _area_limited_recall(ne_scores, truth, [5], cell_area)[0]

    ny_sel = ny_scores >= ny_5km["threshold"]
    ne_sel = ne_scores >= ne_5km["threshold"]
    truth_pos = (truth == 1)

    gained = int((ne_sel & (~ny_sel) & truth_pos).sum())
    lost = int(((~ne_sel) & ny_sel & truth_pos).sum())
    both = int((ne_sel & ny_sel & truth_pos).sum())
    neither = int(((~ne_sel) & (~ny_sel) & truth_pos).sum())

    assert gained == gl["gained_detections"] == 209
    assert lost == gl["lost_detections"] == 80
    assert both == gl["both_found"] == 31
    assert neither == gl["neither_found"] == 717
    assert gained - lost == gl["net_gain"] == ne_5km["hits"] - ny_5km["hits"] == 129
    assert gained + lost + both + neither == pos_count == 1037
    print(f"   July 2023 gain/loss math verified: gained={gained}, lost={lost}, net={gained-lost}, total={pos_count}.")


def test_edge_case_shifted_grid():
    print("8. Testing edge case: shifted or misaligned raster grid...")
    reach_dir = ROOT / "reaches/hamirpur"
    ref_ds = gdal.Open(str(reach_dir / "hamirpur-elevation.tif"))

    with TemporaryDirectory() as temp_dir:
        shifted_path = Path(temp_dir) / "shifted.tif"
        gt = list(ref_ds.GetGeoTransform())
        gt[0] += 30.0  # Shift X origin

        driver = gdal.GetDriverByName("GTiff")
        out_ds = driver.Create(str(shifted_path), ref_ds.RasterXSize, ref_ds.RasterYSize, 1, gdal.GDT_Float32)
        out_ds.SetGeoTransform(gt)
        out_ds.SetProjection(ref_ds.GetProjection())
        out_ds.GetRasterBand(1).WriteArray(ref_ds.ReadAsArray())
        out_ds = None

        from process_fresh_events import frozen_grids
        entry = json.loads((ROOT / "regional/hamirpur_experiment_manifest.json").read_text())["frozen_predictions"]
        entry.update(river_distance_rank_raster=str(shifted_path), river_distance_rank_sha256=get_sha256(shifted_path))
        try:
            frozen_grids("hamirpur", reach_dir / "hamirpur-elevation.tif", entry)
        except ValueError as exc:
            assert "grid differs" in str(exc)
        else:
            raise AssertionError("Evaluator accepted a shifted river ranking")
    print("   Shifted grid detection correctly verified.")


def test_edge_case_altered_frozen_map():
    print("9. Testing edge case: tampered frozen score map...")
    reach_dir = ROOT / "reaches/hamirpur"
    orig_path = reach_dir / "hamirpur-terrain-rf-prob.tif"
    orig_sha = get_sha256(orig_path)

    with TemporaryDirectory() as temp_dir:
        tampered_path = Path(temp_dir) / "tampered.tif"
        ds = gdal.Open(str(orig_path))
        arr = ds.ReadAsArray()
        ds = None
        # Flip a single pixel
        arr[10, 10] = 0.12345
        driver = gdal.GetDriverByName("GTiff")
        out_ds = driver.Create(str(tampered_path), arr.shape[1], arr.shape[0], 1, gdal.GDT_Float32)
        out_ds.GetRasterBand(1).WriteArray(arr)
        out_ds = None

        from process_fresh_events import frozen_grids
        entry = json.loads((ROOT / "regional/hamirpur_experiment_manifest.json").read_text())["frozen_predictions"]
        entry["rf_probability_raster"] = str(tampered_path)
        try:
            frozen_grids("hamirpur", orig_path, entry)
        except ValueError as exc:
            assert "checksum mismatch" in str(exc)
        else:
            raise AssertionError("Evaluator accepted a modified score map")
        tampered_sha = get_sha256(tampered_path)
        assert tampered_sha != orig_sha, "Tampered raster must produce differing SHA-256"
    print("   Tampered frozen prediction detection correctly verified.")


def test_edge_case_missing_cells_and_nodata():
    print("10. Testing edge case: missing data and nodata handling...")
    from process_fresh_events import evaluate_predictions

    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        def raster(filename, values, missing):
            path = folder / filename
            ds = gdal.GetDriverByName("GTiff").Create(str(path), len(values), 1, 1, gdal.GDT_Float32)
            crs = osr.SpatialReference()
            crs.ImportFromEPSG(32644)
            ds.SetProjection(crs.ExportToWkt())
            ds.SetGeoTransform((500000, 30, 0, 3000000, 0, -30))
            ds.GetRasterBand(1).SetNoDataValue(missing)
            ds.GetRasterBand(1).WriteArray(np.array([values]))
            ds = None
            return path
        entry = {}
        for key, values in (("rf_probability", [0.8, -11, 0.7, 0.5]),
                            ("river_distance_rank", [4, 3, -11, 1])):
            path = raster(key + ".tif", values, -11)
            entry[key + "_raster"] = str(path)
            entry[key + "_sha256"] = get_sha256(path)
        for label in (0, 1):
            raster("demo-possible-new-water.tif", [label, 1, 1, 255], 255)
            result = evaluate_predictions("demo", "fixture", folder, 0.0009, entry)
            assert result["valid_cells"] == 1
            assert result["radar_positive_cells"] == label
            assert result["roc_auc"]["nearest_river"] is None
            assert result["average_precision"]["terrain_forest"] == (1.0 if label else None)
    print("   Missing data and nodata edge cases verified.")


def test_edge_case_tied_scores_at_budget_boundary():
    print("11. Testing edge case: tied scores at area budget boundary...")
    scores = np.array([0.9, 0.5, 0.5, 0.1])
    truth = np.array([1, 1, 0, 0])
    rows = _area_limited_recall(scores, truth, [1, 2, 3, 4], 1.0)

    # Budget 1 km2: threshold 0.9 -> flagged 1 cell
    assert rows[0]["flagged_cells"] == 1
    assert rows[0]["threshold"] == 0.9
    # Budget 2 km2: cannot include both 0.5s without exceeding 2 km2, so flagged remains 1 cell
    assert rows[1]["flagged_cells"] == 1
    assert rows[1]["threshold"] == 0.9
    # Budget 3 km2: can include both 0.5s -> flagged 3 cells
    assert rows[2]["flagged_cells"] == 3
    assert rows[2]["threshold"] == 0.5
    for r in rows:
        th = r["threshold"]
        sel = scores >= th if th is not None else np.zeros(4, dtype=bool)
        assert sel.sum() == r["flagged_cells"]
        assert r["flagged_km2"] <= r["area_limit_km2"]
    print("   Tied scores boundary condition correctly verified.")


def test_edge_case_zero_positives_and_small_sample():
    print("12. Testing edge case: zero-positive reach and small-sample fragility...")
    truth_zero = np.zeros(10, dtype=int)
    scores = np.linspace(0.1, 0.9, 10)
    area = 0.0009
    budgets = _area_limited_recall(scores, truth_zero, [1, 2, 5], area)
    for b in budgets:
        assert b["hits"] == 0
        assert b["recall"] == 0.0
    print("   Zero positive edge case verified.")


def test_tributary_inputs_and_groups():
    from evaluate_hamirpur_either_river import compare
    # Third score has a missing cell; equal scores cannot fit in the 5 km2 budget.
    labels = np.zeros(8)
    scores = np.ones(8)
    either = scores.copy()
    either[0] = np.nan
    result = compare(labels, scores, scores, either, scores, scores, 1, "fixture")
    assert result["usable_cells"] == 7
    assert result["roc_auc"]["nearest_either"] is None
    assert result["five_km2_gain_loss_vs_yamuna"]["flagged_cells_either"] == 0
    assert result["river_proximity_groups"]["equal"]["cells"] == 7

    folder = ROOT / "reaches/hamirpur"
    for path in (folder / "either_river_comparison_2022.json", folder / "event-2023/evaluation.json"):
        result = json.loads(path.read_text())
        groups = list(result["river_proximity_groups"].values())
        usable = result.get("usable_cells", result.get("valid_cells"))
        assert sum(g["cells"] for g in groups) == usable
        assert sum(g["positive"] for g in groups) == result["radar_positive_cells"]
        gain_loss = result["five_km2_gain_loss_vs_yamuna"]
        for field in ("gained", "lost"):
            assert sum(g[field] for g in groups) == gain_loss[field + "_detections"]
        for method, missed in (("terrain_forest", "missed_terrain"), ("nearest_yamuna", "missed_yamuna")):
            at_five = next(row for row in result["area_budgets"][method] if row["area_limit_km2"] == 5)
            assert sum(g[missed] for g in groups) == at_five["missed"]
        for rows in result["area_budgets"].values():
            for row in rows:
                assert row["expected_random_hits"] == round(row["flagged_cells"] * result["radar_positive_cells"] / usable, 2)


def main():
    test_hamirpur_spatial_and_grid_integrity()
    test_hamirpur_mask_cell_for_cell_reproduction()
    test_hamirpur_frozen_checksums_and_leakage_prevention()
    test_hamirpur_recomputing_hits_and_4way_decomposition()
    test_tributary_inputs_and_groups()
    test_either_river_distance_inequality()
    test_gain_loss_math_august_2022()
    test_gain_loss_math_july_2023()
    test_edge_case_shifted_grid()
    test_edge_case_altered_frozen_map()
    test_edge_case_missing_cells_and_nodata()
    test_edge_case_tied_scores_at_budget_boundary()
    test_edge_case_zero_positives_and_small_sample()
    from build_multi_reach_summary import collect_summary
    assert collect_summary() == json.loads((ROOT / "regional/multi_reach_transfer_summary.json").read_text())
    print("\nALL NEW REACH (HAMIRPUR) AND TRIBUTARY INVESTIGATION TESTS PASSED CLEANLY.")


if __name__ == "__main__":
    main()
