"""Paired comparison with each complete radar event held out in turn.

Also reports false-alarm diagnostics at a range of score thresholds so that
a suitable area limit can be chosen from the three training events before
inspecting the July 2024 benchmark.
"""
import json
from pathlib import Path

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import average_precision_score, roc_auc_score

from train_advanced_ml_and_benchmark import load_dataset, pilot, read, regional

from osgeo import gdal


def cell_area_km2(path):
    ds = gdal.Open(str(path))
    crs = ds.GetSpatialRef()
    if not crs.IsProjected():
        raise ValueError(f"Expected a projected grid: {path}")
    _, dx, rx, _, ry, dy = ds.GetGeoTransform()
    return abs(dx * dy - rx * ry) * crs.GetLinearUnits() ** 2 / 1e6


def _area_at_cutoffs(score, y, cutoffs, area):
    """Return flagged-area (km²) and radar-positive recall at each cutoff."""
    rows = []
    for t in cutoffs:
        predicted = score >= t
        fa = int(np.sum(predicted & (y == 0)))
        hits = int(np.sum(predicted & (y == 1)))
        total_flagged = fa + hits
        rows.append(dict(
            threshold=round(float(t), 2),
            flagged_km2=round(total_flagged * area, 4),
            hits=hits,
            false_alarms=fa,
            recall=round(float(hits / max(y.sum(), 1)), 4),
        ))
    return rows


def _area_limited_recall(score, y, area_limits_km2, area):
    """Include the largest complete set of equal-score groups within each budget."""
    levels, counts = np.unique(score, return_counts=True)
    levels = levels[::-1]
    areas = np.cumsum(counts[::-1]) * area
    rows = []
    for limit in area_limits_km2:
        groups = np.searchsorted(areas, limit, side="right")
        threshold = float(levels[groups - 1]) if groups else None
        selected = score >= threshold if groups else np.zeros(len(y), dtype=bool)
        hits = int(y[selected].sum())
        rows.append(dict(area_limit_km2=limit, threshold=threshold, hits=hits,
                         flagged_cells=int(selected.sum()), flagged_km2=float(selected.sum() * area),
                         recall=round(hits / max(int(y.sum()), 1), 4)))
    return rows


def _evaluate_rule(pred, y, area):
    """Compute confusion matrix and evaluation metrics for a binary rule/prediction."""
    hits = int(np.sum(pred & (y == 1)))
    fa = int(np.sum(pred & (y == 0)))
    missed = int(np.sum(~pred & (y == 1)))
    cr = int(np.sum(~pred & (y == 0)))
    flagged = hits + fa
    pos = int(y.sum())
    recall = float(hits / pos) if pos > 0 else 0.0
    precision = float(hits / flagged) if flagged > 0 else 0.0
    f1 = float(2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    return dict(
        hits=hits,
        false_alarms=fa,
        missed=missed,
        correct_negatives=cr,
        flagged_cells=flagged,
        flagged_km2=round(flagged * area, 4),
        recall=round(recall, 4),
        precision=round(precision, 4),
        f1=round(f1, 4),
    )


def _terrain_cluster_summary(score, y, features, cutoff=0.5):
    """Characterise false-alarm cells by their terrain features.

    Uses the two dominant features (relative height col 0, log-distance col 1)
    to describe where false alarms cluster relative to true positives.
    Returns median values for each quadrant of the confusion matrix.
    """
    predicted = score >= cutoff
    out = {}
    for label, mask in [
        ("true_positive",  predicted & (y == 1)),
        ("false_alarm",    predicted & (y == 0)),
        ("missed",        ~predicted & (y == 1)),
        ("correct_neg",   ~predicted & (y == 0)),
    ]:
        if mask.sum() == 0:
            out[label] = None
            continue
        out[label] = dict(
            n=int(mask.sum()),
            median_rel_height_m=round(float(np.median(features[mask, 0])), 2),
            median_log_distance=round(float(np.median(features[mask, 1])), 3),
            median_drainage_density=round(float(np.median(features[mask, 6])), 4),
        )
    return out


def main():
    settings = json.loads(Path(__file__).with_name("model-settings.json").read_text())
    gauges = json.loads((regional / "gauge-scene-matches.json").read_text())["matches"]

    events = {}
    for name, station, dates, folder, prefix, labels in [
        ("agra_2023",  "001-LYDAGRA", ("20230625", "20230719"), pilot,    "agra-pilot-", pilot    / "agra-possible-new-water.tif"),
        ("kalpi_2023", "006-LYDAGR",  ("20230617", "20230711"), regional, "kalpi-",      regional / "kalpi-possible-new-water.tif"),
        ("kalpi_2022", "006-LYDAGR",  ("20220809", "20220821"), regional, "kalpi-",      regional / "event-2022/kalpi-possible-new-water.tif"),
        ("agra_2024",  "001-LYDAGRA", ("20240701", "20240713"), pilot,    "agra-pilot-", pilot    / "event-2024/agra-possible-new-water.tif"),
    ]:
        readings = []
        for date in dates:
            reading, = (g["level_m"] for g in gauges
                        if g["station"] == station and g["scene"].split("_")[4].startswith(date))
            readings.append(reading)
        features, _ = load_dataset(folder, prefix, folder == regional)
        label_arr = read(labels)
        valid = np.isfinite(features).all(axis=-1) & np.isin(label_arr, [0, 1])
        x, y = features[valid], label_arr[valid].astype(int)
        rise = np.full(len(y), readings[1] - readings[0])
        events[name] = dict(
            area=cell_area_km2(labels),
            Xr=np.column_stack((x, rise)),  # cols 0-7: terrain + gauge rise
            y=y,
            rise=readings[1] - readings[0],
        )

    CUTOFFS = [0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]
    AREA_LIMITS = [1.0, 2.0, 5.0, 10.0, 20.0]  # km²

    results = {}
    for test in events:
        ev = events[test]
        xt, yt = ev["Xr"], ev["y"]
        names = [n for n in events if n != test and n != "agra_2024"]
        x_tr = np.concatenate([events[n]["Xr"] for n in names])
        y_tr = np.concatenate([events[n]["y"]  for n in names])

        result = dict(
            training_events=names,
            test_cells=len(yt),
            positive_cells=int(yt.sum()),
            gauge_rise_m=round(float(ev["rise"]), 4),
        )

        area = ev["area"]
        result["cell_area_km2"] = area
        result["rule_note"] = "Height gates and the one-metre margin are exploratory scenarios."
        # Smaller log-distance means closer to the mapped river centreline.
        distance_score = -xt[:, 1]
        result["distance_only"] = dict(
            average_precision=float(average_precision_score(yt, distance_score)),
            area_limited_recall=_area_limited_recall(distance_score, yt, AREA_LIMITS, area))
        terrain_score = None
        for key, cols in [("terrain", 7), ("terrain_and_gauge", 8)]:
            model = RandomForestClassifier(
                **settings["random_forest"], class_weight="balanced",
                random_state=settings["seed"], n_jobs=-1,
            )
            model.fit(x_tr[:, :cols], y_tr)
            score = model.predict_proba(xt[:, :cols])[:, 1]
            if key == "terrain":
                terrain_score = score

            entry = dict(
                average_precision=float(average_precision_score(yt, score)),
                roc_auc=float(roc_auc_score(yt, score)),
                cutoff_sweep=_area_at_cutoffs(score, yt, CUTOFFS, area),
                area_limited_recall=_area_limited_recall(score, yt, AREA_LIMITS, area),
            )

            # Full terrain-cluster breakdown only for the benchmark event
            # (avoid leaking label information from training events at this stage).
            if test == "agra_2024":
                entry["screen_at_half"] = dict(
                    threshold=0.5,
                    hits=int(np.sum((score >= 0.5) & (yt == 1))),
                    false_alarms=int(np.sum((score >= 0.5) & (yt == 0))),
                    missed=int(np.sum((score < 0.5) & (yt == 1))),
                    correct_negatives=int(np.sum((score < 0.5) & (yt == 0))),
                )
                entry["false_alarm_terrain"] = _terrain_cluster_summary(
                    score, yt, xt[:, :7], cutoff=0.5
                )

            result[key] = entry

        # Formal comparison of simple river-level & terrain rules vs terrain model
        rel_h = xt[:, 0]
        rise = ev["rise"]
        result["rules_comparison"] = {
            "terrain_rf_05": _evaluate_rule(terrain_score >= 0.5, yt, area),
            "pure_river_level_rule": _evaluate_rule(rel_h <= rise, yt, area),
            "pure_river_level_margin_1m": _evaluate_rule(rel_h <= (rise + 1.0), yt, area),
            "gated_terrain_rule": _evaluate_rule((terrain_score >= 0.5) & (rel_h <= rise), yt, area),
            "gated_terrain_margin_1m": _evaluate_rule((terrain_score >= 0.5) & (rel_h <= (rise + 1.0)), yt, area),
        }

        results[test] = result

    target = regional / "event-held-out-gauge-comparison.json"
    target.write_text(json.dumps(results, indent=2))

    # --- Human-readable summary ---
    print("=" * 70)
    print("CROSS-EVENT MODEL COMPARISON (terrain vs terrain+gauge)")
    print("=" * 70)
    for ev_name, res in results.items():
        marker = "  *** BENCHMARK — do not retrain on this ***" if ev_name == "agra_2024" else ""
        print(f"\n{'─' * 60}")
        print(f"  Event: {ev_name}  |  gauge rise: {res['gauge_rise_m']:+.3f} m{marker}")
        print(f"  Cells: {res['test_cells']:,}  |  positives: {res['positive_cells']:,}")
        for key in ("terrain", "terrain_and_gauge"):
            m = res[key]
            print(f"\n  [{key}]")
            print(f"    AP={m['average_precision']:.4f}  ROC-AUC={m['roc_auc']:.4f}")
            print(f"    Cutoff sweep (threshold → flagged km² | hits | recall):")
            for row in m["cutoff_sweep"]:
                print(f"      {row['threshold']:.2f}  →  {row['flagged_km2']:8.2f} km²"
                      f"  |  {row['hits']:4d} hits / {res['positive_cells']} "
                      f"(recall {row['recall']:.3f})")
            print(f"    Area-limited recall:")
            for row in m["area_limited_recall"]:
                t = row["threshold"] if row["threshold"] is not None else "—"
                print(f"      ≤{row['area_limit_km2']:5.1f} km²  →  "
                      f"cutoff {t}  |  {row['flagged_km2']:.2f} km² flagged  |  "
                      f"recall {row['recall']:.3f}")
        if "false_alarm_terrain" in res.get("terrain", {}):
            print("\n  Terrain cluster summary at 0.5 (terrain model, agra_2024):")
            for group, vals in res["terrain"]["false_alarm_terrain"].items():
                if vals:
                    print(f"    {group:16s}: n={vals['n']:6,}  "
                          f"rel_ht={vals['median_rel_height_m']:+6.2f} m  "
                          f"log_dist={vals['median_log_distance']:.3f}  "
                          f"drain_dens={vals['median_drainage_density']:.4f}")

        if "rules_comparison" in res:
            print("\n  Physical & Gated Rules vs Existing Terrain Model:")
            print(f"    {'Rule':28s} | {'Flagged':11s} | {'Hits':10s} | {'FA':8s} | {'Recall':7s} | {'Precision':9s} | {'F1':6s}")
            print(f"    {'-'*92}")
            for rname, r in res["rules_comparison"].items():
                print(f"    {rname:28s} | {r['flagged_km2']:7.2f} km2 | {r['hits']:4d}/{res['positive_cells']} | {r['false_alarms']:8d} | {r['recall']:7.3f} | {r['precision']:9.4f} | {r['f1']:6.4f}")
    print("\n" + "=" * 70)
    print(f"Written → {target}")


if __name__ == "__main__":
    main()
