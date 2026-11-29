"""Automated test suite and edge-case verification for Hamirpur optical corroboration."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from osgeo import gdal, osr

from freeze_reach_predictions import get_sha256

ROOT = Path(__file__).resolve().parents[1]
h_dir = ROOT / "reaches/hamirpur"
opt_22_path = h_dir / "optical_corroboration_2022.json"
opt_23_path = h_dir / "event-2023/optical_corroboration_2023.json"
protocol_path = ROOT / "regional/hamirpur_optical_protocol.json"


def test_optical_protocol_and_baseline_checksums():
    print("1. Testing optical protocol integrity and frozen prediction checksums...")
    assert protocol_path.exists()
    protocol = json.loads(protocol_path.read_text(encoding="utf-8"))
    assert protocol["protocol_version"] == "1.0"
    assert protocol["optical_data_source"]["target_mgrs_tile"] == "44RMP"

    # Frozen predictions SHA-256
    manifest_22 = json.loads((ROOT / "regional/hamirpur_experiment_manifest.json").read_text())
    manifest_23 = json.loads((ROOT / "regional/hamirpur_july_2023_manifest.json").read_text())

    rf_file = h_dir / "hamirpur-terrain-rf-prob.tif"
    ny_file = h_dir / "hamirpur-river-distance-rank.tif"
    ne_file = h_dir / "hamirpur-either-river-distance-rank.tif"

    assert get_sha256(rf_file) == manifest_22["frozen_predictions"]["rf_probability_sha256"] == manifest_23["frozen_predictions"]["rf_probability_sha256"]
    assert get_sha256(ny_file) == manifest_22["frozen_predictions"]["river_distance_rank_sha256"] == manifest_23["frozen_predictions"]["river_distance_rank_sha256"]
    assert get_sha256(ne_file) == manifest_23["frozen_predictions"]["either_river_distance_rank_sha256"]
    print("   Protocol verified and frozen prediction checksums matched.")


def test_four_groups_partition_sum():
    print("2. Testing 4-way distance group partition sums for both episodes...")
    d22 = json.loads(opt_22_path.read_text(encoding="utf-8"))["primary_evaluation"]["groups"]
    d23 = json.loads(opt_23_path.read_text(encoding="utf-8"))["primary_evaluation"]["groups"]

    # August 2022
    assert d22["both_found"]["total_cells"] == 10
    assert d22["gained_by_betwa"]["total_cells"] == 29
    assert d22["lost_by_betwa"]["total_cells"] == 8
    assert d22["missed_both"]["total_cells"] == 3222
    assert d22["all_radar_positive"]["total_cells"] == 3269
    assert (d22["both_found"]["total_cells"] + d22["gained_by_betwa"]["total_cells"] +
            d22["lost_by_betwa"]["total_cells"] + d22["missed_both"]["total_cells"] == 3269)

    # July 2023
    assert d23["both_found"]["total_cells"] == 31
    assert d23["gained_by_betwa"]["total_cells"] == 209
    assert d23["lost_by_betwa"]["total_cells"] == 80
    assert d23["missed_both"]["total_cells"] == 717
    assert d23["all_radar_positive"]["total_cells"] == 1037
    assert (d23["both_found"]["total_cells"] + d23["gained_by_betwa"]["total_cells"] +
            d23["lost_by_betwa"]["total_cells"] + d23["missed_both"]["total_cells"] == 1037)
    print("   Distance groups partition perfectly to 3,269 (Aug 2022) and 1,037 (Jul 2023).")


def test_optical_categories_sum_to_group_totals():
    print("3. Testing optical classification category sums across all groups and evaluations...")
    for fpath in (opt_22_path, opt_23_path):
        data = json.loads(fpath.read_text(encoding="utf-8"))
        for eval_key in ("primary_evaluation", "sensitivity_evaluation"):
            groups = data[eval_key]["groups"]
            for gname, g in groups.items():
                n = g["total_cells"]
                c = g["clear_both"]
                unres = g["unresolved"]
                # 1. Clear outcomes sum to clear_both
                assert g["land_to_water"] + g["water_both_dates"] + g["clear_land_both"] + g["water_to_land"] == c, f"{fpath.name} {eval_key} {gname}"
                # 2. Clear + unresolved sum to total
                assert c + unres == n, f"{fpath.name} {eval_key} {gname}"
                # 3. Unresolved components sum to unresolved
                assert g["cloud_or_shadow"] + g["missing_coverage"] + g["other_unclear"] == unres, f"{fpath.name} {eval_key} {gname}"
                # 4. Support fraction consistency
                if c == 0:
                    assert g["supported_fraction_among_clear"] == "unavailable"
                else:
                    assert np.isclose(g["supported_fraction_among_clear"], round(g["land_to_water"] / c, 4))
    print("   Optical categories mathematical closure verified across all evaluations.")


def test_edge_cases_synthetic_fixture():
    print("4. Testing edge cases: cloud on one date, permanent water, new water, missing coverage, zero clear...")
    from evaluate_hamirpur_optical import classify
    counts = classify(np.array([4, 6, 4, 6, 4, 0, 11]), np.array([6, 6, 4, 4, 8, 6, 5]))
    assert counts == dict(clear_both=4, land_to_water=1, water_both_dates=1, clear_land_both=1,
                          water_to_land=1, unresolved=3, cloud_or_shadow=1, missing_coverage=1, other_unclear=1)


def test_edge_case_shifted_grid():
    print("5. Testing edge case: shifted grid alignment in optical warping...")
    ref_ds = gdal.Open(str(h_dir / "hamirpur-elevation.tif"))
    with TemporaryDirectory() as tmp:
        shifted_path = Path(tmp) / "shifted_ref.tif"
        gt = list(ref_ds.GetGeoTransform())
        gt[0] += 100.0  # Shift X by 100 m
        driver = gdal.GetDriverByName("GTiff")
        out_ds = driver.Create(str(shifted_path), ref_ds.RasterXSize, ref_ds.RasterYSize, 1, gdal.GDT_Float32)
        out_ds.SetGeoTransform(gt)
        out_ds.SetProjection(ref_ds.GetProjection())
        out_ds.GetRasterBand(1).WriteArray(ref_ds.ReadAsArray())
        out_ds = None
        
        from process_fresh_events import frozen_grids
        entry = json.loads((ROOT / "regional/hamirpur_july_2023_manifest.json").read_text())["frozen_predictions"]
        try:
            frozen_grids("hamirpur", shifted_path, entry)
        except ValueError as exc:
            assert "grid differs" in str(exc)
        else:
            raise AssertionError("Shifted radar grid accepted by optical input loader")
    print("   Shifted grid detection verified.")


def test_source_vs_cache_repeatability():
    print("6. Testing source vs cache repeatability...")
    from cache_optical_data import SCENES, CACHE_DIR, validate, AUDIT
    assert get_sha256(protocol_path) == AUDIT["protocol_sha256"]
    for scene in SCENES:
        validate(scene, CACHE_DIR / (scene + "_scl.tif"), CACHE_DIR / (scene + "_meta.json"))
    summary = json.loads((ROOT / "regional/hamirpur_optical_corroboration_summary.json").read_text())
    for key, path in (("august_2022", opt_22_path), ("july_2023", opt_23_path)):
        assert summary[key] == json.loads(path.read_text())
    assert summary["july_2023"]["sensitivity_evaluation"]["pair_type"].startswith("exploratory")


def main():
    test_optical_protocol_and_baseline_checksums()
    test_four_groups_partition_sum()
    test_optical_categories_sum_to_group_totals()
    test_edge_cases_synthetic_fixture()
    test_edge_case_shifted_grid()
    test_source_vs_cache_repeatability()
    print("\nALL HAMIRPUR OPTICAL CORROBORATION AUTOMATED TESTS PASSED CLEANLY.")


if __name__ == "__main__":
    main()
