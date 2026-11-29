"""Process fresh Sentinel-1 radar pairs and evaluate frozen models across Lower Yamuna reaches."""
import json
from pathlib import Path

import numpy as np
from osgeo import gdal
from sklearn.metrics import average_precision_score, roc_auc_score

from compare_gauge_models import _area_limited_recall, cell_area_km2
from prepare_radar import process_pair, root
from train_advanced_ml_and_benchmark import read



def frozen_grids(name, labels_path, entry=None, keys=("rf_probability", "river_distance_rank")):
    from freeze_reach_predictions import get_sha256

    if entry is None:
        manifest = json.loads((root / "regional/fresh_episode_experiment_manifest.json").read_text())
        entry = manifest["frozen_predictions"][name]
    reference = gdal.Open(str(labels_path))
    grids = []
    for key in keys:
        path = root / entry[key + "_raster"]
        if get_sha256(path) != entry[key + "_sha256"]:
            raise ValueError(f"Frozen prediction checksum mismatch: {path}")
        ds = gdal.Open(str(path))
        if ((ds.RasterXSize, ds.RasterYSize) != (reference.RasterXSize, reference.RasterYSize)
                or ds.GetGeoTransform() != reference.GetGeoTransform()
                or not ds.GetSpatialRef().IsSame(reference.GetSpatialRef())):
            raise ValueError(f"Prediction grid differs from {labels_path}: {path}")
        grids.append(read(path))
    return grids


def evaluate_predictions(name, event_name, event_dir, cell_area, entry=None):
    labels_path = event_dir / f"{name}-possible-new-water.tif"
    labels = read(labels_path)

    rf_scores_grid, rank = frozen_grids(name, labels_path, entry)
    valid = np.isin(labels, [0, 1]) & np.isfinite(rf_scores_grid) & np.isfinite(rank)
    truth = labels[valid].astype(int)
    rf_scores = rf_scores_grid[valid]
    nr_scores = rank[valid]

    pos_count = int(truth.sum())
    neg_count = int((truth == 0).sum())
    total_valid = int(valid.sum())

    res = {
        "reach": name,
        "event": event_name,
        "cell_area_km2": cell_area,
        "valid_cells": total_valid,
        "radar_positive_cells": pos_count,
        "radar_negative_cells": neg_count,
        "prevalence_pct": round(100.0 * pos_count / total_valid, 4) if total_valid > 0 else 0.0
    }

    if pos_count == 0 or neg_count == 0:
        res["roc_auc"] = {"terrain_forest": None, "nearest_river": None, "note": "Undefined when positive count is zero or only one class present"}
        res["average_precision"] = {"terrain_forest": None, "nearest_river": None, "note": "Undefined when positive count is zero"}
    else:
        res["roc_auc"] = {
            "terrain_forest": float(roc_auc_score(truth, rf_scores)),
            "nearest_river": float(roc_auc_score(truth, nr_scores))
        }
        res["average_precision"] = {
            "terrain_forest": float(average_precision_score(truth, rf_scores)),
            "nearest_river": float(average_precision_score(truth, nr_scores))
        }

    if pos_count and not neg_count:
        res["average_precision"] = {"terrain_forest": 1.0, "nearest_river": 1.0}

    budgets_km2 = [1, 2, 5, 10, 20]
    rf_budgets = _area_limited_recall(rf_scores, truth, budgets_km2, cell_area)
    nr_budgets = _area_limited_recall(nr_scores, truth, budgets_km2, cell_area)

    for row in rf_budgets:
        row["missed"] = pos_count - row["hits"]
        row["precision"] = round(row["hits"] / row["flagged_cells"], 4) if row["flagged_cells"] > 0 else 0.0
        # Verify tied-score integrity and bounds
        th = row["threshold"]
        sel = rf_scores >= th if th is not None else np.zeros(len(rf_scores), dtype=bool)
        assert sel.sum() == row["flagged_cells"]
        assert truth[sel].sum() == row["hits"]
        assert row["flagged_km2"] <= row["area_limit_km2"]

    for row in nr_budgets:
        row["missed"] = pos_count - row["hits"]
        row["precision"] = round(row["hits"] / row["flagged_cells"], 4) if row["flagged_cells"] > 0 else 0.0
        th = row["threshold"]
        sel = nr_scores >= th if th is not None else np.zeros(len(nr_scores), dtype=bool)
        assert sel.sum() == row["flagged_cells"]
        assert truth[sel].sum() == row["hits"]
        assert row["flagged_km2"] <= row["area_limit_km2"]

    res["area_budgets"] = {
        "terrain_forest": rf_budgets,
        "nearest_river": nr_budgets
    }

    # Disagreement breakdown at 5 km2
    rf_5km = next(b for b in rf_budgets if b["area_limit_km2"] == 5)
    nr_5km = next(b for b in nr_budgets if b["area_limit_km2"] == 5)

    rf_sel_5km = rf_scores >= rf_5km["threshold"] if rf_5km["threshold"] is not None else np.zeros(len(rf_scores), dtype=bool)
    nr_sel_5km = nr_scores >= nr_5km["threshold"] if nr_5km["threshold"] is not None else np.zeros(len(nr_scores), dtype=bool)
    truth_pos = (truth == 1)

    both_found = int((rf_sel_5km & nr_sel_5km & truth_pos).sum())
    only_terrain = int((rf_sel_5km & (~nr_sel_5km) & truth_pos).sum())
    only_distance = int(((~rf_sel_5km) & nr_sel_5km & truth_pos).sum())
    both_missed = int(((~rf_sel_5km) & (~nr_sel_5km) & truth_pos).sum())

    assert both_found + only_terrain + only_distance + both_missed == pos_count, "Disagreement breakdown must sum to total positive cells"

    res["five_km2_disagreement_breakdown"] = {
        "budget_limit_km2": 5,
        "terrain_forest_hits": rf_5km["hits"],
        "nearest_river_hits": nr_5km["hits"],
        "both_found": both_found,
        "only_terrain_found": only_terrain,
        "only_river_distance_found": only_distance,
        "both_missed": both_missed,
        "sum_check": both_found + only_terrain + only_distance + both_missed
    }

    return res


def main():
    import argparse
    from reach_gauges import lookup_matches

    parser = argparse.ArgumentParser()
    parser.add_argument("--reuse-radar", action="store_true", help="Evaluate existing processed radar rasters")
    args = parser.parse_args()
    manifest = json.loads((root / "regional/fresh_episode_experiment_manifest.json").read_text())
    all_results = {}
    for candidate in manifest["candidate_fresh_events"].values():
        name = candidate["reach"]
        event_name = candidate["episode"]
        out_dir = root / candidate["destination_directory"]
        folder = out_dir.parent
        scenes = []
        for filename in candidate["scenes"]:
            scene, = [p / filename for p in (root / "regional", root / "pilot-data") if (p / filename).is_file()]
            scenes.append(scene)
        dates = [scene.name.split("_")[4][:8] for scene in scenes]
        if not args.reuse_radar:
            process_pair(name, folder, name + "-", dates, out_dir,
                         scene_folder=scenes[0].parent, dem_path=folder / "terrain-source.tif")
        gauge = lookup_matches(candidate["station_code"], scenes)
        matches = gauge["matches"]
        gauge.update(reach=name, event=event_name, gauge_rise_m=round(matches[1]["level_m"] - matches[0]["level_m"], 2))
        (out_dir / "gauge-matches.json").write_text(json.dumps(gauge, indent=2))

        # 3. Evaluate predictions
        area = cell_area_km2(out_dir / f"{name}-possible-new-water.tif")
        res = evaluate_predictions(name, event_name, out_dir, area)
        (out_dir / "evaluation.json").write_text(json.dumps(res, indent=2))
        key = f"{name}_{event_name.lower().replace(' ', '_')}"
        all_results[key] = res
        print(f"  {name} {event_name}: Valid={res['valid_cells']}, Positives={res['radar_positive_cells']}")
        if res["radar_positive_cells"] > 0:
            print(f"  Terrain RF AP: {res['average_precision']['terrain_forest']}, ROC-AUC: {res['roc_auc']['terrain_forest']}")
            print(f"  Nearest River AP: {res['average_precision']['nearest_river']}, ROC-AUC: {res['roc_auc']['nearest_river']}")
            bk = res["five_km2_disagreement_breakdown"]
            print(f"  5 km2: Both={bk['both_found']}, Only Terrain={bk['only_terrain_found']}, Only NR={bk['only_river_distance_found']}, Both Missed={bk['both_missed']}")

    summary_file = root / "regional/fresh_episode_evaluation_results.json"
    summary_file.write_text(json.dumps(all_results, indent=2))
    print(f"\nAll fresh episode evaluations written to {summary_file}")


if __name__ == "__main__":
    main()
