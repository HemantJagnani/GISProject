"""
Advanced Machine Learning Benchmark & Spatial Diagnostics.
1. Trains Logistic Regression, Random Forest, and HistGradientBoosting on Agra (Yamuna Middle).
2. Evaluates Feature Importance (Mean Decrease in Impurity / Gini).
3. Tests Out-of-Sample Transferability to Kalpi (Yamuna Lower).
4. Generates Full-Grid Random Forest Flood Probability rasters for both Agra and Kalpi.
5. Generates a 4-Class Spatial Confusion Matrix Raster (Hit, Miss, False Alarm, Correct Rejection).
6. Dynamically saves benchmark metrics to advanced_ml_benchmark_results.json.
"""
import json
from pathlib import Path
import numpy as np
from osgeo import gdal, ogr, osr
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier, HistGradientBoostingClassifier
from sklearn.metrics import roc_curve, auc
from sklearn.metrics import average_precision_score, precision_recall_curve
from sklearn.inspection import partial_dependence

gdal.UseExceptions()

root = Path(__file__).resolve().parents[1]
regional = root / "regional"
pilot = root / "pilot-data"

def read(path):
    ds = gdal.Open(str(path))
    band = ds.GetRasterBand(1).ReadAsArray().astype(float)
    nd = ds.GetRasterBand(1).GetNoDataValue()
    if nd is not None:
        band[band == nd] = np.nan
    return band

def river_relative_height(height, distance):
    reference = height[np.isfinite(height) & (distance >= 0) & (distance <= 100)]
    if reference.size == 0:
        raise ValueError("Reach has no valid height measurements within 100 m of the river")
    return height - np.median(reference)


def load_dataset(folder, prefix, is_kalpi=False):
    h = read(folder / f"{prefix}elevation.tif")
    d = read(folder / f"{prefix}river-distance-metres.tif")
    s = read(folder / f"{prefix}slope-degrees.tif")
    w = read(folder / f"{prefix}wetness.tif")
    f = read(folder / f"{prefix}flow.tif")
    
    prefix_reg = "kalpi-" if is_kalpi else "agra-"
    up = read(regional / f"{prefix_reg}upstream-hectares.tif")
    dd = read(regional / f"{prefix_reg}drainage-km-per-km2.tif")

    X = np.stack([
        river_relative_height(h, d),
        np.log1p(np.maximum(d, 0)),
        np.log1p(np.maximum(s, 0)),
        w,
        np.log1p(np.abs(f)),
        np.log1p(np.maximum(up, 0)),
        dd
    ], axis=-1)

    feature_names = [
        "Height relative to reach river median (m)",
        "Log(Distance)",
        "Log(Slope)",
        "Topographic Wetness (TWI)",
        "Log(|Flow|)",
        "Log(Upstream Drainage ha)",
        "Drainage Density"
    ]

    return X, feature_names

def train_and_benchmark():
    settings = json.loads(Path(__file__).with_name("model-settings.json").read_text())
    seed = settings["seed"]
    print("Loading Agra Training Data...", flush=True)
    X_agra, feat_names = load_dataset(pilot, "agra-pilot-", is_kalpi=False)
    agra_labels = read(pilot / "agra-possible-new-water.tif")
    keep_a = np.isfinite(X_agra).all(axis=-1) & np.isin(agra_labels, [0, 1])
    pos_a = agra_labels == 1
    y_all = pos_a[keep_a].astype(int)
    X_all = X_agra[keep_a]

    print(f"Total Candidate Cells in Agra: {len(y_all)} (Flooded={y_all.sum()}, Non-Flooded={len(y_all) - y_all.sum()})", flush=True)

    # Balanced stratified sample (8:1 negative-to-positive ratio)
    rng = np.random.default_rng(seed)
    pos_idx = np.where(y_all == 1)[0]
    neg_idx = np.where(y_all == 0)[0]
    sampled_neg_idx = rng.choice(neg_idx, size=min(len(neg_idx), len(pos_idx) * settings["background_to_positive_ratio"]), replace=False)
    train_idx = np.concatenate([pos_idx, sampled_neg_idx])
    rng.shuffle(train_idx)

    X_train = X_all[train_idx]
    y_train = y_all[train_idx]
    print(f"Training Sample Count: {len(y_train)} ({y_train.sum()} pos, {len(y_train) - y_train.sum()} neg)", flush=True)

    # Standard scaling for linear baseline
    mean = X_train.mean(axis=0)
    scale = np.maximum(X_train.std(axis=0), 1e-6)
    X_train_scaled = (X_train - mean) / scale

    # Train Models
    print("\n--- Training Machine Learning Classifiers on Agra ---", flush=True)
    print("1. Fitting Logistic Regression (7-factor)...", flush=True)
    lr = LogisticRegression(class_weight='balanced', max_iter=1000, random_state=seed)
    lr.fit(X_train_scaled, y_train)

    print("2. Fitting Random Forest...", flush=True)
    rf = RandomForestClassifier(**settings["random_forest"], class_weight='balanced', random_state=seed, n_jobs=-1)
    rf.fit(X_train, y_train)

    print("3. Fitting Histogram Gradient Boosting (GBDT)...", flush=True)
    gb = HistGradientBoostingClassifier(**settings["gradient_boosting"], random_state=seed)
    gb.fit(X_train, y_train)

    # Choose the operating point from geographically separated Agra predictions.
    columns = np.where(keep_a)[1]
    oof = np.full(len(y_all), np.nan)
    for block in np.array_split(np.arange(X_agra.shape[1]), settings["spatial_folds"]):
        held = (columns >= block[0]) & (columns <= block[-1])
        outside = (columns[train_idx] < block[0]-settings["buffer_columns"]) | (columns[train_idx] > block[-1]+settings["buffer_columns"])
        fold = RandomForestClassifier(**rf.get_params())
        fold.fit(X_train[outside], y_train[outside])
        oof[held] = fold.predict_proba(X_all[held])[:, 1]
    assert np.isfinite(oof).all()
    # Optimise precision and recall together at the observed Agra prevalence.
    precision, recall, thresholds = precision_recall_curve(y_all, oof.astype(np.float32))
    f1 = 2 * precision[:-1] * recall[:-1] / np.maximum(precision[:-1] + recall[:-1], 1e-12)
    opt_th = float(thresholds[np.argmax(f1)])

    grid_a = gdal.Open(str(pilot/'agra-pilot-elevation.tif'))
    held_scores = np.full(keep_a.shape, -9999, dtype=np.float32)
    held_scores[keep_a] = oof
    ds = gdal.GetDriverByName('GTiff').Create(str(pilot/'agra-ml-held-out-score.tif'),grid_a.RasterXSize,grid_a.RasterYSize,1,gdal.GDT_Float32,options=['COMPRESS=DEFLATE'])
    ds.SetGeoTransform(grid_a.GetGeoTransform())
    ds.SetProjection(grid_a.GetProjection())
    ds.GetRasterBand(1).SetNoDataValue(-9999)
    ds.GetRasterBand(1).WriteArray(held_scores)
    ds = None

    # Save numerical response curves for the exact fitted benchmark forest.
    curves = {}
    for i, name in enumerate(feat_names):
        response = partial_dependence(rf, X_train[::20], [i], grid_resolution=20)
        curves[name] = dict(grid=response['grid_values'][0].tolist(), score=response['average'][0].tolist())
    (root/'exposure'/'xai_physical_response_curves.json').write_text(json.dumps(curves, indent=2))

    # Feature Importance (Gini / MDI)
    print("\n--- Random Forest Feature Importance (MDI) ---", flush=True)
    rf_importances = dict(zip(feat_names, [float(v) for v in rf.feature_importances_]))
    for f, imp in sorted(rf_importances.items(), key=lambda x: x[1], reverse=True):
        print(f"  • {f:28s}: {imp * 100:5.2f}%", flush=True)

    # In-Sample Agra AUC
    preds_agra_in = {
        "Random Forest": rf.predict_proba(X_train)[:, 1],
        "Logistic Regression": lr.decision_function(X_train_scaled),
        "HistGradientBoosting (GBDT)": gb.predict_proba(X_train)[:, 1],
        "River Distance Alone": -X_train[:, 1]
    }
    agra_aucs = {}
    for name, p in preds_agra_in.items():
        fpr, tpr, _ = roc_curve(y_train, p)
        agra_aucs[name] = round(float(auc(fpr, tpr)), 4)

    # Load Kalpi Holdout Data
    print("\n--- Loading Kalpi Holdout Reach for Out-of-Sample Testing ---", flush=True)
    X_kalpi, _ = load_dataset(regional, "kalpi-", is_kalpi=True)
    k_fl = read(regional / "kalpi-possible-new-water.tif")
    grid_k = gdal.Open(str(regional / "kalpi-elevation.tif"))

    area_mem = gdal.GetDriverByName('MEM').Create('', grid_k.RasterXSize, grid_k.RasterYSize, 1, gdal.GDT_Byte)
    area_mem.SetGeoTransform(grid_k.GetGeoTransform())
    area_mem.SetProjection(grid_k.GetProjection())
    poly_k = ogr.Open(str(regional / "kalpi-holdout.geojson"))
    gdal.RasterizeLayer(area_mem, [1], poly_k.GetLayer(), burn_values=[1])
    inside_k = area_mem.ReadAsArray().astype(bool)

    keep_k = inside_k & np.isfinite(X_kalpi).all(axis=-1) & np.isin(k_fl, [0, 1])
    y_test = (k_fl[keep_k] == 1).astype(int)
    X_test = X_kalpi[keep_k]
    X_test_scaled = (X_test - mean) / scale

    print(f"Kalpi Test Samples: {len(y_test)} (Flooded={y_test.sum()}, Dry={len(y_test) - y_test.sum()})", flush=True)

    # Evaluate Models on Kalpi
    preds_kalpi = {
        "Random Forest": rf.predict_proba(X_test)[:, 1],
        "HistGradientBoosting (GBDT)": gb.predict_proba(X_test)[:, 1],
        "Logistic Regression": lr.decision_function(X_test_scaled),
        "River Distance Alone": -X_test[:, 1]
    }

    kalpi_aucs = {}
    for name, p in preds_kalpi.items():
        fpr, tpr, _ = roc_curve(y_test, p)
        score_auc = round(float(auc(fpr, tpr)), 4)
        kalpi_aucs[name] = score_auc
        print(f"  -> {name:30s} Kalpi Holdout AUC: {score_auc:.4f}", flush=True)

    # AHP comparison
    k_ahp = read(regional / "kalpi-agra-ahp-score.tif")
    fpr_ahp, tpr_ahp, _ = roc_curve(y_test, k_ahp[keep_k])
    kalpi_aucs["Fixed 5-Factor AHP"] = round(float(auc(fpr_ahp, tpr_ahp)), 4)
    print(f"  -> {'Fixed 5-Factor AHP':30s} Kalpi Holdout AUC: {kalpi_aucs['Fixed 5-Factor AHP']:.4f}", flush=True)

    # 1. Full-Grid Prediction for Kalpi
    print("\nGenerating Full-Grid Random Forest Susceptibility Raster for Kalpi...", flush=True)
    valid_kalpi_full = inside_k & np.isfinite(X_kalpi).all(axis=-1)
    rf_prob_grid = np.full(X_kalpi.shape[:2], np.nan, dtype=np.float32)
    rf_prob_grid[valid_kalpi_full] = rf.predict_proba(X_kalpi[valid_kalpi_full])[:, 1]

    rf_out_path = regional / "kalpi-random-forest-prob.tif"
    drv = gdal.GetDriverByName('GTiff')
    ds_out = drv.Create(str(rf_out_path), grid_k.RasterXSize, grid_k.RasterYSize, 1, gdal.GDT_Float32, options=['COMPRESS=DEFLATE'])
    ds_out.SetGeoTransform(grid_k.GetGeoTransform())
    ds_out.SetProjection(grid_k.GetProjection())
    ds_out.GetRasterBand(1).SetNoDataValue(-9999)
    ds_out.GetRasterBand(1).WriteArray(np.where(np.isfinite(rf_prob_grid), rf_prob_grid, -9999))
    ds_out = None
    print(f"Saved {rf_out_path.name} ({Path(rf_out_path).stat().st_size:,} bytes)", flush=True)

    # 2. Full-Grid Prediction for Agra
    print("Generating Full-Grid Random Forest Susceptibility Raster for Agra...", flush=True)
    grid_a = gdal.Open(str(pilot / "agra-pilot-elevation.tif"))
    valid_agra_full = np.isfinite(X_agra).all(axis=-1)
    agra_rf_prob = np.full(X_agra.shape[:2], np.nan, dtype=np.float32)
    agra_rf_prob[valid_agra_full] = rf.predict_proba(X_agra[valid_agra_full])[:, 1]

    agra_rf_out = pilot / "agra-random-forest-prob.tif"
    ds_a_out = drv.Create(str(agra_rf_out), grid_a.RasterXSize, grid_a.RasterYSize, 1, gdal.GDT_Float32, options=['COMPRESS=DEFLATE'])
    ds_a_out.SetGeoTransform(grid_a.GetGeoTransform())
    ds_a_out.SetProjection(grid_a.GetProjection())
    ds_a_out.GetRasterBand(1).SetNoDataValue(-9999)
    ds_a_out.GetRasterBand(1).WriteArray(np.where(np.isfinite(agra_rf_prob), agra_rf_prob, -9999))
    ds_a_out = None
    print(f"Saved {agra_rf_out.name} ({Path(agra_rf_out).stat().st_size:,} bytes)", flush=True)

    # 3. Spatial Confusion Matrix (Residuals) Raster for Kalpi
    print("Generating Spatial Confusion Matrix (Residuals) Raster...", flush=True)
    confusion_grid = np.zeros(X_kalpi.shape[:2], dtype=np.uint8)
    is_pred_water = (rf_prob_grid.astype(float) >= np.float32(opt_th))
    is_obs_water = (k_fl == 1)
    is_obs_dry = (k_fl == 0)

    confusion_grid[keep_k & is_pred_water & is_obs_water] = 1 # TP (Hit)
    confusion_grid[keep_k & (~is_pred_water) & is_obs_dry] = 2 # TN (Correct Rejection)
    confusion_grid[keep_k & is_pred_water & is_obs_dry] = 3 # FP (False Alarm)
    confusion_grid[keep_k & (~is_pred_water) & is_obs_water] = 4 # FN (Miss)

    conf_path = regional / "kalpi-spatial-confusion-matrix.tif"
    ds_conf = drv.Create(str(conf_path), grid_k.RasterXSize, grid_k.RasterYSize, 1, gdal.GDT_Byte, options=['COMPRESS=DEFLATE'])
    ds_conf.SetGeoTransform(grid_k.GetGeoTransform())
    ds_conf.SetProjection(grid_k.GetProjection())
    ds_conf.GetRasterBand(1).SetNoDataValue(0)
    ds_conf.GetRasterBand(1).WriteArray(confusion_grid)
    ds_conf = None
    print(f"Saved {conf_path.name}", flush=True)

    tp = int(np.sum(confusion_grid == 1))
    tn = int(np.sum(confusion_grid == 2))
    fp = int(np.sum(confusion_grid == 3))
    fn = int(np.sum(confusion_grid == 4))

    print(f"  • True Positives (Hits): {tp} cells (Sensitivity: {tp/(tp+fn)*100:.1f}%)")
    print(f"  • True Negatives (Correct Rejections): {tn} cells (Specificity: {tn/(tn+fp)*100:.1f}%)")
    print(f"  • False Positives (False Alarms): {fp} cells")
    print(f"  • False Negatives (Misses): {fn} cells")

    assert tp + tn + fp + fn == len(y_test)
    results = {}
    for name, cols in [('terrain',[0,2,3,4]),('plus_distance',[0,1,2,3,4]),('plus_upstream',[0,1,2,3,4,5]),('full',list(range(7)))]:
        model = rf if len(cols)==7 else RandomForestClassifier(**rf.get_params()).fit(X_train[:,cols],y_train)
        scores = model.predict_proba(X_test[:,cols])[:,1]
        fx,tx,_ = roc_curve(y_test,scores)
        results[name] = dict(roc_auc=float(auc(fx,tx)),average_precision=float(average_precision_score(y_test,scores)))
    (regional/'ablation_study_results.json').write_text(json.dumps(results,indent=2))
    # Save Dynamic Benchmark Results JSON
    out_json = regional / "advanced_ml_benchmark_results.json"
    with open(out_json, 'w') as f:
        json.dump({
            "rf_feature_importance": rf_importances,
            "agra_in_sample_auc": agra_aucs,
            "kalpi_holdout_auc": kalpi_aucs,
            "settings": settings,
            "threshold_source": "maximum F1 on Agra buffered spatial out-of-fold predictions",
            "positive_prevalence": float(y_test.mean()),
            "average_precision": {k:float(average_precision_score(y_test,v)) for k,v in preds_kalpi.items()},
            "optimal_decision_threshold": opt_th,
            "confusion_matrix": {
                "true_positives": tp,
                "true_negatives": tn,
                "false_positives": fp,
                "false_negatives": fn,
                "sensitivity": round(float(tp / (tp + fn)), 4) if (tp + fn) > 0 else 0.0,
                "specificity": round(float(tn / (tn + fp)), 4) if (tn + fp) > 0 else 0.0
            },
            "training_samples": int(len(y_train)),
            "testing_samples": int(len(y_test))
        }, f, indent=2)
    print(f"Saved benchmark results -> {out_json.name}\n")

if __name__ == '__main__':
    train_and_benchmark()


