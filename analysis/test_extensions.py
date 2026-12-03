"""Automated verification suite for HAND, Label Cleanup, Stage-Hybrid, Live CWC, Facility/Pop, Multi-Sensor Fusion, and 6-Reach Map."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from analysis.geo_io import area_limited_recall, read_geotiff, utm44n_to_wgs84, wgs84_to_utm44n
from analysis.hand_and_tributaries import compute_priority_flood_d8_hand
from analysis.label_cleanup_and_dem_audit import dual_pol_flood_screen
from analysis.multi_sensor_fusion import fuse_sar_and_optical
from analysis.stage_hybrid_model import logistic_gate

ROOT = Path(__file__).resolve().parents[1]


def test_coordinate_roundtrip_and_geotiff():
    lon, lat = 79.751, 26.1385
    x, y = wgs84_to_utm44n(lon, lat)
    lon2, lat2 = utm44n_to_wgs84(x, y)
    assert abs(lon - lon2) < 1e-6 and abs(lat - lat2) < 1e-6
    g = read_geotiff(ROOT / "regional/kalpi-elevation.tif")
    assert g["shape"] == (225, 335) and abs(g["pixel_area_km2"] - 0.0009) < 1e-7


def test_hand_d8_synthetic_valley():
    # Simple synthetic 5x5 V-shaped valley draining toward col 2
    dem = np.array([
        [104, 102, 100, 102, 104],
        [105, 103, 101, 103, 105],
        [106, 104, 102, 104, 106],
        [107, 105, 103, 105, 107],
        [108, 106, 104, 106, 108],
    ], dtype=np.float32)
    riv = np.zeros_like(dem, dtype=bool)
    riv[:, 2] = True
    out = compute_priority_flood_d8_hand(dem, riv, stream_acc_threshold=999)
    assert np.all(out["hand_river"][:, 2] == 0.0)
    assert np.allclose(out["hand_river"][0], [4.0, 2.0, 0.0, 2.0, 4.0])
    assert np.all(out["hand_d8"] >= 0.0)


def test_dual_pol_and_fusion_fixtures():
    vv_b = np.array([[-12.0, -13.0, -20.0, -12.0]], dtype=np.float32)
    vv_a = np.array([[-19.0, -14.0, -21.0, -12.0]], dtype=np.float32)
    vh_b = np.array([[-18.0, -18.0, -24.0, -18.0]], dtype=np.float32)
    vh_a = np.array([[-24.0, -23.0, -25.0, -18.0]], dtype=np.float32)
    perm = np.array([[False, False, True, False]])
    res = dual_pol_flood_screen(vv_b, vv_a, vh_b, vh_a, perm)
    assert res.tolist() == [[1, 2, 3, 0]]

    sar = np.array([[1, 1, 0, 1]], dtype=np.uint8)
    opt_b = np.array([[4, 8, 5, 4]], dtype=np.uint8)
    opt_d = np.array([[6, 8, 6, 4]], dtype=np.uint8)
    fus = fuse_sar_and_optical(sar, opt_b, opt_d)
    assert fus["tier1_high_conf_sar_and_optical_new_water"] == 1
    assert fus["tier2_sar_only_optical_unresolved"] == 1
    assert fus["tier3_optical_only_radar_missed_new_water"] == 1
    assert fus["tier5_sar_pos_contradicted_by_clear_dry_optical"] == 1


def test_stage_gate_and_outputs_exist():
    assert logistic_gate(0.17) < 0.05
    assert logistic_gate(1.0) == 0.5
    assert logistic_gate(5.5) > 0.99

    for rel in [
        "regional/hand_transfer_benchmark.json",
        "regional/label_cleanup_and_dem_audit.json",
        "regional/stage_hybrid_benchmark.json",
        "regional/multi_sensor_fusion_results.json",
        "exposure/live_cwc_alert_status.json",
        "exposure/facility_and_population_exposure.json",
        "frontend/public/data/manifest.json",
    ]:
        p = ROOT / rel
        assert p.exists(), f"Missing expected artifact: {rel}"

    hand_b = json.loads((ROOT / "regional/hand_transfer_benchmark.json").read_text())
    assert len(hand_b["evaluations"]) == 12
    ham22 = next(e for e in hand_b["evaluations"] if e["reach"] == "hamirpur" and e["episode"] == "August 2022")
    assert ham22["models"]["hand_full_river_rf"]["hits_5km2"] > ham22["models"]["baseline_yamuna_rf"]["hits_5km2"]

    stage_b = json.loads((ROOT / "regional/stage_hybrid_benchmark.json").read_text())
    assert stage_b["total_5km2_hits_across_12_events"]["hybrid_fixed_gate"] > stage_b["total_5km2_hits_across_12_events"]["loro_hand_rf"]


def main():
    test_coordinate_roundtrip_and_geotiff()
    test_hand_d8_synthetic_valley()
    test_dual_pol_and_fusion_fixtures()
    test_stage_gate_and_outputs_exist()
    print("ALL EXTENSION UNIT & ARTIFACT TESTS PASSED!")


if __name__ == "__main__":
    main()
