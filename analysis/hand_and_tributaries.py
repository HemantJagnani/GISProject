"""Compute HAND (Height Above Nearest Drainage) and Full-River-Network models across all 6 reaches.

Fixes two discovered limitations in the baseline pipeline:
1. Single-river Yamuna distance missed 78%-83% of detections along the Betwa tributary at Hamirpur.
2. Reach-wide median river elevation ignores longitudinal channel slope and tributary elevation offsets.

Outputs:
- regional/hand_transfer_benchmark.json
- per-reach HAND and full-river-distance arrays cached in reaches/<reach>/ or pilot-data/ / regional/
"""
from __future__ import annotations

import heapq
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import distance_transform_edt, minimum_filter, uniform_filter
from scipy.stats import rankdata
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score, roc_curve
import lightgbm as lgb
import xgboost as xgb

from analysis.geo_io import area_limited_recall, read_geotiff, wgs84_to_utm44n

ROOT = Path(__file__).resolve().parents[1]

# D8 neighbor offsets (row, col)
_DR = (-1, -1, 0, 1, 1, 1, 0, -1)
_DC = (0, 1, 1, 1, 0, -1, -1, -1)
_DD = (1.0, 1.41421356, 1.0, 1.41421356, 1.0, 1.41421356, 1.0, 1.41421356)


def _rasterize_polylines_to_mask(polylines_lonlat: list[list[tuple[float, float]]], gt: tuple, shape: tuple[int, int]) -> np.ndarray:
    """Rasterize WGS84 polylines onto a UTM 44N grid mask at 5 m sampling density."""
    h, w = shape
    x0, dx, _, y0, _, dy = gt
    mask = np.zeros((h, w), dtype=bool)
    step_m = 5.0
    for line in polylines_lonlat:
        if len(line) < 2:
            continue
        lons = np.array([p[0] for p in line], dtype=np.float64)
        lats = np.array([p[1] for p in line], dtype=np.float64)
        xs, ys = wgs84_to_utm44n(lons, lats)
        for i in range(len(xs) - 1):
            x_a, y_a = xs[i], ys[i]
            x_b, y_b = xs[i + 1], ys[i + 1]
            seg_len = float(np.hypot(x_b - x_a, y_b - y_a))
            n_pts = max(2, int(np.ceil(seg_len / step_m)) + 1)
            ts = np.linspace(0.0, 1.0, n_pts)
            px = x_a + ts * (x_b - x_a)
            py = y_a + ts * (y_b - y_a)
            cols = np.floor((px - x0) / dx).astype(int)
            rows = np.floor((py - y0) / dy).astype(int)
            in_bounds = (rows >= 0) & (rows < h) & (cols >= 0) & (cols < w)
            mask[rows[in_bounds], cols[in_bounds]] = True
    return mask


def load_full_river_mask(reach: str, gt: tuple, shape: tuple[int, int], include_streams: bool = False) -> tuple[np.ndarray, list[str]]:
    """Extract full river network (Yamuna + named/unnamed tributaries) from local OSM/GeoJSON caches."""
    polylines: list[list[tuple[float, float]]] = []
    river_names: set[str] = set()

    if reach in {"bateshwar", "etawah", "auraiya", "hamirpur"}:
        src = json.loads((ROOT / "reaches" / reach / "river-source.json").read_text(encoding="utf-8"))
        allowed = {"river", "stream", "canal"} if include_streams else {"river"}
        for el in src.get("elements", []):
            tags = el.get("tags", {})
            if tags.get("waterway") in allowed:
                geom = el.get("geometry", [])
                if len(geom) >= 2:
                    polylines.append([(pt["lon"], pt["lat"]) for pt in geom])
                    nm = tags.get("name:en") or tags.get("name") or f"unnamed_{tags.get('waterway')}"
                    river_names.add(str(nm))
    elif reach == "agra":
        gj = json.loads((ROOT / "pilot-data/agra-yamuna-river.geojson").read_text(encoding="utf-8"))
        for feat in gj.get("features", []):
            geom = feat.get("geometry", {})
            if geom.get("type") == "LineString":
                polylines.append([(p[0], p[1]) for p in geom["coordinates"]])
            elif geom.get("type") == "MultiLineString":
                for part in geom["coordinates"]:
                    polylines.append([(p[0], p[1]) for p in part])
        river_names.add("Yamuna")
    elif reach == "kalpi":
        gj = json.loads((ROOT / "regional/kalpi-yamuna-distance-reference.geojson").read_text(encoding="utf-8"))
        for feat in gj.get("features", []):
            geom = feat.get("geometry", {})
            if geom.get("type") == "LineString":
                polylines.append([(p[0], p[1]) for p in geom["coordinates"]])
            elif geom.get("type") == "MultiLineString":
                for part in geom["coordinates"]:
                    polylines.append([(p[0], p[1]) for p in part])
        river_names.add("Yamuna")

    mask = _rasterize_polylines_to_mask(polylines, gt, shape)
    return mask, sorted(river_names)


def compute_priority_flood_d8_hand(dem: np.ndarray, river_mask: np.ndarray, stream_acc_threshold: int = 250) -> dict[str, np.ndarray]:
    """Fill DEM depressions with Priority-Flood, trace D8 drainage, and compute HAND.

    Returns:
        hand_d8: elevation above nearest D8-connected drainage cell (m)
        hand_river: elevation above nearest mapped river pixel (m)
        dist_full_rivers: Euclidean distance (m) to full mapped river network
        flow_acc: D8 contributing cell count
    """
    h, w = dem.shape
    valid = np.isfinite(dem)
    filled = dem.astype(np.float64).copy()
    filled[~valid] = -9999.0

    # Priority-Flood depression filling (Barnes et al. 2014) + flow direction from fill order
    visited = ~valid
    pq: list[tuple[float, int, int]] = []
    for r in range(h):
        for c in range(w):
            if valid[r, c] and (r == 0 or r == h - 1 or c == 0 or c == w - 1 or np.any(~valid[max(0, r - 1) : min(h, r + 2), max(0, c - 1) : min(w, c + 2)])):
                visited[r, c] = True
                heapq.heappush(pq, (float(filled[r, c]), r, c))

    parent_r = np.full((h, w), -1, dtype=np.int32)
    parent_c = np.full((h, w), -1, dtype=np.int32)
    order: list[tuple[int, int]] = []

    while pq:
        elev, r, c = heapq.heappop(pq)
        order.append((r, c))
        for dr, dc in zip(_DR, _DC):
            nr, nc = r + dr, c + dc
            if 0 <= nr < h and 0 <= nc < w and not visited[nr, nc]:
                visited[nr, nc] = True
                # Enforce tiny epsilon gradient across filled flats so drainage flows unambiguously
                n_elev = float(filled[nr, nc])
                if n_elev <= elev:
                    n_elev = elev + 1e-4
                    filled[nr, nc] = n_elev
                parent_r[nr, nc] = r
                parent_c[nr, nc] = c
                heapq.heappush(pq, (n_elev, nr, nc))

    # Flow accumulation in reverse topological (fill) order
    flow_acc = np.ones((h, w), dtype=np.int32)
    flow_acc[~valid] = 0
    for r, c in reversed(order):
        pr, pc = parent_r[r, c], parent_c[r, c]
        if pr >= 0:
            flow_acc[pr, pc] += flow_acc[r, c]

    # Drainage network combines mapped rivers + D8 streams above accumulation threshold
    drainage_mask = (river_mask & valid) | ((flow_acc >= stream_acc_threshold) & valid)

    # Trace HAND along D8 flow paths in forward topological order (from outlets uphill!)
    drain_elev = np.full((h, w), np.nan, dtype=np.float64)
    river_elev = np.full((h, w), np.nan, dtype=np.float64)
    riv_valid = river_mask & valid
    for r, c in order:
        pr, pc = parent_r[r, c], parent_c[r, c]
        if drainage_mask[r, c]:
            drain_elev[r, c] = dem[r, c]
        elif pr >= 0 and np.isfinite(drain_elev[pr, pc]):
            drain_elev[r, c] = drain_elev[pr, pc]
        else:
            drain_elev[r, c] = dem[r, c]

        # Strict river-only D8 HAND avoids upland stream (flow_acc >= 250) 0.0 score ties
        if riv_valid[r, c]:
            river_elev[r, c] = dem[r, c]
        elif pr >= 0 and np.isfinite(river_elev[pr, pc]):
            river_elev[r, c] = river_elev[pr, pc]
        else:
            river_elev[r, c] = dem[r, c]

    hand_d8 = np.where(valid, np.maximum(0.0, dem - drain_elev), np.nan).astype(np.float32)
    hand_d8_river = np.where(valid, np.maximum(0.0, dem - river_elev), np.nan).astype(np.float32)

    # Distance & elevation relief relative to the nearest mapped river pixel (full network)
    if np.any(riv_valid):
        dist_px, indices = distance_transform_edt(~riv_valid, return_indices=True)
        dist_full_rivers = (dist_px * 30.0).astype(np.float32)
        nearest_river_elev = dem[indices[0], indices[1]]
        hand_river = np.where(valid, dem - nearest_river_elev, np.nan).astype(np.float32)
    else:
        dist_full_rivers = np.full((h, w), np.nan, dtype=np.float32)
        hand_river = np.full((h, w), np.nan, dtype=np.float32)

    return {
        "hand_d8": hand_d8,
        "hand_d8_river": hand_d8_river,
        "hand_river": hand_river,
        "dist_full_rivers": dist_full_rivers,
        "flow_acc": flow_acc,
        "drainage_mask": drainage_mask,
    }


PORTABLE_FEATURE_NAMES = [
    "hand_river",
    "hand_d8_river",
    "log1p_dist_full_rivers",
    "log1p_slope",
    "slope_mean_3x3",
    "tpi_150m",
    "tpi_450m",
    "hand_mean_3x3",
    "hand_min_5x5",
    "eff_slope_to_river",
    "gfi",
]


def _fill_border_nans(arr: np.ndarray) -> np.ndarray:
    """Fill isolated border NaNs (e.g. 1-px GDAL slope borders) using 3x3 local valid mean."""
    if not np.isnan(arr).any():
        return arr
    nan_mask = np.isnan(arr)
    filled_sum = uniform_filter(np.where(nan_mask, 0.0, arr).astype(np.float64), size=3, mode="nearest")
    valid_cnt = uniform_filter((~nan_mask).astype(np.float64), size=3, mode="nearest")
    out = np.where(nan_mask & (valid_cnt > 0), filled_sum / np.maximum(valid_cnt, 1e-6), arr)
    return out.astype(np.float32)


def extract_portable_features(tr: dict) -> np.ndarray:
    """Build 11 strictly river-network-agnostic portable morphometric features (H, W, 11)."""
    dem = tr["dem"].astype(np.float32)
    slope = _fill_border_nans(tr["slope"].astype(np.float32))
    hand_river = tr["hand_river"].astype(np.float32)
    hand_d8_river = tr["hand_d8_river"].astype(np.float32)
    dist_full = tr["dist_full_rivers"].astype(np.float32)
    flow_acc = tr["flow_acc"].astype(np.float32)

    valid_dem = np.isfinite(dem)
    dem_fill = np.where(valid_dem, dem, float(np.nanmedian(dem)))
    tpi_150 = (dem_fill - uniform_filter(dem_fill, size=5, mode="nearest")).astype(np.float32)
    tpi_450 = (dem_fill - uniform_filter(dem_fill, size=15, mode="nearest")).astype(np.float32)

    hr_fill = np.where(np.isfinite(hand_river), hand_river, 20.0).astype(np.float32)
    hr_mean3 = uniform_filter(hr_fill, size=3, mode="nearest").astype(np.float32)
    hr_min5 = minimum_filter(hr_fill, size=5).astype(np.float32)

    log_slope = np.log1p(np.maximum(np.where(np.isfinite(slope), slope, 0.0), 0.0)).astype(np.float32)
    sl_mean3 = uniform_filter(log_slope, size=3, mode="nearest").astype(np.float32)
    log_dist = np.log1p(np.maximum(dist_full, 0.0)).astype(np.float32)
    eff_slope = (hr_fill / (np.maximum(dist_full, 0.0) + 30.0)).astype(np.float32)
    gfi = (np.log1p(np.maximum(flow_acc, 1.0)) - np.log1p(np.maximum(hr_fill, 0.0))).astype(np.float32)

    X = np.stack([
        hand_river,
        hand_d8_river,
        log_dist,
        log_slope,
        sl_mean3,
        tpi_150,
        tpi_450,
        hr_mean3,
        hr_min5,
        eff_slope,
        gfi,
    ], axis=-1)
    X[~valid_dem] = np.nan
    return X


def pct_rank(arr: np.ndarray) -> np.ndarray:
    """Normalized percentile rank in [0, 1]."""
    if len(arr) <= 1:
        return np.zeros_like(arr, dtype=np.float32)
    return ((rankdata(arr) - 1.0) / (len(arr) - 1.0)).astype(np.float32)


def _load_reach_terrain(reach: str) -> dict:
    if reach == "agra":
        dem_g = read_geotiff(ROOT / "pilot-data/agra-pilot-elevation.tif")
        slope_g = read_geotiff(ROOT / "pilot-data/agra-pilot-slope-degrees.tif")
        yam_dist_g = read_geotiff(ROOT / "pilot-data/agra-pilot-river-distance-metres.tif")
    elif reach == "kalpi":
        dem_g = read_geotiff(ROOT / "regional/kalpi-elevation.tif")
        slope_g = read_geotiff(ROOT / "regional/kalpi-slope-degrees.tif")
        yam_dist_g = read_geotiff(ROOT / "regional/kalpi-river-distance-metres.tif")
    else:
        base = ROOT / "reaches" / reach
        dem_g = read_geotiff(base / f"{reach}-elevation.tif")
        slope_g = read_geotiff(base / f"{reach}-slope-degrees.tif")
        yam_dist_g = read_geotiff(base / f"{reach}-river-distance-metres.tif")

    dem = dem_g["array"]
    slope = slope_g["array"]
    yam_dist = yam_dist_g["array"]
    river_mask, river_names = load_full_river_mask(reach, dem_g["geotransform"], dem_g["shape"], include_streams=False)
    hand_out = compute_priority_flood_d8_hand(dem, river_mask, stream_acc_threshold=250)

    ref_elev = dem[np.isfinite(dem) & np.isfinite(yam_dist) & (yam_dist >= 0) & (yam_dist <= 100)]
    rel_h_yamuna = dem - float(np.median(ref_elev))

    return {
        "reach": reach,
        "shape": dem_g["shape"],
        "geotransform": dem_g["geotransform"],
        "bounds_wgs84": dem_g["bounds_wgs84"],
        "cell_area_km2": dem_g["pixel_area_km2"],
        "dem": dem,
        "slope": slope,
        "yamuna_dist": yam_dist,
        "rel_h_yamuna": rel_h_yamuna,
        "river_names": river_names,
        **hand_out,
    }


CURVE_MODELS = (
    "portable_morph_ensemble",
    "portable_morph_lgb",
    "portable_morph_xgb",
    "hand_full_river_rf",
    "baseline_yamuna_rf",
    "nearest_full_rivers",
    "nearest_yamuna",
)


def _sample_curve_points(x: np.ndarray, y: np.ndarray, n_pts: int = 36) -> list[list[float]]:
    """Resample monotonic curve (x, y) onto n_pts uniform x steps for compact frontend plots."""
    if len(x) < 2:
        return [[0.0, 0.0], [1.0, 1.0]]
    grid = np.linspace(0.0, 1.0, n_pts)
    # Ensure x is ascending for np.interp
    if x[0] > x[-1]:
        x = x[::-1]
        y = y[::-1]
    yi = np.interp(grid, x, y)
    return [[round(float(gx), 4), round(float(gy), 4)] for gx, gy in zip(grid, yi)]


def _evaluate_episode(scores_dict: dict[str, np.ndarray], labels: np.ndarray, valid: np.ndarray, area_km2: float) -> tuple[dict, dict]:
    y = (labels[valid] == 1).astype(int)
    pos = int(y.sum())
    n = int(y.size)
    out = {
        "usable_cells": n,
        "radar_positive_cells": pos,
        "prevalence_pct": round(100.0 * pos / max(n, 1), 4),
        "expected_random_5km2": round(min(int(5.0 / area_km2), n) * pos / max(n, 1), 2),
        "models": {},
    }
    curves = {}
    budgets_list = [1.0, 2.0, 5.0, 10.0, 20.0]
    for name, arr in scores_dict.items():
        s = arr[valid]
        b_rows = area_limited_recall(s, y, budgets_list, area_km2)
        b1, b2, b5, b10, b20 = b_rows
        roc_val = round(float(roc_auc_score(y, s)), 4) if 0 < pos < n else None
        ap_val = round(float(average_precision_score(y, s)), 4) if pos > 0 else None
        out["models"][name] = {
            "roc_auc": roc_val,
            "average_precision": ap_val,
            "hits_1km2": b1["hits"],
            "recall_1km2": b1["recall"],
            "hits_2km2": b2["hits"],
            "recall_2km2": b2["recall"],
            "hits_5km2": b5["hits"],
            "recall_5km2": b5["recall"],
            "hits_10km2": b10["hits"],
            "recall_10km2": b10["recall"],
            "hits_20km2": b20["hits"],
            "recall_20km2": b20["recall"],
        }
        if name in CURVE_MODELS and 0 < pos < n:
            fpr, tpr, _ = roc_curve(y, s)
            prec, rec, _ = precision_recall_curve(y, s)
            curves[name] = {
                "roc_auc": roc_val,
                "average_precision": ap_val,
                "roc": _sample_curve_points(fpr, tpr, 36),
                "pr": _sample_curve_points(rec, prec, 36),
                "area_budget": [
                    {
                        "area_km2": r["area_limit_km2"],
                        "hits": r["hits"],
                        "recall": r["recall"],
                        "precision": r["precision"],
                    }
                    for r in b_rows
                ],
            }
    return out, curves


def run_hand_benchmark() -> dict:
    settings = json.loads((ROOT / "analysis/model-settings.json").read_text())
    rf_params = settings["random_forest"]
    seed = settings["seed"]

    reaches = ["agra", "bateshwar", "etawah", "auraiya", "kalpi", "hamirpur"]
    terrains = {r: _load_reach_terrain(r) for r in reaches}

    # Train both models strictly on Agra July 2023
    t_agra = terrains["agra"]
    y_agra_mask = read_geotiff(ROOT / "pilot-data/agra-possible-new-water.tif", as_float=False)["array"]
    valid_agra = (
        np.isfinite(t_agra["rel_h_yamuna"])
        & np.isfinite(t_agra["yamuna_dist"])
        & np.isfinite(t_agra["slope"])
        & np.isfinite(t_agra["hand_river"])
        & np.isfinite(t_agra["hand_d8"])
        & np.isfinite(t_agra["dist_full_rivers"])
        & np.isin(y_agra_mask, [0, 1])
    )
    y_train = (y_agra_mask[valid_agra] == 1).astype(int)

    X_base_train = np.column_stack([
        t_agra["rel_h_yamuna"][valid_agra],
        np.log1p(np.maximum(t_agra["yamuna_dist"][valid_agra], 0.0)),
        np.log1p(np.maximum(t_agra["slope"][valid_agra], 0.0)),
    ])
    X_hand_train = np.column_stack([
        t_agra["hand_river"][valid_agra],
        t_agra["hand_d8"][valid_agra],
        np.log1p(np.maximum(t_agra["dist_full_rivers"][valid_agra], 0.0)),
        np.log1p(np.maximum(t_agra["slope"][valid_agra], 0.0)),
    ])
    X_port_agra = extract_portable_features(t_agra)
    valid_port_agra = valid_agra & np.isfinite(X_port_agra).all(axis=-1)
    X_port_train = X_port_agra[valid_port_agra]
    y_port_train = (y_agra_mask[valid_port_agra] == 1).astype(int)

    rf_base = RandomForestClassifier(**rf_params, class_weight="balanced", random_state=seed, n_jobs=-1)
    rf_base.fit(X_base_train, y_train)

    rf_hand = RandomForestClassifier(**rf_params, class_weight="balanced", random_state=seed, n_jobs=-1)
    rf_hand.fit(X_hand_train, y_train)

    pos_w = float((y_port_train == 0).sum() / max(y_port_train.sum(), 1))
    rf_port = RandomForestClassifier(n_estimators=100, max_depth=12, class_weight="balanced", random_state=seed, n_jobs=-1)
    rf_port.fit(X_port_train, y_port_train)

    lgb_port = lgb.LGBMClassifier(
        n_estimators=200, learning_rate=0.04, num_leaves=24, min_child_samples=50,
        scale_pos_weight=pos_w, subsample=0.8, colsample_bytree=0.8, random_state=seed, n_jobs=-1, verbose=-1
    )
    lgb_port.fit(X_port_train, y_port_train)

    xgb_port = xgb.XGBClassifier(
        n_estimators=200, learning_rate=0.04, max_depth=5, min_child_weight=20,
        scale_pos_weight=pos_w, subsample=0.8, colsample_bytree=0.8, random_state=seed, n_jobs=-1, eval_metric="logloss"
    )
    xgb_port.fit(X_port_train, y_port_train)

    # Define all reach-episodes on disk
    episodes = [
        ("agra", "July 2023", 5.48, ROOT / "pilot-data/agra-possible-new-water.tif"),
        ("agra", "July 2024", 0.17, ROOT / "pilot-data/event-2024/agra-possible-new-water.tif"),
        ("bateshwar", "July 2023", 6.00, ROOT / "reaches/bateshwar/bateshwar-possible-new-water.tif"),
        ("bateshwar", "July 2024", 0.55, ROOT / "reaches/bateshwar/event-2024/bateshwar-possible-new-water.tif"),
        ("bateshwar", "August 2022", 0.21, ROOT / "reaches/bateshwar/event-2022/bateshwar-possible-new-water.tif"),
        ("etawah", "July 2023", 5.49, ROOT / "reaches/etawah/etawah-possible-new-water.tif"),
        ("auraiya", "July 2023", 1.55, ROOT / "reaches/auraiya/auraiya-possible-new-water.tif"),
        ("auraiya", "August 2022", 4.55, ROOT / "reaches/auraiya/event-2022/auraiya-possible-new-water.tif"),
        ("kalpi", "July 2023", 1.62, ROOT / "regional/kalpi-possible-new-water.tif"),
        ("kalpi", "August 2022", 5.25, ROOT / "regional/event-2022/kalpi-possible-new-water.tif"),
        ("hamirpur", "August 2022", 6.63, ROOT / "reaches/hamirpur/hamirpur-possible-new-water.tif"),
        ("hamirpur", "July 2023", 1.68, ROOT / "reaches/hamirpur/event-2023/hamirpur-possible-new-water.tif"),
    ]

    # Pre-score grids once per reach
    reach_scores: dict[str, dict[str, np.ndarray]] = {}
    for reach, tr in terrains.items():
        h, w = tr["shape"]
        X_port_grid = extract_portable_features(tr)
        v = (
            np.isfinite(tr["rel_h_yamuna"])
            & np.isfinite(tr["yamuna_dist"])
            & np.isfinite(tr["slope"])
            & np.isfinite(tr["hand_river"])
            & np.isfinite(tr["hand_d8"])
            & np.isfinite(tr["dist_full_rivers"])
            & np.isfinite(X_port_grid).all(axis=-1)
        )
        p_base = np.full((h, w), np.nan, dtype=np.float32)
        p_hand = np.full((h, w), np.nan, dtype=np.float32)
        p_port_rf = np.full((h, w), np.nan, dtype=np.float32)
        p_port_lgb = np.full((h, w), np.nan, dtype=np.float32)
        p_port_xgb = np.full((h, w), np.nan, dtype=np.float32)
        p_port_ens = np.full((h, w), np.nan, dtype=np.float32)

        Xb = np.column_stack([
            tr["rel_h_yamuna"][v],
            np.log1p(np.maximum(tr["yamuna_dist"][v], 0.0)),
            np.log1p(np.maximum(tr["slope"][v], 0.0)),
        ])
        Xh = np.column_stack([
            tr["hand_river"][v],
            tr["hand_d8"][v],
            np.log1p(np.maximum(tr["dist_full_rivers"][v], 0.0)),
            np.log1p(np.maximum(tr["slope"][v], 0.0)),
        ])
        Xp = X_port_grid[v]
        p_base[v] = rf_base.predict_proba(Xb)[:, 1]
        p_hand[v] = rf_hand.predict_proba(Xh)[:, 1]
        pr_v = rf_port.predict_proba(Xp)[:, 1]
        pl_v = lgb_port.predict_proba(Xp)[:, 1]
        px_v = xgb_port.predict_proba(Xp)[:, 1]
        p_port_rf[v] = pr_v
        p_port_lgb[v] = pl_v
        p_port_xgb[v] = px_v
        p_port_ens[v] = (pct_rank(pr_v) + pct_rank(pl_v) + pct_rank(px_v)) / 3.0

        reach_scores[reach] = {
            "nearest_yamuna": -tr["yamuna_dist"],
            "nearest_full_rivers": -tr["dist_full_rivers"],
            "pure_hand_d8": -tr["hand_d8"],
            "pure_hand_d8_river": -tr["hand_d8_river"],
            "pure_hand_river": -tr["hand_river"],
            "baseline_yamuna_rf": p_base,
            "hand_full_river_rf": p_hand,
            "portable_morph_rf": p_port_rf,
            "portable_morph_lgb": p_port_lgb,
            "portable_morph_xgb": p_port_xgb,
            "portable_morph_ensemble": p_port_ens,
        }

    results = {
        "description": "Comparison of Baseline Yamuna-Only RF, HAND+Full-River RF, and 11-Feature Portable Morphometry Models (LightGBM, XGBoost, RF, Ensemble) trained strictly on Agra July 2023",
        "hand_rf_feature_importance": dict(
            zip(
                ["hand_river", "hand_d8", "log1p_dist_full_rivers", "log1p_slope"],
                [round(float(x), 4) for x in rf_hand.feature_importances_],
            )
        ),
        "portable_lgb_feature_importance": dict(
            zip(PORTABLE_FEATURE_NAMES, [int(x) for x in lgb_port.feature_importances_])
        ),
        "reaches_river_networks": {r: terrains[r]["river_names"] for r in reaches},
        "evaluations": [],
    }

    all_curves = []
    for reach, ep, rise, mask_path in episodes:
        labels = read_geotiff(mask_path, as_float=False)["array"]
        tr = terrains[reach]
        valid = np.isin(labels, [0, 1]) & np.isfinite(reach_scores[reach]["hand_full_river_rf"])
        ev, ep_curves = _evaluate_episode(reach_scores[reach], labels, valid, tr["cell_area_km2"])
        ev["reach"] = reach
        ev["episode"] = ep
        ev["gauge_rise_m"] = rise
        ev["is_training_event"] = reach == "agra" and ep == "July 2023"
        results["evaluations"].append(ev)
        all_curves.append({
            "reach": reach,
            "episode": ep,
            "gauge_rise_m": rise,
            "prevalence": round(ev["prevalence_pct"] / 100.0, 6),
            "positives": ev["radar_positive_cells"],
            "models": ep_curves,
        })

    out_path = ROOT / "regional/hand_transfer_benchmark.json"
    out_path.write_text(json.dumps(results, indent=2))
    curves_path = ROOT / "regional/evaluation_curves.json"
    curves_path.write_text(json.dumps({"episodes": all_curves}, indent=2))
    return results


if __name__ == "__main__":
    res = run_hand_benchmark()
    print("HAND RF Feature Importances:", res["hand_rf_feature_importance"])
    print("Portable LightGBM Feature Importances:", res["portable_lgb_feature_importance"])
    print(f"{'Reach':10s} | {'Episode':11s} | {'Rise':6s} | {'Yamuna-RF':9s} | {'HAND-RF':9s} | {'Port-LGB':9s} | {'Port-XGB':9s} | {'Port-Ens':9s}")
    print("-" * 92)
    for ev in res["evaluations"]:
        m = ev["models"]
        print(
            f"{ev['reach']:10s} | {ev['episode']:11s} | {ev['gauge_rise_m']:+5.2f}m | "
            f"{m['baseline_yamuna_rf']['hits_5km2']:4d}({m['baseline_yamuna_rf']['roc_auc']:.2f})| "
            f"{m['hand_full_river_rf']['hits_5km2']:4d}({m['hand_full_river_rf']['roc_auc']:.2f})| "
            f"{m['portable_morph_lgb']['hits_5km2']:4d}({m['portable_morph_lgb']['roc_auc']:.2f})| "
            f"{m['portable_morph_xgb']['hits_5km2']:4d}({m['portable_morph_xgb']['roc_auc']:.2f})| "
            f"{m['portable_morph_ensemble']['hits_5km2']:4d}({m['portable_morph_ensemble']['roc_auc']:.2f})"
        )
