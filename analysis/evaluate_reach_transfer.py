"""Evaluate Agra-trained terrain model transfer to lower Yamuna reaches (Etawah, Bateshwar, Auraiya)."""
import argparse
import json
from pathlib import Path

import numpy as np
from osgeo import gdal
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import average_precision_score, roc_auc_score

from compare_gauge_models import _area_limited_recall, cell_area_km2
from train_advanced_ml_and_benchmark import pilot, read, root, river_relative_height


def samples(elevation, slope, distance, labels, *extra):
    features = np.stack([river_relative_height(elevation, distance),
                         np.log1p(distance), np.log1p(slope), *extra], axis=-1)
    valid = np.isfinite(features).all(axis=-1) & np.isin(labels, [0, 1])
    return features[valid], labels[valid].astype(int)


def evaluate_reach(name, save_drainage=True):
    folder = root / "reaches" / name
    elevation = folder / f"{name}-elevation.tif"
    grid = gdal.Open(str(elevation))
    slope = folder / f"{name}-slope-degrees.tif"
    distance_file = folder / f"{name}-river-distance-metres.tif"
    distance = read(distance_file)
    labels = folder / f"{name}-possible-new-water.tif"
    radar = gdal.Open(str(labels))
    assert radar.GetGeoTransform() == grid.GetGeoTransform()
    assert radar.GetSpatialRef().IsSame(grid.GetSpatialRef())

    has_drainage = (folder / f"{name}-wetness.tif").exists() and (folder / f"{name}-flow.tif").exists()

    def inputs(directory, prefix, label_path):
        arrays = []
        reference = gdal.Open(str(label_path))
        for suffix in ("elevation", "slope-degrees", "river-distance-metres"):
            path = directory / f"{prefix}-{suffix}.tif"
            ds = gdal.Open(str(path))
            if (ds.GetGeoTransform() != reference.GetGeoTransform()
                    or not ds.GetSpatialRef().IsSame(reference.GetSpatialRef())
                    or (ds.RasterXSize, ds.RasterYSize) != (reference.RasterXSize, reference.RasterYSize)):
                raise ValueError(f"Misaligned terrain layer {path}")
            arrays.append(read(path))
        return (*arrays, read(label_path))

    test_inputs = inputs(folder, name, labels)
    train_inputs = inputs(pilot, "agra-pilot", pilot / "agra-possible-new-water.tif")
    test_features, truth = samples(*test_inputs)
    train_features, target = samples(*train_inputs)
    settings = json.loads((Path(__file__).parent / "model-settings.json").read_text())
    model = RandomForestClassifier(**settings["random_forest"], random_state=settings["seed"],
                                   class_weight="balanced", n_jobs=-1)
    # Train 3-input model on Agra July 2023
    model.fit(train_features[:, :3], target)
    three_scores = model.predict_proba(test_features[:, :3])[:, 1]

    area = cell_area_km2(labels)
    total_pos = int(truth.sum())

    # Build 3-input evaluation
    result_three = {
        "training": "Agra July 2023",
        "test": f"{name.capitalize()} July 2023",
        "cell_area_km2": area,
        "cells": len(truth),
        "radar_positive": total_pos,
        "features": [
            "Height relative to mapped river",
            "River distance",
            "Slope"
        ]
    }

    eval_models_three = [
        ("nearest_river", -test_features[:, 1]),
        ("terrain_forest", three_scores)
    ]

    for model_name, scores in eval_models_three:
        budgets = _area_limited_recall(scores, truth, [1, 2, 5, 10, 20], area)
        for row in budgets:
            cutoff = row["threshold"]
            selected = scores >= cutoff if cutoff is not None else np.zeros(len(scores), dtype=bool)
            assert int(selected.sum()) == row["flagged_cells"]
            assert int(truth[selected].sum()) == row["hits"]
            assert selected.sum() * area <= row["area_limit_km2"]
            row["missed"] = total_pos - row["hits"]
        result_three[model_name] = {
            "roc_auc": float(roc_auc_score(truth, scores)),
            "average_precision": float(average_precision_score(truth, scores)),
            "area_budgets": budgets
        }

    # Save 3-input evaluation
    (folder / "terrain-transfer.json").write_text(json.dumps(result_three, indent=2))

    # Drainage evaluation if available
    result_drainage = None
    if has_drainage and save_drainage:
        test_features, truth = samples(*test_inputs, read(folder / f"{name}-wetness.tif"),
                                       np.log1p(np.abs(read(folder / f"{name}-flow.tif"))))
        train_features, target = samples(*train_inputs, read(pilot / "agra-pilot-wetness.tif"),
                                         np.log1p(np.abs(read(pilot / "agra-pilot-flow.tif"))))
        total_pos = int(truth.sum())
        model.fit(train_features, target)
        drainage_scores = model.predict_proba(test_features)[:, 1]
        result_drainage = dict(result_three)
        result_drainage["drainage_valid_cells"] = len(truth)
        result_drainage["drainage_radar_positive"] = total_pos
        result_drainage["features"] = [
            "Height relative to mapped river",
            "River distance",
            "Slope",
            "Wetness",
            "Flow magnitude"
        ]
        drainage_budgets = _area_limited_recall(drainage_scores, truth, [1, 2, 5, 10, 20], area)
        for row in drainage_budgets:
            cutoff = row["threshold"]
            selected = drainage_scores >= cutoff if cutoff is not None else np.zeros(len(drainage_scores), dtype=bool)
            assert int(selected.sum()) == row["flagged_cells"]
            assert int(truth[selected].sum()) == row["hits"]
            assert selected.sum() * area <= row["area_limit_km2"]
            row["missed"] = total_pos - row["hits"]
        result_drainage["terrain_forest_with_drainage"] = {
            "roc_auc": float(roc_auc_score(truth, drainage_scores)),
            "average_precision": float(average_precision_score(truth, drainage_scores)),
            "area_budgets": drainage_budgets
        }
        (folder / "terrain-transfer-with-drainage.json").write_text(json.dumps(result_drainage, indent=2))

    return result_three, result_drainage


def build_cross_reach_comparison():
    reaches = ["etawah", "bateshwar", "auraiya"]
    comparison = {
        "description": "Geographic model transfer evaluation of Agra July 2023 Random Forest vs Nearest River across Lower Yamuna reaches during July 2023 episode",
        "training_event": "Agra July 2023 (orbit 63)",
        "models_compared": ["nearest_river", "terrain_forest (3-input)"],
        "reaches": {}
    }

    # Read reach configs and gauge matches for context
    inventory_file = root / "regional/july-2023-reach-inventory.json"
    inventory = json.loads(inventory_file.read_text()) if inventory_file.exists() else {}
    reach_inv = {r["reach"]: r for r in inventory.get("reaches", [])}

    for name in reaches:
        transfer_file = root / "reaches" / name / "terrain-transfer.json"
        data = json.loads(transfer_file.read_text())
        inv = reach_inv.get(name, {})

        # Extract 5 km² budget metrics
        nr_5km = next(b for b in data["nearest_river"]["area_budgets"] if b["area_limit_km2"] == 5)
        rf_5km = next(b for b in data["terrain_forest"]["area_budgets"] if b["area_limit_km2"] == 5)

        comparison["reaches"][name] = {
            "radar_dates": inv.get("dates", []),
            "gauge_rise_m": inv.get("gauge_rise_m"),
            "usable_cells": data["cells"],
            "cell_area_km2": data["cell_area_km2"],
            "radar_positive_cells": data["radar_positive"],
            "prevalence_pct": round(100.0 * data["radar_positive"] / data["cells"], 4),
            "nearest_river": {
                "roc_auc": data["nearest_river"]["roc_auc"],
                "average_precision": data["nearest_river"]["average_precision"],
                "5km2_budget": {
                    "hits": nr_5km["hits"],
                    "recall": nr_5km["recall"],
                    "missed": nr_5km["missed"],
                    "flagged_cells": nr_5km["flagged_cells"],
                    "flagged_km2": nr_5km["flagged_km2"]
                }
            },
            "terrain_forest": {
                "roc_auc": data["terrain_forest"]["roc_auc"],
                "average_precision": data["terrain_forest"]["average_precision"],
                "5km2_budget": {
                    "hits": rf_5km["hits"],
                    "recall": rf_5km["recall"],
                    "missed": rf_5km["missed"],
                    "flagged_cells": rf_5km["flagged_cells"],
                    "flagged_km2": rf_5km["flagged_km2"]
                }
            }
        }

    out_file = root / "regional/cross_reach_transfer_comparison.json"
    out_file.write_text(json.dumps(comparison, indent=2))
    return comparison


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reach", choices=["etawah", "bateshwar", "auraiya", "all"], default="all")
    args = parser.parse_args()

    targets = ["etawah", "bateshwar", "auraiya"] if args.reach == "all" else [args.reach]
    for name in targets:
        print(f"Evaluating model transfer for {name}...")
        res_three, res_drainage = evaluate_reach(name)
        print(f"  {name} 3-input RF: ROC-AUC={res_three['terrain_forest']['roc_auc']:.4f}, AP={res_three['terrain_forest']['average_precision']:.4f}")
        rf5 = next(b for b in res_three['terrain_forest']['area_budgets'] if b['area_limit_km2'] == 5)
        nr5 = next(b for b in res_three['nearest_river']['area_budgets'] if b['area_limit_km2'] == 5)
        print(f"  {name} 5 km²: RF hits={rf5['hits']}/{res_three['radar_positive']} ({rf5['recall']*100:.1f}%), NR hits={nr5['hits']}/{res_three['radar_positive']} ({nr5['recall']*100:.1f}%)")

    comp = build_cross_reach_comparison()
    print("Cross-reach comparison written to regional/cross_reach_transfer_comparison.json")


if __name__ == "__main__":
    main()
