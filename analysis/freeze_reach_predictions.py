"""Phase 1 & Phase 2: Create experiment manifest, reproduce July 2023 baseline, and freeze predictions."""
from datetime import datetime, timedelta, timezone
from tempfile import TemporaryDirectory
import hashlib
import json
from pathlib import Path

import numpy as np
from osgeo import gdal
from sklearn.ensemble import RandomForestClassifier
from scipy.stats import rankdata

from compare_gauge_models import _area_limited_recall, cell_area_km2
from train_advanced_ml_and_benchmark import pilot, read, root, river_relative_height


def get_sha256(filepath):
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def samples(elevation, slope, distance, labels):
    features = np.stack([river_relative_height(elevation, distance),
                         np.log1p(distance), np.log1p(slope)], axis=-1)
    valid = np.isfinite(features).all(axis=-1) & np.isin(labels, [0, 1])
    return features[valid], labels[valid].astype(int), valid


def reproduce_july_2023(model):
    reaches = ["etawah", "bateshwar", "auraiya"]
    expected_5km_rf = {"etawah": 3256, "bateshwar": 3767, "auraiya": 815}
    expected_5km_nr = {"etawah": 1416, "bateshwar": 802, "auraiya": 346}

    verified = {}
    for reach in reaches:
        folder = root / "reaches" / reach
        elev = read(folder / f"{reach}-elevation.tif")
        slope = read(folder / f"{reach}-slope-degrees.tif")
        dist = read(folder / f"{reach}-river-distance-metres.tif")
        labels = read(folder / f"{reach}-possible-new-water.tif")
        area = cell_area_km2(folder / f"{reach}-possible-new-water.tif")

        feats, truth, valid = samples(elev, slope, dist, labels)
        rf_scores = model.predict_proba(feats)[:, 1]
        nr_scores = -feats[:, 1]

        rf_b = _area_limited_recall(rf_scores, truth, [5], area)[0]
        nr_b = _area_limited_recall(nr_scores, truth, [5], area)[0]

        assert rf_b["hits"] == expected_5km_rf[reach], f"{reach} RF hits mismatch: {rf_b['hits']} vs {expected_5km_rf[reach]}"
        assert nr_b["hits"] == expected_5km_nr[reach], f"{reach} NR hits mismatch: {nr_b['hits']} vs {expected_5km_nr[reach]}"
        verified[reach] = {
            "5km2_budget_terrain_rf_hits": rf_b["hits"],
            "5km2_budget_nearest_river_hits": nr_b["hits"],
            "reproduced": True
        }
    return verified


def write_raster(path, array, grid, nodata, gdal_type):
    out = gdal.GetDriverByName("GTiff").Create(str(path), grid.RasterXSize, grid.RasterYSize, 1, gdal_type,
                                              options=["COMPRESS=DEFLATE"])
    out.SetGeoTransform(grid.GetGeoTransform())
    out.SetProjection(grid.GetProjection())
    out.GetRasterBand(1).SetNoDataValue(nodata)
    out.GetRasterBand(1).WriteArray(array)
    out = None


def generate_frozen_predictions(reach, model, destination=None):
    folder = root / "reaches" / reach
    grid = gdal.Open(str(folder / f"{reach}-elevation.tif"))
    elev = read(folder / f"{reach}-elevation.tif")
    slope = read(folder / f"{reach}-slope-degrees.tif")
    dist = read(folder / f"{reach}-river-distance-metres.tif")

    h, w = elev.shape
    features_all = np.stack([river_relative_height(elev, dist),
                             np.log1p(dist), np.log1p(slope)], axis=-1)
    valid_spatial = np.isfinite(features_all).all(axis=-1) & (elev != -9999) & (dist != -9999) & (slope != -9999)

    # 1. Terrain RF probability raster
    prob_array = np.full((h, w), -9999.0, dtype=np.float32)
    scores = model.predict_proba(features_all[valid_spatial])[:, 1]
    prob_array[valid_spatial] = scores

    destination = destination or folder
    rf_path = destination / f"{reach}-terrain-rf-prob.tif"
    write_raster(rf_path, prob_array, grid, -9999.0, gdal.GDT_Float32)

    # 2. Nearest river distance ranking raster
    # Higher rank means higher priority (nearer to river)
    rank_array = np.full((h, w), -9999.0, dtype=np.float32)
    # rankdata of -dist gives highest rank to smallest distance
    dist_valid = dist[valid_spatial]
    ranks = rankdata(-dist_valid).astype(np.float32)
    rank_array[valid_spatial] = ranks

    dist_path = destination / f"{reach}-river-distance-rank.tif"
    write_raster(dist_path, rank_array, grid, -9999.0, gdal.GDT_Float32)

    return {
        "rf_probability_raster": (folder / rf_path.name).relative_to(root).as_posix(),
        "rf_probability_sha256": get_sha256(rf_path),
        "river_distance_rank_raster": (folder / dist_path.name).relative_to(root).as_posix(),
        "river_distance_rank_sha256": get_sha256(dist_path)
    }


def main():
    # 1. Train model on Agra July 2023
    train_elev = read(pilot / "agra-pilot-elevation.tif")
    train_slope = read(pilot / "agra-pilot-slope-degrees.tif")
    train_dist = read(pilot / "agra-pilot-river-distance-metres.tif")
    train_labels = read(pilot / "agra-possible-new-water.tif")

    train_feats, train_target, _ = samples(train_elev, train_slope, train_dist, train_labels)

    settings = json.loads((root / "analysis/model-settings.json").read_text())
    model = RandomForestClassifier(**settings["random_forest"], random_state=settings["seed"],
                                   class_weight="balanced", n_jobs=-1)
    model.fit(train_feats, train_target)

    # 2. Reproduce verified July 2023 baseline
    verified_baseline = reproduce_july_2023(model)
    print("July 2023 baseline reproduced successfully:", verified_baseline)

    # 3. Freeze predictions on candidate test reaches
    manifest_path = root / "regional/fresh_episode_experiment_manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
        for reach, expected in manifest["frozen_predictions"].items():
            for key in ("rf_probability", "river_distance_rank"):
                if get_sha256(root / expected[key + "_raster"]) != expected[key + "_sha256"]:
                    raise ValueError(f"Archived {reach} {key} differs from its frozen checksum")
            with TemporaryDirectory() as temp:
                if generate_frozen_predictions(reach, model, Path(temp)) != expected:
                    raise ValueError(f"Current training run differs from frozen predictions for {reach}")
        print("Both archived prediction pairs reproduced without modifying the experiment.")
        return
    frozen_bateshwar = generate_frozen_predictions("bateshwar", model)
    frozen_auraiya = generate_frozen_predictions("auraiya", model)

    manifest = {
        "manifest_version": "1.0",
        "created_at_ist": datetime.now(timezone(timedelta(hours=5, minutes=30))).isoformat(),
        "objective": "Evaluation of Agra-trained 3-input terrain Random Forest and Nearest-River baseline on fresh Sentinel-1 flood episodes outside July 2023 across Lower Yamuna reaches",
        "training_event": {
            "reach": "agra",
            "episode": "July 2023",
            "orbit": 63,
            "pass_direction": "descending",
            "scenes": [
                "S1A_IW_GRDH_1SDV_20230625T004451_20230625T004516_049135_05E88F_CB00.zip",
                "S1A_IW_GRDH_1SDV_20230719T004452_20230719T004517_049485_05F352_4F3D.zip"
            ],
            "features": [
                "river_relative_height (elevation minus median elevation within 100 m of river)",
                "log1p(distance to mapped Yamuna centreline in metres)",
                "log1p(slope in degrees)"
            ],
            "model_settings": settings,
            "training_samples": len(train_target),
            "training_positives": int(train_target.sum())
        },
        "radar_change_screening_rule": {
            "description": "July signal < -17 dB, June signal >= -17 dB, and drop exceeding 3 dB",
            "formula": "(before >= -17.0) & (after < -17.0) & (after < before - 3.0)",
            "missing_value": 255
        },
        "evaluation_budgets_km2": [1, 2, 5, 10, 20],
        "primary_comparison_budget_km2": 5,
        "reproduced_july_2023_baseline": verified_baseline,
        "frozen_predictions": {
            "bateshwar": frozen_bateshwar,
            "auraiya": frozen_auraiya
        },
        "candidate_fresh_events": {
            "candidate_1_auraiya_august_2022": {
                "reach": "auraiya",
                "episode": "August 2022",
                "selection_reason": "Major flood rise (+4.55 m); 100% study footprint coverage in existing local archive; never previously evaluated on Auraiya",
                "previously_inspected": False,
                "scene_shared_history": "Same two Sentinel-1 scenes were previously processed for Kalpi in regional/event-2022; never evaluated or processed for Auraiya",
                "footprint_bounds_epsg_4326": [79.42, 26.37, 79.55, 26.49],
                "footprint_coverage": "100.0% covers Auraiya window",
                "epsg": 32644,
                "scenes": [
                    "S1A_IW_GRDH_1SDV_20220809T124642_20220809T124711_044476_054EB7_806F.zip",
                    "S1A_IW_GRDH_1SDV_20220821T124643_20220821T124712_044651_05549B_DB70.zip"
                ],
                "orbit": 129,
                "pass_direction": "ascending",
                "polarization": "VV",
                "acquisition_gap_days": 12,
                "station_code": "005-LYDAGRA",
                "station_name": "Auraiya",
                "gauge_observations": {
                    "before": {
                        "pass_timestamp_ist": "2022-08-09T18:16:42+05:30",
                        "observed_timestamp_ist": "2022-08-09T18:00:00+05:30",
                        "level_m": 103.67,
                        "time_lag_minutes": 16.7
                    },
                    "during": {
                        "pass_timestamp_ist": "2022-08-21T18:16:43+05:30",
                        "observed_timestamp_ist": "2022-08-21T18:00:00+05:30",
                        "level_m": 108.22,
                        "time_lag_minutes": 16.7
                    },
                    "stage_change_m": 4.55,
                    "river_trend": "rapid major rise"
                },
                "destination_directory": "reaches/auraiya/event-2022"
            },
            "candidate_2_bateshwar_july_2024": {
                "reach": "bateshwar",
                "episode": "July 2024",
                "selection_reason": "Low-to-moderate rise (+0.55 m); 100% study footprint coverage in existing local archive; never previously evaluated on Bateshwar",
                "previously_inspected": False,
                "scene_shared_history": "Same two Sentinel-1 scenes were previously processed for Agra in pilot-data/event-2024; never evaluated or processed for Bateshwar",
                "footprint_bounds_epsg_4326": [78.51, 26.88, 78.64, 27.00],
                "footprint_coverage": "100.0% covers Bateshwar window",
                "epsg": 32644,
                "scenes": [
                    "S1A_IW_GRDH_1SDV_20240701T004451_20240701T004516_054560_06A401_16E4.zip",
                    "S1A_IW_GRDH_1SDV_20240713T004451_20240713T004516_054735_06AA12_099D.zip"
                ],
                "orbit": 63,
                "pass_direction": "descending",
                "polarization": "VV",
                "acquisition_gap_days": 12,
                "station_code": "033-LYDAGRA",
                "station_name": "Bateshwar",
                "gauge_observations": {
                    "before": {
                        "pass_timestamp_ist": "2024-07-01T06:14:51+05:30",
                        "observed_timestamp_ist": "2024-07-01T06:00:00+05:30",
                        "level_m": 127.25,
                        "time_lag_minutes": 14.85
                    },
                    "during": {
                        "pass_timestamp_ist": "2024-07-13T06:14:51+05:30",
                        "observed_timestamp_ist": "2024-07-13T06:00:00+05:30",
                        "level_m": 127.80,
                        "time_lag_minutes": 14.85
                    },
                    "stage_change_m": 0.55,
                    "river_trend": "small rise"
                },
                "destination_directory": "reaches/bateshwar/event-2024"
            },
            "candidate_3_common_episode_bateshwar_august_2022": {
                "reach": "bateshwar",
                "episode": "August 2022",
                "selection_reason": "Common episode shared with Auraiya August 2022 (orbit 129 ascending); 100% study footprint coverage in existing local archive",
                "previously_inspected": False,
                "scene_shared_history": "Same two Sentinel-1 scenes as Auraiya August 2022 and Kalpi August 2022; never evaluated or processed for Bateshwar",
                "footprint_bounds_epsg_4326": [78.51, 26.88, 78.64, 27.00],
                "footprint_coverage": "100.0% covers Bateshwar window",
                "epsg": 32644,
                "scenes": [
                    "S1A_IW_GRDH_1SDV_20220809T124642_20220809T124711_044476_054EB7_806F.zip",
                    "S1A_IW_GRDH_1SDV_20220821T124643_20220821T124712_044651_05549B_DB70.zip"
                ],
                "orbit": 129,
                "pass_direction": "ascending",
                "polarization": "VV",
                "acquisition_gap_days": 12,
                "station_code": "033-LYDAGRA",
                "station_name": "Bateshwar",
                "gauge_observations": {
                    "before": {
                        "pass_timestamp_ist": "2022-08-09T18:16:42+05:30",
                        "observed_timestamp_ist": "2022-08-09T18:00:00+05:30",
                        "level_m": 130.68,
                        "time_lag_minutes": 16.7
                    },
                    "during": {
                        "pass_timestamp_ist": "2022-08-21T18:16:43+05:30",
                        "observed_timestamp_ist": "2022-08-21T18:00:00+05:30",
                        "level_m": 130.89,
                        "time_lag_minutes": 16.7
                    },
                    "stage_change_m": 0.21,
                    "river_trend": "steady high monsoon stage"
                },
                "destination_directory": "reaches/bateshwar/event-2022"
            }
        }
    }

    manifest_path = root / "regional/fresh_episode_experiment_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2))
    print(f"Manifest written to {manifest_path}")


if __name__ == "__main__":
    main()
