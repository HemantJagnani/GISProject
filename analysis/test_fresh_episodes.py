"""Automated test suite for fresh flood episode evaluations across Lower Yamuna reaches."""
import json
from pathlib import Path
import numpy as np
from osgeo import gdal

ROOT = Path(__file__).resolve().parents[1]


def test_grid_alignment():
    print("Testing grid alignment and metadata across fresh events...")
    checks = [
        ("auraiya", "event-2022", "reaches/auraiya"),
        ("bateshwar", "event-2024", "reaches/bateshwar"),
        ("bateshwar", "event-2022", "reaches/bateshwar")
    ]
    for reach, ev, rdir in checks:
        elev_ds = gdal.Open(str(ROOT / rdir / f"{reach}-elevation.tif"))
        prob_ds = gdal.Open(str(ROOT / rdir / f"{reach}-terrain-rf-prob.tif"))
        mask_ds = gdal.Open(str(ROOT / rdir / ev / f"{reach}-possible-new-water.tif"))

        # Exact GeoTransform match
        assert elev_ds.GetGeoTransform() == prob_ds.GetGeoTransform() == mask_ds.GetGeoTransform()
        # Spatial Reference match
        assert elev_ds.GetSpatialRef().IsSame(mask_ds.GetSpatialRef())
        # Dimensions match
        assert (elev_ds.RasterXSize, elev_ds.RasterYSize) == (mask_ds.RasterXSize, mask_ds.RasterYSize)
        # Pixel area
        gt = elev_ds.GetGeoTransform()
        cell_area = abs(gt[1] * gt[5]) / 1e6
        assert np.isclose(cell_area, 0.0009)


def test_training_test_separation():
    print("Testing training/test separation...")
    manifest = json.loads((ROOT / "regional/fresh_episode_experiment_manifest.json").read_text())
    train_info = manifest["training_event"]
    assert train_info["reach"] == "agra"
    assert train_info["episode"] == "July 2023"

    for cand_key, cand in manifest["candidate_fresh_events"].items():
        # Fresh test events must not be Agra July 2023
        assert (cand["reach"], cand["episode"]) != ("agra", "July 2023")
        # Check that test directories do not overwrite July 2023 files
        assert "event-" in cand["destination_directory"]


def test_disagreement_sums_and_budgets():
    print("Testing area limits, tied scores, and 4-way disagreement decomposition...")
    results = json.loads((ROOT / "regional/fresh_episode_evaluation_results.json").read_text())

    for key, ev in results.items():
        total_pos = ev["radar_positive_cells"]
        total_valid = ev["valid_cells"]
        assert ev["radar_positive_cells"] + ev["radar_negative_cells"] == total_valid

        # Area budgets
        for mname in ("terrain_forest", "nearest_river"):
            budgets = ev["area_budgets"][mname]
            for row in budgets:
                assert row["flagged_km2"] <= row["area_limit_km2"]
                assert row["hits"] + row["missed"] == total_pos
                if total_pos > 0:
                    assert 0.0 <= row["recall"] <= 1.0
                    assert 0.0 <= row["precision"] <= 1.0

        # Disagreement breakdown at 5 km2
        bk = ev["five_km2_disagreement_breakdown"]
        assert bk["budget_limit_km2"] == 5
        assert bk["both_found"] + bk["only_terrain_found"] + bk["only_river_distance_found"] + bk["both_missed"] == total_pos
        assert bk["sum_check"] == total_pos
        assert bk["both_found"] + bk["only_terrain_found"] == bk["terrain_forest_hits"]
        assert bk["both_found"] + bk["only_river_distance_found"] == bk["nearest_river_hits"]


def test_zero_positive_handling():
    print("Testing zero-positive and single-class edge cases...")
    from compare_gauge_models import _area_limited_recall
    # Synthetic scores and labels with zero positives
    scores = np.array([0.9, 0.8, 0.7, 0.6, 0.5])
    y_zero = np.zeros(5, dtype=int)
    area = 0.0009

    tied = np.array([3., 2., 2., 1.])
    rows = _area_limited_recall(tied, np.ones(4), [0.5, 2, 3], 1)
    assert [row["flagged_cells"] for row in rows] == [0, 1, 3]
    assert [row["threshold"] for row in rows] == [None, 3, 2]
    budgets = _area_limited_recall(scores, y_zero, [1, 2, 5], area)
    for row in budgets:
        assert row["hits"] == 0
        assert row["recall"] == 0.0
        # Tied scores / budgeting still works
        assert row["flagged_km2"] <= row["area_limit_km2"]


def test_july_2023_reproduction():
    print("Testing July 2023 baseline reproduction...")
    manifest = json.loads((ROOT / "regional/fresh_episode_experiment_manifest.json").read_text())
    base = manifest["reproduced_july_2023_baseline"]
    assert base["etawah"]["5km2_budget_terrain_rf_hits"] == 3256
    assert base["etawah"]["5km2_budget_nearest_river_hits"] == 1416
    assert base["bateshwar"]["5km2_budget_terrain_rf_hits"] == 3767
    assert base["bateshwar"]["5km2_budget_nearest_river_hits"] == 802
    assert base["auraiya"]["5km2_budget_terrain_rf_hits"] == 815
    assert base["auraiya"]["5km2_budget_nearest_river_hits"] == 346


def test_saved_events():
    from process_fresh_events import evaluate_predictions
    from compare_gauge_models import cell_area_km2

    regional = ROOT / "regional"
    manifest = json.loads((regional / "fresh_episode_experiment_manifest.json").read_text())
    summary = json.loads((regional / "fresh_episode_evaluation_results.json").read_text())
    optical = json.loads((regional / "fresh_episode_optical_disagreement.json").read_text())
    assert len(summary) == len(optical) == len(manifest["candidate_fresh_events"]) == 3
    for event in manifest["candidate_fresh_events"].values():
        folder = ROOT / event["destination_directory"]
        name = event["reach"]
        path = folder / f"{name}-possible-new-water.tif"
        reference = gdal.Open(str(path))
        images = []
        for scene in event["scenes"]:
            day = scene.split("_")[4][:8]
            ds = gdal.Open(str(folder / f"{name}-{day}-radar-db.tif"))
            assert ds.GetGeoTransform() == reference.GetGeoTransform()
            assert ds.GetSpatialRef().IsSame(reference.GetSpatialRef())
            band = ds.GetRasterBand(1)
            arr = band.ReadAsArray()
            arr[arr == band.GetNoDataValue()] = np.nan
            images.append(arr)
        before, after = images
        expected = np.where(np.isfinite(before) & np.isfinite(after),
                            (before >= -17) & (after < -17) & (after < before - 3), 255)
        assert np.array_equal(expected, reference.ReadAsArray())
        result = evaluate_predictions(name, event["episode"], folder, cell_area_km2(path))
        key = name + "_" + event["episode"].lower().replace(" ", "_")
        assert result == summary[key] == json.loads((folder / "evaluation.json").read_text())
        gauge = json.loads((folder / "gauge-matches.json").read_text())
        assert gauge["station"] == event["station_code"]
        for match, period in zip(gauge["matches"], ("before", "during"), strict=True):
            archived = event["gauge_observations"][period]
            assert match["level_m"] == archived["level_m"]
            assert match["observed_ist"] == archived["observed_timestamp_ist"]
            assert match["pass_ist"] == archived["pass_timestamp_ist"]
        check = optical[name + "_" + event["episode"].split()[-1]]
        breakdown = result["five_km2_disagreement_breakdown"]
        for group in ("only_terrain_found", "only_river_distance_found"):
            assert breakdown[group] == check[group]["cells"]
            assert check[group]["cells"] == check[group]["clear_both"] + check[group]["unresolved"]


def main():
    test_saved_events()
    test_grid_alignment()
    test_training_test_separation()
    test_disagreement_sums_and_budgets()
    test_zero_positive_handling()
    test_july_2023_reproduction()
    print("\nALL FRESH EPISODE AUTOMATED TESTS PASSED.")


if __name__ == "__main__":
    main()
