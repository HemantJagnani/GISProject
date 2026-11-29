"""Compare frozen terrain scores and measured gauge changes across Kalpi events."""
import json
from pathlib import Path
import numpy as np
from osgeo import gdal, ogr
from sklearn.metrics import roc_curve, auc, average_precision_score, precision_recall_curve

root = Path(__file__).resolve().parents[1]
regional = root / "regional"
event_2022_dir = regional / "event-2022"

def load_raster(path):
    ds = gdal.Open(str(path))
    arr = ds.GetRasterBand(1).ReadAsArray().astype(float)
    nd = ds.GetRasterBand(1).GetNoDataValue()
    if nd is not None:
        arr[arr == nd] = np.nan
    return arr

def analyze_events():
    print("==================================================================")
    print("    STAGE-AWARE & MULTI-TEMPORAL EVENT BENCHMARK (2023 vs 2022)   ")
    print("==================================================================")

    # 1. Load Data
    grid_k = gdal.Open(str(regional / "kalpi-elevation.tif"))
    rf_scores = load_raster(regional / "kalpi-random-forest-prob.tif")
    water_2023 = load_raster(regional / "kalpi-possible-new-water.tif")
    water_2022 = load_raster(event_2022_dir / "kalpi-possible-new-water.tif")
    dist = load_raster(regional / "kalpi-river-distance-metres.tif")
    elev = load_raster(regional / "kalpi-elevation.tif")

    # Rasterize holdout boundary
    area_mem = gdal.GetDriverByName('MEM').Create('', grid_k.RasterXSize, grid_k.RasterYSize, 1, gdal.GDT_Byte)
    area_mem.SetGeoTransform(grid_k.GetGeoTransform())
    area_mem.SetProjection(grid_k.GetProjection())
    poly_k = ogr.Open(str(regional / "kalpi-holdout.geojson"))
    gdal.RasterizeLayer(area_mem, [1], poly_k.GetLayer(), burn_values=[1])
    inside_k = area_mem.ReadAsArray().astype(bool)

    # Valid evaluation masks
    keep_2023 = inside_k & np.isfinite(rf_scores) & (rf_scores >= 0) & np.isin(water_2023, [0, 1])
    keep_2022 = inside_k & np.isfinite(rf_scores) & (rf_scores >= 0) & np.isin(water_2022, [0, 1])

    y_2023 = (water_2023[keep_2023] == 1).astype(int)
    s_2023 = rf_scores[keep_2023]
    d_2023 = dist[keep_2023]

    y_2022 = (water_2022[keep_2022] == 1).astype(int)
    s_2022 = rf_scores[keep_2022]
    d_2022 = dist[keep_2022]

    # Metrics 2023
    fpr_23, tpr_23, _ = roc_curve(y_2023, s_2023)
    auc_23 = float(auc(fpr_23, tpr_23))
    pr_auc_23 = float(average_precision_score(y_2023, s_2023))

    fpr_d23, tpr_d23, _ = roc_curve(y_2023, -d_2023)
    auc_d23 = float(auc(fpr_d23, tpr_d23))

    # Metrics 2022
    fpr_22, tpr_22, _ = roc_curve(y_2022, s_2022)
    auc_22 = float(auc(fpr_22, tpr_22))
    pr_auc_22 = float(average_precision_score(y_2022, s_2022))

    fpr_d22, tpr_d22, _ = roc_curve(y_2022, -d_2022)
    auc_d22 = float(auc(fpr_d22, tpr_d22))

    # Evaluate at Agra-calibrated threshold (tau = 0.8236)
    tau_agra = float(json.loads((regional / "advanced_ml_benchmark_results.json").read_text())["optimal_decision_threshold"])
    p23 = s_2023 >= tau_agra
    tp_23 = int((p23 & (y_2023 == 1)).sum())
    fp_23 = int((p23 & (y_2023 == 0)).sum())
    tn_23 = int((~p23 & (y_2023 == 0)).sum())
    fn_23 = int((~p23 & (y_2023 == 1)).sum())

    p22 = s_2022 >= tau_agra
    tp_22 = int((p22 & (y_2022 == 1)).sum())
    fp_22 = int((p22 & (y_2022 == 0)).sum())
    tn_22 = int((~p22 & (y_2022 == 0)).sum())
    fn_22 = int((~p22 & (y_2022 == 1)).sum())

    # Optimal F1 threshold for August 2022 (pluvial/backwater mode)
    prec_22, rec_22, th_22 = precision_recall_curve(y_2022, s_2022.astype(np.float32))
    f1_22 = 2 * prec_22[:-1] * rec_22[:-1] / np.maximum(prec_22[:-1] + rec_22[:-1], 1e-12)
    tau_22_opt = float(th_22[np.argmax(f1_22)])

    p22_opt = s_2022 >= tau_22_opt
    tp_22_opt = int((p22_opt & (y_2022 == 1)).sum())
    fp_22_opt = int((p22_opt & (y_2022 == 0)).sum())
    tn_22_opt = int((~p22_opt & (y_2022 == 0)).sum())
    fn_22_opt = int((~p22_opt & (y_2022 == 1)).sum())

    print(f"\n[July 2023 Event - Fluvial Overtopping]:")
    print(f"  • Candidate Flood Extent : {y_2023.sum() * 0.09:.2f} ha ({y_2023.sum()} cells)")
    print(f"  • Mean River Distance    : {np.mean(d_2023[y_2023 == 1]):.1f} m")
    print(f"  • Random Forest ROC-AUC  : {auc_23:.4f} (Distance: {auc_d23:.4f})")
    print(f"  • PR-AUC (Avg Precision) : {pr_auc_23:.4f} (Prevalence: {y_2023.mean():.4f})")
    print(f"  • Recall at tau=0.8236   : {tp_23 / (tp_23 + fn_23) * 100:.1f}% ({tp_23}/{tp_23+fn_23})")
    print(f"  • Specificity            : {tn_23 / (tn_23 + fp_23) * 100:.1f}% ({tn_23}/{tn_23+fp_23})")
    print(f"  • False Alarms           : {fp_23}")

    print(f"\n[August 2022 Event - Pluvial/Backwater Ponding]:")
    print(f"  • Candidate Flood Extent : {y_2022.sum() * 0.09:.2f} ha ({y_2022.sum()} cells)")
    print(f"  • Mean River Distance    : {np.mean(d_2022[y_2022 == 1]):.1f} m (Outer floodplain)")
    print(f"  • Random Forest ROC-AUC  : {auc_22:.4f} (Distance: {auc_d22:.4f})")
    print(f"  • PR-AUC (Avg Precision) : {pr_auc_22:.4f} (Prevalence: {y_2022.mean():.4f})")
    print(f"  • Recall at tau=0.8236   : {tp_22 / (tp_22 + fn_22) * 100:.1f}% ({tp_22}/{tp_22+fn_22})")
    print(f"  • False Alarms           : {fp_22}")
    print(f"  • Adaptive tau ({tau_22_opt:.4f}) Recall: {tp_22_opt / (tp_22_opt + fn_22_opt) * 100:.1f}% ({tp_22_opt}/{tp_22_opt+fn_22_opt})")

    results = {
        "july_2023_event": {
            "flood_mode": "Fluvial main-stem riverbank overtopping",
            "candidate_hectares": round(float(y_2023.sum() * 0.09), 2),
            "flooded_cells": int(y_2023.sum()),
            "mean_river_distance_m": round(float(np.mean(d_2023[y_2023 == 1])), 1),
            "rf_roc_auc": round(auc_23, 4),
            "distance_roc_auc": round(auc_d23, 4),
            "pr_auc": round(pr_auc_23, 4),
            "prevalence": round(float(y_2023.mean()), 5),
            "at_agra_threshold_0_8236": {
                "tp": tp_23, "fp": fp_23, "tn": tn_23, "fn": fn_23,
                "recall": round(float(tp_23 / (tp_23 + fn_23)), 4),
                "specificity": round(float(tn_23 / (tn_23 + fp_23)), 4),
                "precision": round(float(tp_23 / (tp_23 + fp_23)), 4)
            }
        },
        "august_2022_event": {
            "flood_mode": "Mid-monsoon pluvial ponding and tributary backwater",
            "candidate_hectares": round(float(y_2022.sum() * 0.09), 2),
            "flooded_cells": int(y_2022.sum()),
            "mean_river_distance_m": round(float(np.mean(d_2022[y_2022 == 1])), 1),
            "rf_roc_auc": round(auc_22, 4),
            "distance_roc_auc": round(auc_d22, 4),
            "pr_auc": round(pr_auc_22, 4),
            "prevalence": round(float(y_2022.mean()), 5),
            "at_agra_threshold_0_8236": {
                "tp": tp_22, "fp": fp_22, "tn": tn_22, "fn": fn_22,
                "recall": round(float(tp_22 / (tp_22 + fn_22)), 4),
                "specificity": round(float(tn_22 / (tn_22 + fp_22)), 4),
                "precision": round(float(tp_22 / (tp_22 + fp_22)), 4)
            },
            "at_adaptive_threshold": {
                "threshold": round(tau_22_opt, 4),
                "tp": tp_22_opt, "fp": fp_22_opt, "tn": tn_22_opt, "fn": fn_22_opt,
                "recall": round(float(tp_22_opt / (tp_22_opt + fn_22_opt)), 4),
                "specificity": round(float(tn_22_opt / (tn_22_opt + fp_22_opt)), 4),
                "precision": round(float(tp_22_opt / (tp_22_opt + fp_22_opt)), 4)
            }
        },
    }

    matches = json.loads((regional / "gauge-scene-matches.json").read_text())["matches"]
    for year, key in [(2023, "july_2023_event"), (2022, "august_2022_event")]:
        pair = sorted((m for m in matches if m["station"] == "006-LYDAGR"
                       and m["pass_ist"].startswith(str(year))), key=lambda m: m["pass_ist"])
        before, during = pair
        results[key]["measured_gauge_change_m"] = round(during["level_m"] - before["level_m"], 2)
        results[key].pop("flood_mode", None)
    results["interpretation"] = ("Gauge changes describe the two observed events. "
                                 "The adaptive cutoff was fitted to the 2022 labels and is exploratory.")
    out_file = regional / "multi_event_benchmark_results.json"
    with open(out_file, 'w') as f:
        json.dump(results, f, indent=2)
    print(f"\nSaved Multi-Event Benchmark Results -> {out_file.name}")

if __name__ == '__main__':
    analyze_events()
