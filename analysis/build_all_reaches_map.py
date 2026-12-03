"""Build the upgraded 6-Reach Lower Yamuna Interactive Web GIS Dashboard (interactive_flood_map.html).

Covers all 6 study reaches:
  Agra, Bateshwar, Etawah, Auraiya, Kalpi, and Hamirpur (Yamuna-Betwa confluence).

Features:
- Pure-Python raster PNG overlay generation (no GDAL needed):
  * Morphometry Ensemble (11-feat Portable LightGBM + XGBoost + RF)
  * HAND + Tributary RF (4-feat)
  * Yamuna-Only RF (3-feat)
  * Top 5 km2 Agreement/Disagreement Diff Map (Ensemble vs Yamuna-Only RF)
  * AHP 5-Tier Susceptibility (Agra, Bateshwar, Etawah, Auraiya, Kalpi)
  * 2D Huber Hydraulic Flood Depth (Agra & Kalpi)
- 3 Basemaps (Esri Satellite, OpenStreetMap, OpenStreetMap Dark Filter — no API key)
- 6-reach selector, multi-event SAR overlay switcher (2022, 2023, 2024), opacity slider
- Interactive Kalpi CWC Stage Simulator (95.0 m - 111.0 m MSL, 8-connected flood masks & evacuation status)
- Full River Network & Betwa Tributary toggle, OSM Roads + Submerged Road highlights, Top 5 km2 Priority toggle
- Critical Facilities layer (Hospitals, Clinics, Schools, Police/Shelters) with exposure popups
- Dynamic Colorbar & Vector Legend, Live CWC Telemetry, Exposure Summary, and 5 km2 Benchmark HUD
- Click-anywhere Pixel Probe across all 6 reaches (compatible with analysis/check_web_map.py)
"""
from __future__ import annotations

import base64
import io
import json
from pathlib import Path

import lightgbm as lgb
import matplotlib
matplotlib.use("Agg")
import matplotlib.colors as mcolors
import matplotlib.pyplot as plt
import numpy as np
import xgboost as xgb
from PIL import Image
from scipy.ndimage import label, uniform_filter
from sklearn.ensemble import RandomForestClassifier

from analysis.geo_io import read_geotiff, utm_outline_wgs84, wgs84_to_utm44n
from analysis.hand_and_tributaries import (
    _load_reach_terrain,
    extract_portable_features,
    pct_rank,
)

ROOT = Path(__file__).resolve().parents[1]

REACH_META = {
    "agra": {
        "title": "Agra (Training Reach)",
        "station": "001-LYDAGRA",
        "events": {
            "2023": {"label": "July 2023 (+5.48m)", "mask": ROOT / "pilot-data/agra-possible-new-water.tif"},
            "2024": {"label": "July 2024 (+0.17m)", "mask": ROOT / "pilot-data/event-2024/agra-possible-new-water.tif"},
        },
        "default_event": "2023",
        "ahp_path": ROOT / "susceptibility/agra/ahp-five-levels.tif",
        "ahp_kind": "tiers",
        "depth_path": ROOT / "pilot-data/agra-flood-depth-meters.tif",
    },
    "bateshwar": {
        "title": "Bateshwar (Reach 2)",
        "station": "033-LYDAGRA",
        "events": {
            "2023": {"label": "July 2023 (+6.00m)", "mask": ROOT / "reaches/bateshwar/bateshwar-possible-new-water.tif"},
            "2024": {"label": "July 2024 (+0.55m)", "mask": ROOT / "reaches/bateshwar/event-2024/bateshwar-possible-new-water.tif"},
            "2022": {"label": "August 2022 (+0.21m)", "mask": ROOT / "reaches/bateshwar/event-2022/bateshwar-possible-new-water.tif"},
        },
        "default_event": "2023",
        "ahp_path": ROOT / "susceptibility/bateshwar/ahp-five-levels.tif",
        "ahp_kind": "tiers",
        "depth_path": None,
    },
    "etawah": {
        "title": "Etawah (Reach 3)",
        "station": "002-LYDAGRA",
        "events": {
            "2023": {"label": "July 2023 (+5.49m)", "mask": ROOT / "reaches/etawah/etawah-possible-new-water.tif"},
        },
        "default_event": "2023",
        "ahp_path": ROOT / "susceptibility/etawah/ahp-five-levels.tif",
        "ahp_kind": "tiers",
        "depth_path": None,
    },
    "auraiya": {
        "title": "Auraiya (Reach 4)",
        "station": "005-LYDAGRA",
        "events": {
            "2023": {"label": "July 2023 (+1.55m)", "mask": ROOT / "reaches/auraiya/auraiya-possible-new-water.tif"},
            "2022": {"label": "August 2022 (+4.55m)", "mask": ROOT / "reaches/auraiya/event-2022/auraiya-possible-new-water.tif"},
        },
        "default_event": "2023",
        "ahp_path": ROOT / "susceptibility/auraiya/ahp-five-levels.tif",
        "ahp_kind": "tiers",
        "depth_path": None,
    },
    "kalpi": {
        "title": "Kalpi (Primary Holdout)",
        "station": "006-LYDAGR",
        "events": {
            "2023": {"label": "July 2023 (+1.62m)", "mask": ROOT / "regional/kalpi-possible-new-water.tif"},
            "2022": {"label": "August 2022 (+5.25m)", "mask": ROOT / "regional/event-2022/kalpi-possible-new-water.tif"},
        },
        "default_event": "2023",
        "ahp_path": ROOT / "regional/kalpi-agra-ahp-score.tif",
        "ahp_kind": "score",
        "depth_path": ROOT / "regional/kalpi-flood-depth-meters.tif",
    },
    "hamirpur": {
        "title": "Hamirpur (Betwa Confluence)",
        "station": "016-LYDAGRA",
        "events": {
            "2022": {"label": "August 2022 (+6.63m)", "mask": ROOT / "reaches/hamirpur/hamirpur-possible-new-water.tif"},
            "2023": {"label": "July 2023 (+1.68m)", "mask": ROOT / "reaches/hamirpur/event-2023/hamirpur-possible-new-water.tif"},
        },
        "default_event": "2022",
        "ahp_path": None,
        "ahp_kind": None,
        "depth_path": None,
    },
}

AHP_TIER_RGBA = {
    1: (34, 197, 94, 195),    # Very Low - emerald
    2: (132, 204, 22, 195),   # Low - lime
    3: (250, 204, 21, 200),   # Moderate - yellow
    4: (249, 115, 22, 205),   # High - orange
    5: (239, 68, 68, 215),    # Very High - red
}


def build_mercator_warp_index(gt: tuple[float, ...], shape: tuple[int, int], bounds_wgs84: list[float]):
    """Precompute nearest-neighbor EPSG:3857 Web Mercator -> EPSG:32644 pixel index map."""
    import math
    h, w = shape
    x0, dx, _, y0, _, dy = gt
    min_lat, min_lon, max_lat, max_lon = bounds_wgs84
    mx_min = math.radians(min_lon)
    mx_max = math.radians(max_lon)
    my_min = math.log(math.tan(math.pi / 4.0 + math.radians(min_lat) / 2.0))
    my_max = math.log(math.tan(math.pi / 4.0 + math.radians(max_lat) / 2.0))
    dmx = (mx_max - mx_min) / w
    dmy = (my_max - my_min) / h

    lons = np.degrees(np.linspace(mx_min + 0.5 * dmx, mx_max - 0.5 * dmx, w))
    my_rows = np.linspace(my_max - 0.5 * dmy, my_min + 0.5 * dmy, h)
    lats = np.degrees(2.0 * np.arctan(np.exp(my_rows)) - math.pi / 2.0)

    lon_grid, lat_grid = np.meshgrid(lons, lats)
    east, north = wgs84_to_utm44n(lon_grid, lat_grid)
    col_src = np.floor((east - x0) / dx).astype(np.int32)
    row_src = np.floor((north - y0) / dy).astype(np.int32)
    inside = (row_src >= 0) & (row_src < h) & (col_src >= 0) & (col_src < w)
    return inside, np.clip(row_src, 0, h - 1), np.clip(col_src, 0, w - 1)


def rgba_to_b64_png(rgba: np.ndarray, warp_idx=None) -> str:
    if warp_idx is not None:
        inside, rs, cs = warp_idx
        warped = np.zeros_like(rgba)
        warped[inside] = rgba[rs[inside], cs[inside]]
        rgba = warped
    img = Image.fromarray(rgba)
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def write_b64_png(b64_str: str, path: Path) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(base64.b64decode(b64_str))
    return f"/data/{path.relative_to(ROOT / 'frontend' / 'public' / 'data').as_posix()}"


def array_to_b64_png(
    arr: np.ndarray,
    cmap_name: str = "YlOrRd",
    vmin: float = 0.0,
    vmax: float = 1.0,
    alpha: float = 0.78,
    min_visible: float | None = None,
    warp_idx=None,
) -> str:
    valid = np.isfinite(arr)
    if min_visible is not None:
        valid = valid & (arr >= min_visible)
    norm = mcolors.Normalize(vmin=vmin, vmax=vmax, clip=True)
    cmap = plt.get_cmap(cmap_name)
    rgba = (cmap(norm(np.where(valid, arr, 0.0))) * 255).astype(np.uint8)
    rgba[..., 3] = np.where(valid, int(alpha * 255), 0).astype(np.uint8)
    return rgba_to_b64_png(rgba, warp_idx=warp_idx)


def mask_to_b64_png(mask: np.ndarray, rgba_color: tuple[int, int, int, int] = (56, 189, 248, 215), warp_idx=None) -> str:
    rgba = np.zeros((*mask.shape, 4), dtype=np.uint8)
    rgba[mask == 1] = rgba_color
    return rgba_to_b64_png(rgba, warp_idx=warp_idx)


def ahp_tiers_to_b64_png(tiers: np.ndarray, warp_idx=None) -> str:
    rgba = np.zeros((*tiers.shape, 4), dtype=np.uint8)
    for t, col in AHP_TIER_RGBA.items():
        rgba[tiers == t] = col
    return rgba_to_b64_png(rgba, warp_idx=warp_idx)


def top5_diff_to_b64_png(
    ens_scores: np.ndarray,
    base_scores: np.ndarray,
    valid: np.ndarray,
    pixel_area_km2: float,
    warp_idx=None,
) -> str:
    """Highlight Top 5 km2 agreement/disagreement between Morphometry Ensemble and Yamuna-Only RF."""
    k = min(int(5.0 / pixel_area_km2), int(valid.sum()))
    rgba = np.zeros((*ens_scores.shape, 4), dtype=np.uint8)
    if k <= 0:
        return rgba_to_b64_png(rgba, warp_idx=warp_idx)

    th_ens = float(np.partition(ens_scores[valid], -k)[-k])
    th_base = float(np.partition(base_scores[valid], -k)[-k])
    in_ens = valid & (ens_scores >= th_ens)
    in_base = valid & (base_scores >= th_base)

    rgba[in_ens & in_base] = (16, 185, 129, 210)     # Both agree (Emerald)
    rgba[in_ens & (~in_base)] = (245, 158, 11, 220)  # Ensemble only (Amber)
    rgba[(~in_ens) & in_base] = (168, 85, 247, 210)  # Yamuna-RF only (Purple)
    return rgba_to_b64_png(rgba, warp_idx=warp_idx)


def build_kalpi_stage_sim_payload() -> dict | None:
    """Pre-render 8-connected Kalpi CWC stage inundation masks (95.0 m - 111.0 m MSL)."""
    curves_path = ROOT / "exposure/gauge_stage_inundation_curves.json"
    evac_path = ROOT / "exposure/network_evacuation_severance.json"
    dem_path = ROOT / "regional/kalpi-elevation.tif"
    dist_path = ROOT / "regional/kalpi-river-distance-metres.tif"
    if not (curves_path.exists() and dem_path.exists() and dist_path.exists()):
        return None

    curves = json.loads(curves_path.read_text(encoding="utf-8"))
    evac = json.loads(evac_path.read_text(encoding="utf-8")) if evac_path.exists() else {}
    evac_by_stage = {round(float(r["gauge_stage_m"]), 1): r for r in evac.get("evacuation_simulation", [])}

    dem_g = read_geotiff(dem_path)
    dist_g = read_geotiff(dist_path)
    dem = dem_g["array"]
    dist = dist_g["array"]
    gt = dem_g["geotransform"]
    h, w = dem_g["shape"]
    warp_idx = build_mercator_warp_index(gt, (h, w), dem_g["bounds_wgs84"])

    rows, cols = np.indices((h, w))
    x_coords = gt[0] + cols * gt[1] + rows * gt[2]
    y_coords = gt[3] + cols * gt[4] + rows * gt[5]
    gradient_offset = -0.000243 * (x_coords - 374500.0) - 0.000110 * (y_coords - 2892500.0)
    channel_seed = (dist <= 40.0) & np.isfinite(dem)
    struct_8 = np.ones((3, 3), dtype=bool)

    frames = []
    for rec in curves.get("stages", []):
        st = float(rec["gauge_stage_m"])
        wse_grid = st + gradient_offset
        submerged_pot = (dem <= wse_grid) & np.isfinite(dem)
        labeled_arr, _ = label(submerged_pot, structure=struct_8)
        conn_labels = np.unique(labeled_arr[channel_seed])
        conn_labels = conn_labels[conn_labels > 0]
        is_conn = np.isin(labeled_arr, conn_labels)

        ev_row = evac_by_stage.get(round(st, 1))
        if ev_row is None:
            # Interpolate/snap to nearest 0.5 m stage in evacuation simulation
            nearest_key = min(evac_by_stage.keys(), key=lambda k: abs(k - st)) if evac_by_stage else None
            ev_row = evac_by_stage.get(nearest_key, {}) if nearest_key is not None else {}

        frames.append({
            "stage_m": st,
            "cwc_status": rec["cwc_status"],
            "inundated_area_ha": rec["inundated_area_ha"],
            "storage_volume_mcm": rec["storage_volume_mcm"],
            "mean_depth_m": rec["mean_depth_m"],
            "max_depth_m": rec["max_depth_m"],
            "submerged_road_km": rec["submerged_road_km"],
            "submerged_road_pct": rec["submerged_road_pct"],
            "evac_reachable": ev_row.get("is_reachable"),
            "evac_failed_edges": ev_row.get("failed_edges"),
            "mask_png": mask_to_b64_png(is_conn.astype(np.uint8), rgba_color=(14, 165, 233, 205), warp_idx=warp_idx),
        })

    return {
        "warning_level_m": curves.get("warning_level_m", 107.0),
        "danger_level_m": curves.get("danger_level_m", 108.0),
        "historic_hfl_m": curves.get("historic_hfl_m", 110.2),
        "total_roads_km": curves.get("total_surveyed_roads_km", 67.41),
        "frames": frames,
    }


def extract_river_geojson(reach: str) -> dict:
    """Return GeoJSON FeatureCollection separating Yamuna mainstem from tributaries (Betwa, Chambal, Sengur)."""
    features = []
    if reach in {"bateshwar", "etawah", "auraiya", "hamirpur"}:
        src = json.loads((ROOT / "reaches" / reach / "river-source.json").read_text(encoding="utf-8"))
        for el in src.get("elements", []):
            tags = el.get("tags", {})
            if tags.get("waterway") == "river" and len(el.get("geometry", [])) >= 2:
                nm = tags.get("name:en") or tags.get("name") or "River"
                is_yamuna = any(tags.get(k, "").strip().casefold() in {"yamuna", "yamuna river", "यमुना", "यमुना नदी"} for k in ("name", "name:en", "name:hi", "official_name"))
                is_betwa = any(tags.get(k, "").strip().casefold() in {"betwa", "betwa river", "बेतवा", "बेतवा नदी"} for k in ("name", "name:en", "name:hi", "official_name"))
                features.append({
                    "type": "Feature",
                    "properties": {"name": nm, "river_role": "yamuna" if is_yamuna else ("betwa" if is_betwa else "tributary")},
                    "geometry": {"type": "LineString", "coordinates": [[round(p["lon"], 5), round(p["lat"], 5)] for p in el["geometry"]]},
                })
    elif reach == "agra":
        gj = json.loads((ROOT / "pilot-data/agra-yamuna-river.geojson").read_text(encoding="utf-8"))
        for f in gj.get("features", []):
            features.append({"type": "Feature", "properties": {"name": "Yamuna", "river_role": "yamuna"}, "geometry": f["geometry"]})
    elif reach == "kalpi":
        gj = json.loads((ROOT / "regional/kalpi-yamuna-distance-reference.geojson").read_text(encoding="utf-8"))
        for f in gj.get("features", []):
            features.append({"type": "Feature", "properties": {"name": "Yamuna", "river_role": "yamuna"}, "geometry": f["geometry"]})
    return {"type": "FeatureCollection", "features": features}


def load_facilities_with_risk(
    reach: str,
    tr: dict,
    sar_23_mask: np.ndarray,
    ens_scores: np.ndarray,
    valid_mask: np.ndarray,
    ahp_tiers: np.ndarray | None,
) -> list[dict]:
    """Attach pixel-level SAR/Top5/AHP exposure flags to cached critical facilities."""
    cpath = ROOT / "exposure/facilities_cache" / f"{reach}_facilities.json"
    if not cpath.exists():
        return []
    raw = json.loads(cpath.read_text(encoding="utf-8"))
    gt = tr["geotransform"]
    x0, dx, _, y0, _, dy = gt
    h, w = tr["shape"]

    k = min(int(5.0 / tr["cell_area_km2"]), int(valid_mask.sum()))
    th_top5 = float(np.partition(ens_scores[valid_mask], -k)[-k]) if k > 0 else 1.0

    out = []
    for item in raw:
        if "lon" not in item or "lat" not in item:
            continue
        ux, uy = wgs84_to_utm44n(item["lon"], item["lat"])
        col = int(np.floor((ux - x0) / dx))
        row = int(np.floor((uy - y0) / dy))
        if not (0 <= row < h and 0 <= col < w):
            continue
        sar_hit = int(sar_23_mask[row, col]) == 1
        top5_hit = bool(valid_mask[row, col] and ens_scores[row, col] >= th_top5)
        ahp_val = int(ahp_tiers[row, col]) if (ahp_tiers is not None and ahp_tiers[row, col] > 0) else None
        out.append({
            "name": item.get("name", item["category"]),
            "category": item["category"],
            "lon": item["lon"],
            "lat": item["lat"],
            "sar_hit": sar_hit,
            "top5_hit": top5_hit,
            "ahp_tier": ahp_val,
        })
    return out


def main() -> Path:
    settings = json.loads((ROOT / "analysis/model-settings.json").read_text())
    rf_params = settings["random_forest"]
    seed = settings["seed"]

    reaches = list(REACH_META.keys())
    terrains = {r: _load_reach_terrain(r) for r in reaches}

    # Train Baseline (3-feat Yamuna), HAND+Full-River (4-feat RF), and 11-feat Morphometry Ensemble on Agra July 2023
    ta = terrains["agra"]
    ya = read_geotiff(ROOT / "pilot-data/agra-possible-new-water.tif", as_float=False)["array"]
    Xa_port = extract_portable_features(ta)
    va = (
        np.isfinite(ta["rel_h_yamuna"])
        & np.isfinite(ta["yamuna_dist"])
        & np.isfinite(ta["slope"])
        & np.isfinite(ta["hand_river"])
        & np.isfinite(ta["hand_d8"])
        & np.isfinite(ta["dist_full_rivers"])
        & np.isfinite(Xa_port).all(axis=-1)
        & np.isin(ya, [0, 1])
    )
    y_tr = (ya[va] == 1).astype(int)
    pw = float((y_tr == 0).sum() / max(y_tr.sum(), 1))

    rf_base = RandomForestClassifier(**rf_params, class_weight="balanced", random_state=seed, n_jobs=-1)
    rf_base.fit(np.column_stack([ta["rel_h_yamuna"][va], np.log1p(np.maximum(ta["yamuna_dist"][va], 0)), np.log1p(np.maximum(ta["slope"][va], 0))]), y_tr)

    rf_hand = RandomForestClassifier(**rf_params, class_weight="balanced", random_state=seed, n_jobs=-1)
    rf_hand.fit(np.column_stack([ta["hand_river"][va], ta["hand_d8"][va], np.log1p(np.maximum(ta["dist_full_rivers"][va], 0)), np.log1p(np.maximum(ta["slope"][va], 0))]), y_tr)

    Xp_tr = Xa_port[va]
    rf_port = RandomForestClassifier(n_estimators=100, max_depth=12, class_weight="balanced", random_state=seed, n_jobs=-1).fit(Xp_tr, y_tr)
    lgb_port = lgb.LGBMClassifier(n_estimators=200, learning_rate=0.04, num_leaves=24, min_child_samples=50, scale_pos_weight=pw, subsample=0.8, colsample_bytree=0.8, random_state=seed, n_jobs=-1, verbose=-1).fit(Xp_tr, y_tr)
    xgb_port = xgb.XGBClassifier(n_estimators=200, learning_rate=0.04, max_depth=5, min_child_weight=20, scale_pos_weight=pw, subsample=0.8, colsample_bytree=0.8, random_state=seed, n_jobs=-1, eval_metric="logloss").fit(Xp_tr, y_tr)

    live_cwc = json.loads((ROOT / "exposure/live_cwc_alert_status.json").read_text()) if (ROOT / "exposure/live_cwc_alert_status.json").exists() else {"stations": {}}
    hand_bench = json.loads((ROOT / "regional/hand_transfer_benchmark.json").read_text()) if (ROOT / "regional/hand_transfer_benchmark.json").exists() else {"evaluations": []}
    eval_curves = json.loads((ROOT / "regional/evaluation_curves.json").read_text()) if (ROOT / "regional/evaluation_curves.json").exists() else {"episodes": []}
    stage_hybrid = json.loads((ROOT / "regional/stage_hybrid_benchmark.json").read_text()) if (ROOT / "regional/stage_hybrid_benchmark.json").exists() else {"total_5km2_hits_across_12_events": {}}
    fac_exp = json.loads((ROOT / "exposure/facility_and_population_exposure.json").read_text()) if (ROOT / "exposure/facility_and_population_exposure.json").exists() else {"reaches": {}}
    lc_exp = json.loads((ROOT / "exposure/exposure_analysis_results.json").read_text()) if (ROOT / "exposure/exposure_analysis_results.json").exists() else {}

    kalpi_stage_sim = build_kalpi_stage_sim_payload()

    reach_payloads = {}
    for reach, meta in REACH_META.items():
        tr = terrains[reach]
        h, w = tr["shape"]
        warp_idx = build_mercator_warp_index(tr["geotransform"], (h, w), tr["bounds_wgs84"])
        X_port = extract_portable_features(tr)
        v = (
            np.isfinite(tr["rel_h_yamuna"])
            & np.isfinite(tr["yamuna_dist"])
            & np.isfinite(tr["slope"])
            & np.isfinite(tr["hand_river"])
            & np.isfinite(tr["hand_d8"])
            & np.isfinite(tr["dist_full_rivers"])
            & np.isfinite(X_port).all(axis=-1)
        )

        p_base = np.full((h, w), np.nan, dtype=np.float32)
        p_hand = np.full((h, w), np.nan, dtype=np.float32)
        p_ens = np.full((h, w), np.nan, dtype=np.float32)

        p_base[v] = rf_base.predict_proba(np.column_stack([tr["rel_h_yamuna"][v], np.log1p(np.maximum(tr["yamuna_dist"][v], 0)), np.log1p(np.maximum(tr["slope"][v], 0))]))[:, 1]
        p_hand[v] = rf_hand.predict_proba(np.column_stack([tr["hand_river"][v], tr["hand_d8"][v], np.log1p(np.maximum(tr["dist_full_rivers"][v], 0)), np.log1p(np.maximum(tr["slope"][v], 0))]))[:, 1]
        Xp_v = X_port[v]
        p_ens[v] = (pct_rank(rf_port.predict_proba(Xp_v)[:, 1]) + pct_rank(lgb_port.predict_proba(Xp_v)[:, 1]) + pct_rank(xgb_port.predict_proba(Xp_v)[:, 1])) / 3.0

        # TPI 150m for pixel probe
        dem_fill = np.where(np.isfinite(tr["dem"]), tr["dem"], float(np.nanmedian(tr["dem"])))
        tpi_150 = (dem_fill - uniform_filter(dem_fill, size=5, mode="nearest")).astype(np.float32)

        # Optional AHP 5-tier & 2D Hydraulic Depth overlays
        ahp_tiers_arr = None
        ahp_png = None
        if meta["ahp_path"] and meta["ahp_path"].exists():
            raw_ahp = read_geotiff(meta["ahp_path"])["array"]
            if meta["ahp_kind"] == "tiers":
                ahp_tiers_arr = np.where(np.isfinite(raw_ahp) & (raw_ahp >= 1) & (raw_ahp <= 5), raw_ahp, 0).astype(np.uint8)
            else:
                ahp_tiers_arr = np.zeros((h, w), dtype=np.uint8)
                fin = np.isfinite(raw_ahp)
                ahp_tiers_arr[fin] = (np.digitize(raw_ahp[fin], [0.2, 0.4, 0.6, 0.8]) + 1).astype(np.uint8)
            ahp_png = ahp_tiers_to_b64_png(ahp_tiers_arr, warp_idx=warp_idx)

        depth_arr = None
        depth_png = None
        if meta["depth_path"] and meta["depth_path"].exists():
            depth_arr = read_geotiff(meta["depth_path"])["array"]
            depth_png = array_to_b64_png(depth_arr, "Blues", 0.0, 3.5, 0.86, min_visible=0.0, warp_idx=warp_idx)

        # Build event SAR overlays & probe arrays
        event_layers = {}
        probe_events = {}
        step_y = max(1, h // 60)
        step_x = max(1, w // 60)
        sar_primary_mask = np.zeros((h, w), dtype=np.uint8)

        for ev_key, ev_cfg in meta["events"].items():
            mask = read_geotiff(ev_cfg["mask"], as_float=False)["array"]
            if ev_key == "2023" or (reach == "hamirpur" and ev_key == "2022" and not np.any(sar_primary_mask)):
                sar_primary_mask = mask
            pos_count = int((mask == 1).sum())
            bmatch = next(
                (x for x in hand_bench.get("evaluations", []) if x["reach"] == reach and ev_key in x["episode"]),
                None,
            )
            cmatch = next(
                (x for x in eval_curves.get("episodes", []) if x["reach"] == reach and ev_key in x["episode"]),
                None,
            )
            event_layers[ev_key] = {
                "label": ev_cfg["label"],
                "sar_png": mask_to_b64_png(mask, warp_idx=warp_idx),
                "pos_cells": pos_count,
                "pos_ha": round(pos_count * 0.09, 2),
                "prevalence": round(bmatch["prevalence_pct"] / 100.0, 6) if bmatch else 0.0,
                "metrics": bmatch["models"] if bmatch else None,
                "curves": cmatch["models"] if cmatch else None,
            }
            probe_events[ev_key] = mask[::step_y, ::step_x].tolist()

        # Probe grid
        sub_dem = tr["dem"][::step_y, ::step_x]
        sub_rel = tr["rel_h_yamuna"][::step_y, ::step_x]
        sub_hand = tr["hand_river"][::step_y, ::step_x]
        sub_tpi = tpi_150[::step_y, ::step_x]
        sub_yd = tr["yamuna_dist"][::step_y, ::step_x]
        sub_fd = tr["dist_full_rivers"][::step_y, ::step_x]
        sub_sl = tr["slope"][::step_y, ::step_x]
        sub_pb = p_base[::step_y, ::step_x]
        sub_ph = p_hand[::step_y, ::step_x]
        sub_pe = p_ens[::step_y, ::step_x]
        sub_ahp = ahp_tiers_arr[::step_y, ::step_x].tolist() if ahp_tiers_arr is not None else None
        sub_dep = np.round(np.nan_to_num(depth_arr[::step_y, ::step_x], nan=-1.0), 2).tolist() if depth_arr is not None else None

        # Roads, Submerged Roads, Priority 5 km2 GeoJSON, and Facilities
        roads_gj = {"type": "FeatureCollection", "features": []}
        sub_roads_gj = {"type": "FeatureCollection", "features": []}
        if reach == "kalpi":
            if (ROOT / "regional/kalpi_roads.geojson").exists():
                roads_gj = json.loads((ROOT / "regional/kalpi_roads.geojson").read_text())
            if (ROOT / "regional/kalpi_sar_submerged_roads.geojson").exists():
                sub_roads_gj = json.loads((ROOT / "regional/kalpi_sar_submerged_roads.geojson").read_text())
        elif reach == "agra":
            if (ROOT / "pilot-data/agra_roads.geojson").exists():
                roads_gj = json.loads((ROOT / "pilot-data/agra_roads.geojson").read_text())
            if (ROOT / "pilot-data/agra_sar_submerged_roads.geojson").exists():
                sub_roads_gj = json.loads((ROOT / "pilot-data/agra_sar_submerged_roads.geojson").read_text())

        prio_path = ROOT / "exposure" / f"priority_5km2_{reach}.geojson"
        prio_gj = json.loads(prio_path.read_text()) if prio_path.exists() else {"type": "FeatureCollection", "features": []}

        facilities = load_facilities_with_risk(reach, tr, sar_primary_mask, p_ens, v, ahp_tiers_arr)
        cwc_st = live_cwc.get("stations", {}).get(reach, {})
        f_summary = fac_exp.get("reaches", {}).get(reach, {})
        lc_summary = lc_exp.get(reach, {})

        reach_payloads[reach] = {
            "title": meta["title"],
            "station": meta["station"],
            "bounds": tr["bounds_wgs84"],
            "utm_outline": utm_outline_wgs84(tr["geotransform"], (h, w)),
            "default_event": meta["default_event"],
            "overlays": {
                "morph_ens": array_to_b64_png(p_ens, "YlOrRd", 0.0, 1.0, 0.78, warp_idx=warp_idx),
                "hand_rf": array_to_b64_png(p_hand, "YlOrRd", 0.0, 1.0, 0.78, warp_idx=warp_idx),
                "base_rf": array_to_b64_png(p_base, "YlOrRd", 0.0, 1.0, 0.78, warp_idx=warp_idx),
                "diff": top5_diff_to_b64_png(p_ens, p_base, v, tr["cell_area_km2"], warp_idx=warp_idx),
                "ahp": ahp_png,
                "depth": depth_png,
            },
            "events": event_layers,
            "rivers": extract_river_geojson(reach),
            "roads": roads_gj,
            "submerged_roads": sub_roads_gj,
            "priority_5km2": prio_gj,
            "facilities": facilities,
            "stage_sim": kalpi_stage_sim if reach == "kalpi" else None,
            "cwc_live": cwc_st.get("telemetry", {}),
            "cwc_alert": cwc_st.get("alert_status", "UNKNOWN"),
            "exposure_summary": {
                "facilities_total": len(facilities),
                "facilities_ahp_high": sum(1 for f in facilities if f["ahp_tier"] and f["ahp_tier"] >= 4),
                "facilities_top5": sum(1 for f in facilities if f["top5_hit"]),
                "builtup_proxy": f_summary.get("builtup_population_proxy"),
                "flood_by_landcover_ha": lc_summary.get("flood_by_landcover_ha"),
            },
            "probe": {
                "bounds": tr["bounds_wgs84"],
                "geotransform": [float(v) for v in tr["geotransform"]],
                "step_y": int(step_y),
                "step_x": int(step_x),
                "full_rows": int(h),
                "full_cols": int(w),
                "rows": int(sub_dem.shape[0]),
                "cols": int(sub_dem.shape[1]),
                "elevation": np.round(np.nan_to_num(sub_dem, nan=-9999.0), 1).tolist(),
                "rel_height": np.round(np.nan_to_num(sub_rel, nan=-9999.0), 1).tolist(),
                "hand_river": np.round(np.nan_to_num(sub_hand, nan=-9999.0), 1).tolist(),
                "tpi_150": np.round(np.nan_to_num(sub_tpi, nan=0.0), 2).tolist(),
                "yamuna_dist": np.round(np.nan_to_num(sub_yd, nan=0.0)).astype(int).tolist(),
                "full_river_dist": np.round(np.nan_to_num(sub_fd, nan=0.0)).astype(int).tolist(),
                "slope": np.round(np.nan_to_num(sub_sl, nan=0.0), 1).tolist(),
                "prob_morph": np.round(np.clip(np.nan_to_num(sub_pe, nan=0.0), 0, 1), 3).tolist(),
                "prob_hand": np.round(np.clip(np.nan_to_num(sub_ph, nan=0.0), 0, 1), 3).tolist(),
                "prob_base": np.round(np.clip(np.nan_to_num(sub_pb, nan=0.0), 0, 1), 3).tolist(),
                "ahp_tier": sub_ahp,
                "depth_m": sub_dep,
                "events": probe_events,
            },
        }

    # Export modular static assets to frontend/public/data/ (used by React + Vite app)
    fe_data = ROOT / "frontend/public/data"
    fe_ov = fe_data / "overlays"
    fe_reaches = fe_data / "reaches"
    fe_ov.mkdir(parents=True, exist_ok=True)
    fe_reaches.mkdir(parents=True, exist_ok=True)

    short_labels = {
        "agra": "Agra",
        "bateshwar": "Bateshwar",
        "etawah": "Etawah",
        "auraiya": "Auraiya",
        "kalpi": "Kalpi",
        "hamirpur": "Hamirpur (Betwa)",
    }
    manifest_payload = {
        "reaches": [
            {
                "key": rkey,
                "title": meta["title"],
                "shortLabel": short_labels[rkey],
                "station": meta["station"],
            }
            for rkey, meta in REACH_META.items()
        ],
        "cross_reach_summary": hand_bench.get("evaluations", []),
        "stage_hybrid_totals": stage_hybrid.get("total_5km2_hits_across_12_events", {}),
        "feature_importance": hand_bench.get("portable_lgb_feature_importance", {}),
    }
    (fe_data / "manifest.json").write_text(json.dumps(manifest_payload), encoding="utf-8")

    for rkey, rpay in reach_payloads.items():
        fe_ov_urls = {}
        for ok, b64 in rpay["overlays"].items():
            fe_ov_urls[ok] = write_b64_png(b64, fe_ov / f"{rkey}_{ok}.png") if b64 else None

        fe_events = {}
        for ek, evd in rpay["events"].items():
            sar_url = write_b64_png(evd["sar_png"], fe_ov / f"{rkey}_sar_{ek}.png")
            fe_events[ek] = {**evd, "sar_png": sar_url}

        fe_stage = None
        if rpay["stage_sim"]:
            fe_frames = []
            for idx, fr in enumerate(rpay["stage_sim"]["frames"]):
                murl = write_b64_png(fr["mask_png"], fe_ov / f"{rkey}_stage_{idx}.png")
                fe_frames.append({**fr, "mask_png": murl})
            fe_stage = {**rpay["stage_sim"], "frames": fe_frames}

        fe_reach_obj = {
            "key": rkey,
            **rpay,
            "overlays": fe_ov_urls,
            "events": fe_events,
            "stage_sim": fe_stage,
        }
        (fe_reaches / f"{rkey}.json").write_text(json.dumps(fe_reach_obj), encoding="utf-8")
    print(f"Exported static React frontend assets -> {fe_data}")
    from analysis.export_research_summary import main as export_research_summary
    export_research_summary()
    from analysis.export_map_geometries import main as export_map_geometries
    export_map_geometries()
    return fe_data
    summary_json = json.dumps({
        "cross_reach_summary": hand_bench.get("evaluations", []),
        "stage_hybrid_totals": stage_hybrid.get("total_5km2_hits_across_12_events", {}),
    })
    data_json = json.dumps(reach_payloads)
    html_template = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>Lower Yamuna 6-Reach Flood Atlas · Morphometry Ensemble, HAND, SAR, CWC & Exposure</title>
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
  <style>
    :root { --bg:#0a0f1d; --panel:rgba(15,23,42,0.92); --border:rgba(255,255,255,0.1); --cyan:#06b6d4; --text:#f8fafc; --muted:#94a3b8; }
    * { box-sizing:border-box; margin:0; padding:0; font-family:Inter,system-ui,sans-serif; }
    html,body,#map { width:100%; height:100%; background:var(--bg); color:var(--text); overflow:hidden; }
    .dark-basemap-tiles { filter: invert(100%) hue-rotate(180deg) brightness(92%) contrast(92%) saturate(75%); }
    .glass { background:var(--panel); backdrop-filter:blur(14px); border:1px solid var(--border); border-radius:12px; box-shadow:0 12px 32px rgba(0,0,0,0.55); z-index:1000; }
    #top-nav { position:absolute; top:12px; left:12px; right:12px; padding:9px 14px; display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:8px; }
    .brand { display:flex; align-items:center; gap:8px; font-weight:700; font-size:13.5px; }
    .badge { background:linear-gradient(135deg,#0284c7,#06b6d4); padding:3px 8px; border-radius:6px; font-size:10.5px; text-transform:uppercase; letter-spacing:0.04em; }
    .pills { display:flex; flex-wrap:wrap; gap:4px; background:rgba(10,15,29,0.85); padding:3px; border-radius:8px; border:1px solid var(--border); }
    .pill { background:transparent; border:none; color:var(--muted); padding:5px 10px; border-radius:6px; font-size:11.5px; font-weight:600; cursor:pointer; transition:0.15s; }
    .pill:hover:not(:disabled) { color:#fff; background:rgba(255,255,255,0.08); }
    .pill:disabled { opacity:0.35; cursor:not-allowed; }
    .pill.active { background:#0284c7; color:#fff; }
    .pill.active-ev { background:#4f46e5; color:#fff; }
    .pill.active-bm { background:#0f766e; color:#fff; }
    #left-drawer { position:absolute; top:74px; left:12px; width:375px; max-height:calc(100vh - 92px); overflow-y:auto; padding:12px; display:flex; flex-direction:column; gap:10px; }
    #left-drawer::-webkit-scrollbar { width:5px; }
    #left-drawer::-webkit-scrollbar-thumb { background:rgba(255,255,255,0.18); border-radius:4px; }
    .card { background:rgba(10,15,29,0.74); border:1px solid rgba(255,255,255,0.07); border-radius:8px; padding:10px; }
    .card-title { font-size:10.5px; font-weight:700; text-transform:uppercase; letter-spacing:0.06em; color:var(--cyan); margin-bottom:7px; display:flex; justify-content:space-between; align-items:center; }
    .row { display:flex; justify-content:space-between; font-size:11.5px; padding:3px 0; border-bottom:1px solid rgba(255,255,255,0.04); gap:8px; }
    .row:last-child { border-bottom:none; }
    .k { color:var(--muted); }
    .v { font-family:ui-monospace,monospace; font-weight:600; text-align:right; }
    .toggle { display:flex; align-items:center; justify-content:space-between; font-size:11.5px; padding:3.5px 0; cursor:pointer; }
    #probe-card { position:absolute; bottom:14px; right:14px; width:340px; max-height:62vh; overflow-y:auto; padding:12px; }
    .status-pill { display:inline-block; padding:2px 7px; border-radius:99px; font-size:10px; font-weight:700; background:#065f46; color:#6ee7b7; }
    .status-warn { background:#78350f; color:#fde68a; }
    .status-danger { background:#7f1d1d; color:#fecaca; }
    .legend-bar { height:10px; border-radius:4px; margin:5px 0; border:1px solid rgba(255,255,255,0.15); }
    .legend-labels { display:flex; justify-content:space-between; font-size:10px; color:var(--muted); font-family:ui-monospace,monospace; }
    .legend-items { display:flex; flex-wrap:wrap; gap:8px; margin-top:6px; font-size:10.5px; color:#cbd5e1; }
    .legend-dot { display:inline-block; width:9px; height:9px; border-radius:50%; margin-right:4px; vertical-align:middle; }
    .preset-row { display:flex; gap:4px; margin-top:6px; flex-wrap:wrap; }
    .preset-btn { background:rgba(255,255,255,0.07); border:1px solid var(--border); color:#e2e8f0; border-radius:5px; padding:3px 7px; font-size:10.5px; cursor:pointer; }
    .preset-btn:hover { background:#0284c7; border-color:#38bdf8; }
    .model-grid { display:grid; grid-template-columns:1fr 1fr; gap:4px; margin-bottom:8px; }
    .model-grid .pill { text-align:center; padding:6px 6px; font-size:11px; border:1px solid rgba(255,255,255,0.06); }
    .pill.active-view { background:linear-gradient(135deg,#0891b2,#2563eb); color:#fff; }
    .action-btn { background:rgba(6,182,212,0.14); border:1px solid rgba(6,182,212,0.35); color:#67e8f9; border-radius:6px; padding:3px 7px; font-size:10px; font-weight:600; cursor:pointer; }
    .action-btn:hover { background:rgba(6,182,212,0.28); }
    #analytics-panel { display:none; position:absolute; top:74px; left:398px; right:12px; bottom:12px; padding:14px; flex-direction:column; gap:12px; overflow:hidden; }
    #analytics-scroll { flex:1; overflow-y:auto; display:grid; grid-template-columns:repeat(auto-fit,minmax(360px,1fr)); gap:12px; padding-right:4px; }
    .chart-box { background:rgba(8,13,25,0.88); border:1px solid rgba(255,255,255,0.08); border-radius:9px; padding:12px; }
    .chart-h { font-size:12px; font-weight:700; color:#e2e8f0; margin-bottom:2px; }
    .chart-sub { font-size:10.5px; color:var(--muted); margin-bottom:8px; }
    .svg-leg { display:flex; flex-wrap:wrap; gap:8px; margin-top:6px; font-size:10px; color:#cbd5e1; }
  </style>
</head>
<body>
  <div id="map"></div>

  <div id="top-nav" class="glass">
    <div class="brand">
      <span class="badge">6-Reach Atlas</span>
      <span>Lower Yamuna Flood Intelligence</span>
    </div>
    <div class="pills" id="reach-pills">
      <button class="pill" id="btn-reach-agra" onclick="switchReach('agra')">Agra</button>
      <button class="pill" id="btn-reach-bateshwar" onclick="switchReach('bateshwar')">Bateshwar</button>
      <button class="pill" id="btn-reach-etawah" onclick="switchReach('etawah')">Etawah</button>
      <button class="pill" id="btn-reach-auraiya" onclick="switchReach('auraiya')">Auraiya</button>
      <button class="pill active" id="btn-reach-kalpi" onclick="switchReach('kalpi')">Kalpi</button>
      <button class="pill" id="btn-reach-hamirpur" onclick="switchReach('hamirpur')">Hamirpur (Betwa)</button>
    </div>
    <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;">
      <div class="pills" id="event-pills"></div>
      <div class="pills" id="basemap-pills">
        <button class="pill active-bm" id="btn-bm-sat" onclick="switchBasemap('sat')">Satellite</button>
        <button class="pill" id="btn-bm-osm" onclick="switchBasemap('osm')">Streets</button>
        <button class="pill" id="btn-bm-dark" onclick="switchBasemap('dark')">Dark</button>
      </div>
      <button class="pill" id="btn-analytics" style="border:1px solid rgba(56,189,248,0.4);" onclick="toggleAnalytics()">ROC / AP / Budget Plots</button>
    </div>
  </div>

  <div id="left-drawer" class="glass">
    <div class="card">
      <div class="card-title" id="reach-heading">Kalpi (Primary Holdout)</div>
      <div id="cwc-box"></div>
    </div>

    <div class="card">
      <div class="card-title">Model & Layer Controls</div>
      <div class="model-grid">
        <button class="pill active" id="btn-mod-morph" onclick="switchModel('morph_ens')">Morph Ens (LGB+XGB+RF)</button>
        <button class="pill" id="btn-mod-hand" onclick="switchModel('hand_rf')">HAND + Trib RF</button>
        <button class="pill" id="btn-mod-base" onclick="switchModel('base_rf')">Yamuna-Only RF</button>
        <button class="pill" id="btn-mod-diff" onclick="switchModel('diff')">5 km² Diff (Ens vs Yam)</button>
        <button class="pill" id="btn-mod-ahp" onclick="switchModel('ahp')">AHP 5-Tier</button>
        <button class="pill" id="btn-mod-depth" onclick="switchModel('depth')">2D Flood Depth (m)</button>
      </div>
      <label class="toggle"><span>Overlay Opacity</span><input type="range" id="rng-opacity" min="0" max="1" step="0.05" value="0.78" oninput="updateOpacity(this.value)"></label>
      <label class="toggle"><span>Sentinel-1 SAR Possible New Water</span><input type="checkbox" id="chk-sar" checked onchange="toggleLayers()"></label>
      <label class="toggle"><span>Full River Network & Betwa Tributary</span><input type="checkbox" id="chk-rivers" checked onchange="toggleLayers()"></label>
      <label class="toggle"><span>Top 5 km² Priority Inspection</span><input type="checkbox" id="chk-priority" onchange="toggleLayers()"></label>
      <label class="toggle"><span>OSM Road Network</span><input type="checkbox" id="chk-roads" checked onchange="toggleLayers()"></label>
      <label class="toggle"><span>Critical Facilities (OSM)</span><input type="checkbox" id="chk-facilities" checked onchange="toggleLayers()"></label>
    </div>

    <div class="card" id="stage-sim-card" style="display:none;">
      <div class="card-title">
        <span>Kalpi CWC Stage Simulator (8-Conn.)</span>
        <span id="stage-val-badge" style="color:#fff;font-family:ui-monospace,monospace;">96.0 m</span>
      </div>
      <label class="toggle"><span>Show Simulated Water Extent</span><input type="checkbox" id="chk-stage" onchange="toggleStageLayer()"></label>
      <input type="range" id="rng-stage" min="0" max="21" step="1" value="1" style="width:100%;margin:4px 0;" oninput="onStageSlider(this.value)">
      <div class="preset-row">
        <button class="preset-btn" onclick="jumpStage(96.0)">96m Obs</button>
        <button class="preset-btn" onclick="jumpStage(107.0)">107m Warn</button>
        <button class="preset-btn" onclick="jumpStage(108.0)">108m Danger</button>
        <button class="preset-btn" onclick="jumpStage(110.2)">110.2m HFL</button>
      </div>
      <div id="stage-sim-metrics" style="margin-top:6px;"></div>
    </div>

    <div class="card">
      <div class="card-title">
        <span>Equal-Area 5 km² Benchmark</span>
        <button class="action-btn" onclick="toggleAnalytics(true)">Open Plots</button>
      </div>
      <div id="metrics-box"></div>
    </div>

    <div class="card">
      <div class="card-title">Exposure & Active Legend</div>
      <div id="exposure-box" style="margin-bottom:6px;"></div>
      <div id="legend-box"></div>
    </div>
  </div>

  <div id="probe-card" class="glass">
    <div class="card-title">Interactive Pixel Probe (Click Map)</div>
    <div id="probe-body" style="font-size:11.5px;color:var(--muted);">Click anywhere inside the active reach window to inspect elevation, HAND, TPI, river distances, Ensemble/RF scores, AHP, Depth, and SAR flood labels.</div>
  </div>

  <div id="analytics-panel" class="glass">
    <div style="display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid var(--border);padding-bottom:8px;">
      <div>
        <div style="font-size:14px;font-weight:700;" id="analytics-title">Model Plots — ROC-AUC, Average Precision (AP) &amp; Area-Budget Recall</div>
        <div style="font-size:11px;color:var(--muted);">Updates dynamically when you switch reach or flood episode</div>
      </div>
      <button class="pill" onclick="toggleAnalytics(false)">Close Plots</button>
    </div>
    <div id="analytics-scroll">
      <div class="chart-box">
        <div class="chart-h">ROC Curves (TPR vs FPR)</div>
        <div class="chart-sub" id="roc-sub">Active episode</div>
        <svg id="svg-roc" viewBox="0 0 400 220" style="width:100%;height:auto;"></svg>
        <div class="svg-leg" id="leg-roc"></div>
      </div>
      <div class="chart-box">
        <div class="chart-h">Precision-Recall Curves &amp; Average Precision (AP)</div>
        <div class="chart-sub" id="pr-sub">Dashed horizontal = flood prevalence</div>
        <svg id="svg-pr" viewBox="0 0 400 220" style="width:100%;height:auto;"></svg>
        <div class="svg-leg" id="leg-pr"></div>
      </div>
      <div class="chart-box">
        <div class="chart-h">Area-Budget Recall Curve (1, 2, 5, 10, 20 km²)</div>
        <div class="chart-sub">Fraction of actual SAR flood cells captured inside equal-area budgets</div>
        <svg id="svg-budget" viewBox="0 0 400 220" style="width:100%;height:auto;"></svg>
        <div class="svg-leg" id="leg-budget"></div>
      </div>
      <div class="chart-box">
        <div class="chart-h">ROC-AUC vs Average Precision (AP) Bar Comparison</div>
        <div class="chart-sub">Side-by-side comparison across all evaluated models</div>
        <svg id="svg-bars" viewBox="0 0 400 220" style="width:100%;height:auto;"></svg>
      </div>
    </div>
  </div>

<script>
const REACHES = __REACHES_JSON__;
const SUMMARY = __SUMMARY_JSON__;

const map = L.map('map', { zoomControl: false }).setView([26.13, 79.75], 13);
L.control.zoom({ position: 'topright' }).addTo(map);

const basemaps = {
  sat: L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', { attribution: 'Esri World Imagery' }),
  osm: L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { attribution: 'OpenStreetMap' }),
  dark: L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { attribution: 'OpenStreetMap (Dark)', className: 'dark-basemap-tiles' }),
};
let activeBasemap = 'sat';
basemaps.sat.addTo(map);

let currentReach = 'kalpi';
let currentEvent = '2023';
let currentModel = 'morph_ens';
let activeLayers = { rf: null, sar: null, rivers: null, roads: null, sub_roads: null, priority: null, facilities: null, stage: null };

function switchBasemap(bm) {
  if (activeBasemap === bm) return;
  map.removeLayer(basemaps[activeBasemap]);
  activeBasemap = bm;
  basemaps[bm].addTo(map);
  basemaps[bm].bringToBack();
  document.getElementById('btn-bm-sat').classList.toggle('active-bm', bm === 'sat');
  document.getElementById('btn-bm-osm').classList.toggle('active-bm', bm === 'osm');
  document.getElementById('btn-bm-dark').classList.toggle('active-bm', bm === 'dark');
}

function clearLayer(key) {
  if (activeLayers[key]) {
    map.removeLayer(activeLayers[key]);
    activeLayers[key] = null;
  }
}

function switchModel(mod) {
  const r = REACHES[currentReach];
  if (!r.overlays[mod]) return;
  currentModel = mod;
  const ids = {
    morph_ens: 'btn-mod-morph',
    hand_rf: 'btn-mod-hand',
    base_rf: 'btn-mod-base',
    diff: 'btn-mod-diff',
    ahp: 'btn-mod-ahp',
    depth: 'btn-mod-depth',
  };
  Object.entries(ids).forEach(([k, id]) => {
    const el = document.getElementById(id);
    if (el) el.classList.toggle('active', k === mod);
  });
  renderOverlays();
  renderLegend();
}

function updateOpacity(val) {
  if (activeLayers.rf) activeLayers.rf.setOpacity(parseFloat(val));
}

function toggleLayers() {
  const showSar = document.getElementById('chk-sar').checked;
  const showRiv = document.getElementById('chk-rivers').checked;
  const showRds = document.getElementById('chk-roads').checked;
  const showPri = document.getElementById('chk-priority').checked;
  const showFac = document.getElementById('chk-facilities').checked;

  if (activeLayers.sar) { if (showSar) activeLayers.sar.addTo(map); else map.removeLayer(activeLayers.sar); }
  if (activeLayers.rivers) { if (showRiv) activeLayers.rivers.addTo(map); else map.removeLayer(activeLayers.rivers); }
  if (activeLayers.roads) { if (showRds) activeLayers.roads.addTo(map); else map.removeLayer(activeLayers.roads); }
  if (activeLayers.sub_roads) { if (showRds) activeLayers.sub_roads.addTo(map); else map.removeLayer(activeLayers.sub_roads); }
  if (activeLayers.priority) { if (showPri) activeLayers.priority.addTo(map); else map.removeLayer(activeLayers.priority); }
  if (activeLayers.facilities) { if (showFac) activeLayers.facilities.addTo(map); else map.removeLayer(activeLayers.facilities); }
}

function switchEvent(evKey) {
  currentEvent = evKey;
  document.querySelectorAll('#event-pills .pill').forEach(b => b.classList.toggle('active-ev', b.dataset.ev === evKey));
  renderOverlays();
  renderMetrics();
  if (document.getElementById('analytics-panel').style.display === 'flex') renderAnalyticsCharts();
}

const CHART_MODELS = [
  ['portable_morph_ensemble', 'Morph Ens', '#facc15'],
  ['portable_morph_lgb', 'LightGBM', '#22d3ee'],
  ['portable_morph_xgb', 'XGBoost', '#34d399'],
  ['hand_full_river_rf', 'HAND+Trib RF', '#fb923c'],
  ['baseline_yamuna_rf', 'Yamuna-RF', '#a78bfa'],
  ['nearest_full_rivers', 'Near Full Riv', '#f472b6'],
  ['nearest_yamuna', 'Near Yamuna', '#94a3b8'],
];

function toggleAnalytics(forceState) {
  const panel = document.getElementById('analytics-panel');
  const btn = document.getElementById('btn-analytics');
  const show = typeof forceState === 'boolean' ? forceState : panel.style.display !== 'flex';
  panel.style.display = show ? 'flex' : 'none';
  btn.classList.toggle('active-view', show);
  if (show) renderAnalyticsCharts();
}

function renderSvgLinePlot(svgId, seriesList, xLabels, yMax, refLineY, diag) {
  const svg = document.getElementById(svgId);
  const W = 400, H = 220, pL = 36, pR = 12, pT = 12, pB = 26;
  const pw = W - pL - pR, ph = H - pT - pB;
  const sx = x => pL + x * pw;
  const sy = y => pT + (1 - Math.min(1, Math.max(0, y / yMax))) * ph;

  let out = '';
  [0, 0.25, 0.5, 0.75, 1].forEach(t => {
    const yy = pT + (1 - t) * ph;
    out += `<line x1="${pL}" y1="${yy.toFixed(1)}" x2="${W-pR}" y2="${yy.toFixed(1)}" stroke="rgba(255,255,255,0.08)"/>`;
    out += `<text x="${pL-4}" y="${(yy+3).toFixed(1)}" fill="#94a3b8" font-size="9" text-anchor="end">${(t*yMax).toFixed(yMax>1?0:2)}</text>`;
  });
  xLabels.forEach(([pos, lbl]) => {
    const xx = sx(pos);
    out += `<text x="${xx.toFixed(1)}" y="${H-8}" fill="#94a3b8" font-size="9" text-anchor="middle">${lbl}</text>`;
  });
  if (diag) {
    out += `<line x1="${sx(0)}" y1="${sy(0)}" x2="${sx(1)}" y2="${sy(yMax)}" stroke="#475569" stroke-dasharray="4 3"/>`;
  }
  if (refLineY !== null && refLineY !== undefined) {
    out += `<line x1="${pL}" y1="${sy(refLineY).toFixed(1)}" x2="${W-pR}" y2="${sy(refLineY).toFixed(1)}" stroke="#64748b" stroke-dasharray="4 3"/>`;
  }
  seriesList.forEach(({ pts, color, width }) => {
    if (!pts || !pts.length) return;
    const d = pts.map(([x, y], i) => `${i===0?'M':'L'}${sx(x).toFixed(1)},${sy(y).toFixed(1)}`).join(' ');
    out += `<path d="${d}" fill="none" stroke="${color}" stroke-width="${width || 1.8}"/>`;
  });
  svg.innerHTML = out;
}

function renderAnalyticsCharts() {
  const r = REACHES[currentReach];
  const ev = r.events[currentEvent];
  if (!ev) return;
  document.getElementById('analytics-title').textContent = `Model Plots — ${r.title} (${ev.label})`;
  const curves = ev.curves || {};
  const metrics = ev.metrics || {};

  // 1. ROC Curves
  const rocSeries = CHART_MODELS.map(([k, _, col]) => ({
    pts: (curves[k] && curves[k].roc) ? curves[k].roc : [],
    color: col,
    width: k === 'portable_morph_ensemble' ? 2.6 : 1.6,
  }));
  renderSvgLinePlot('svg-roc', rocSeries, [[0,'0.0'],[0.25,'0.25'],[0.5,'0.5'],[0.75,'0.75'],[1,'1.0 FPR']], 1.0, null, true);
  document.getElementById('leg-roc').innerHTML = CHART_MODELS.map(([k, lbl, col]) =>
    `<span><span class="legend-dot" style="background:${col};"></span>${lbl}: ${metrics[k]?.roc_auc ?? '—'}</span>`
  ).join('');

  // 2. PR Curves & Average Precision
  const prSeries = CHART_MODELS.map(([k, _, col]) => ({
    pts: (curves[k] && curves[k].pr) ? curves[k].pr : [],
    color: col,
    width: k === 'portable_morph_ensemble' ? 2.6 : 1.6,
  }));
  renderSvgLinePlot('svg-pr', prSeries, [[0,'0.0'],[0.25,'0.25'],[0.5,'0.5'],[0.75,'0.75'],[1,'1.0 Rec']], 1.0, ev.prevalence || 0, false);
  document.getElementById('pr-sub').textContent = `Dashed horizontal = flood prevalence (${((ev.prevalence || 0)*100).toFixed(2)}%)`;
  document.getElementById('leg-pr').innerHTML = CHART_MODELS.map(([k, lbl, col]) =>
    `<span><span class="legend-dot" style="background:${col};"></span>${lbl} AP: ${metrics[k]?.average_precision ?? '—'}</span>`
  ).join('');

  // 3. Area-Budget Recall Curves (1, 2, 5, 10, 20 km2)
  const budSeries = CHART_MODELS.map(([k, _, col]) => {
    const arr = (curves[k] && curves[k].area_budget) ? curves[k].area_budget : [];
    return {
      pts: arr.map((b, idx) => [idx / 4, b.recall * 100]),
      color: col,
      width: k === 'portable_morph_ensemble' ? 2.6 : 1.7,
    };
  });
  renderSvgLinePlot('svg-budget', budSeries, [[0,'1km²'],[0.25,'2km²'],[0.5,'5km²'],[0.75,'10km²'],[1,'20km²']], 100, null, false);
  document.getElementById('leg-budget').innerHTML = CHART_MODELS.map(([k, lbl, col]) =>
    `<span><span class="legend-dot" style="background:${col};"></span>${lbl} 5km²: ${metrics[k]?.hits_5km2 ?? '—'}</span>`
  ).join('');

  // 4. ROC-AUC vs AP Bar Chart
  const svgB = document.getElementById('svg-bars');
  const W = 400, H = 220, pL = 34, pR = 10, pT = 14, pB = 46;
  const pw = W - pL - pR, ph = H - pT - pB;
  let bars = '';
  [0, 0.25, 0.5, 0.75, 1].forEach(t => {
    const yy = pT + (1 - t) * ph;
    bars += `<line x1="${pL}" y1="${yy.toFixed(1)}" x2="${W-pR}" y2="${yy.toFixed(1)}" stroke="rgba(255,255,255,0.08)"/>`;
    bars += `<text x="${pL-4}" y="${(yy+3).toFixed(1)}" fill="#94a3b8" font-size="9" text-anchor="end">${t.toFixed(2)}</text>`;
  });
  const bw = pw / CHART_MODELS.length;
  CHART_MODELS.forEach(([k, lbl], idx) => {
    const roc = metrics[k]?.roc_auc ?? 0;
    const ap = metrics[k]?.average_precision ?? 0;
    const x0 = pL + idx * bw + bw * 0.14;
    const w1 = bw * 0.34;
    const hRoc = roc * ph, hAp = ap * ph;
    bars += `<rect x="${x0.toFixed(1)}" y="${(pT+ph-hRoc).toFixed(1)}" width="${w1.toFixed(1)}" height="${hRoc.toFixed(1)}" fill="#38bdf8" rx="2"/>`;
    bars += `<rect x="${(x0+w1+2).toFixed(1)}" y="${(pT+ph-hAp).toFixed(1)}" width="${w1.toFixed(1)}" height="${hAp.toFixed(1)}" fill="#facc15" rx="2"/>`;
    bars += `<text x="${(x0+w1).toFixed(1)}" y="${H-28}" fill="#cbd5e1" font-size="8.5" text-anchor="middle" transform="rotate(-18 ${(x0+w1).toFixed(1)} ${H-28})">${lbl}</text>`;
  });
  bars += `<rect x="${pL}" y="${H-14}" width="8" height="8" fill="#38bdf8"/><text x="${pL+11}" y="${H-7}" fill="#cbd5e1" font-size="9">ROC-AUC</text>`;
  bars += `<rect x="${pL+70}" y="${H-14}" width="8" height="8" fill="#facc15"/><text x="${pL+81}" y="${H-7}" fill="#cbd5e1" font-size="9">Average Precision (AP)</text>`;
  svgB.innerHTML = bars;
}

function renderOverlays() {
  const r = REACHES[currentReach];
  const b = [[r.bounds[0], r.bounds[1]], [r.bounds[2], r.bounds[3]]];
  clearLayer('rf');
  clearLayer('sar');
  const op = parseFloat(document.getElementById('rng-opacity').value);
  const ovB64 = r.overlays[currentModel] || r.overlays.morph_ens;
  activeLayers.rf = L.imageOverlay('data:image/png;base64,' + ovB64, b, { opacity: op }).addTo(map);
  const ev = r.events[currentEvent];
  if (ev) {
    activeLayers.sar = L.imageOverlay('data:image/png;base64,' + ev.sar_png, b, { opacity: 0.9 });
    if (document.getElementById('chk-sar').checked) activeLayers.sar.addTo(map);
  }
}

function renderMetrics() {
  const r = REACHES[currentReach];
  const ev = r.events[currentEvent];
  if (!ev) return;
  let html = `<div class="row"><span class="k">SAR Positives</span><span class="v">${ev.pos_cells.toLocaleString()} (${ev.pos_ha} ha)</span></div>`;
  if (ev.metrics) {
    const m = ev.metrics;
    if (m.portable_morph_ensemble) {
      html += `<div class="row"><span class="k" style="color:#fde047;">Morph Ens (LGB+XGB+RF)</span><span class="v">${m.portable_morph_ensemble.hits_5km2} hits (AUC ${m.portable_morph_ensemble.roc_auc})</span></div>`;
    }
    html += `<div class="row"><span class="k">HAND + Trib RF (5 km²)</span><span class="v">${m.hand_full_river_rf.hits_5km2} hits (AUC ${m.hand_full_river_rf.roc_auc})</span></div>`;
    html += `<div class="row"><span class="k">Yamuna-Only RF (5 km²)</span><span class="v">${m.baseline_yamuna_rf.hits_5km2} hits (AUC ${m.baseline_yamuna_rf.roc_auc})</span></div>`;
    html += `<div class="row"><span class="k">Nearest Full River</span><span class="v">${m.nearest_full_rivers.hits_5km2} hits (AUC ${m.nearest_full_rivers.roc_auc})</span></div>`;
    html += `<div class="row"><span class="k">Nearest Yamuna</span><span class="v">${m.nearest_yamuna.hits_5km2} hits (AUC ${m.nearest_yamuna.roc_auc})</span></div>`;
  }
  document.getElementById('metrics-box').innerHTML = html;
}

function renderExposure() {
  const r = REACHES[currentReach];
  const ex = r.exposure_summary || {};
  let html = `<div class="row"><span class="k">OSM Critical Facilities</span><span class="v">${ex.facilities_total ?? 0} (${ex.facilities_ahp_high ?? 0} AHP High, ${ex.facilities_top5 ?? 0} Top-5km²)</span></div>`;
  if (ex.builtup_proxy) {
    const bp = ex.builtup_proxy;
    html += `<div class="row"><span class="k">Built-up Pop Proxy (AHP High)</span><span class="v">~${(bp.est_pop_in_ahp_high_risk_proxy || 0).toLocaleString()}</span></div>`;
    html += `<div class="row"><span class="k">Built-up Pop Proxy (Top 5km²)</span><span class="v">~${(bp.est_pop_in_top_5km2_rf_proxy || 0).toLocaleString()}</span></div>`;
  }
  if (ex.flood_by_landcover_ha) {
    const lc = ex.flood_by_landcover_ha;
    html += `<div class="row"><span class="k">SAR Flooded Cropland</span><span class="v">${lc['Cropland'] ?? 0} ha</span></div>`;
  }
  document.getElementById('exposure-box').innerHTML = html;
}

function renderLegend() {
  let bar = '';
  if (currentModel === 'ahp') {
    bar = `
      <div style="display:flex;height:10px;border-radius:4px;overflow:hidden;margin:4px 0;">
        <div style="flex:1;background:#22c55e;"></div><div style="flex:1;background:#84cc16;"></div>
        <div style="flex:1;background:#facc15;"></div><div style="flex:1;background:#f97316;"></div>
        <div style="flex:1;background:#ef4444;"></div>
      </div>
      <div class="legend-labels"><span>Very Low</span><span>Mod</span><span>Very High</span></div>`;
  } else if (currentModel === 'depth') {
    bar = `
      <div class="legend-bar" style="background:linear-gradient(90deg,#eff6ff,#60a5fa,#1d4ed8,#1e3a8a);"></div>
      <div class="legend-labels"><span>0.0 m</span><span>1.7 m</span><span>3.5+ m</span></div>`;
  } else if (currentModel === 'diff') {
    bar = `
      <div class="legend-items">
        <span><span class="legend-dot" style="background:#10b981;"></span>Both Top-5km²</span>
        <span><span class="legend-dot" style="background:#f59e0b;"></span>Morph Ens Only</span>
        <span><span class="legend-dot" style="background:#a855f7;"></span>Yamuna-RF Only</span>
      </div>`;
  } else {
    bar = `
      <div class="legend-bar" style="background:linear-gradient(90deg,#ffffb2,#fecc5c,#fd8d3c,#f03b20,#bd0026);"></div>
      <div class="legend-labels"><span>0.0 Low Score</span><span>0.5</span><span>1.0 High Risk</span></div>`;
  }
  bar += `
    <div class="legend-items">
      <span><span class="legend-dot" style="background:#38bdf8;"></span>SAR Water / Yamuna</span>
      <span><span class="legend-dot" style="background:#f59e0b;"></span>Betwa Trib</span>
      <span><span class="legend-dot" style="background:#ef4444;"></span>Hospital/Clinic</span>
      <span><span class="legend-dot" style="background:#f43f5e;"></span>Top-5km² Box</span>
    </div>`;
  document.getElementById('legend-box').innerHTML = bar;
}

function toggleStageLayer() {
  const show = document.getElementById('chk-stage').checked;
  if (show) {
    renderStageFrame(parseInt(document.getElementById('rng-stage').value, 10));
  } else {
    clearLayer('stage');
  }
}

function onStageSlider(idxStr) {
  const chk = document.getElementById('chk-stage');
  if (!chk.checked) chk.checked = true;
  renderStageFrame(parseInt(idxStr, 10));
}

function jumpStage(targetStage) {
  const sim = REACHES.kalpi && REACHES.kalpi.stage_sim;
  if (!sim) return;
  let bestIdx = 0;
  let bestDiff = 1e9;
  sim.frames.forEach((fr, i) => {
    const d = Math.abs(fr.stage_m - targetStage);
    if (d < bestDiff) { bestDiff = d; bestIdx = i; }
  });
  document.getElementById('rng-stage').value = bestIdx;
  document.getElementById('chk-stage').checked = true;
  renderStageFrame(bestIdx);
}

function renderStageFrame(idx) {
  const r = REACHES[currentReach];
  if (!r.stage_sim) return;
  const fr = r.stage_sim.frames[idx];
  if (!fr) return;
  document.getElementById('stage-val-badge').textContent = `${fr.stage_m.toFixed(1)} m MSL`;
  const pillCls = fr.stage_m >= 108.0 ? 'status-danger' : (fr.stage_m >= 107.0 ? 'status-warn' : '');
  const evacTxt = fr.evac_reachable === true
    ? '<span style="color:#6ee7b7;">Reachable</span>'
    : (fr.evac_reachable === false ? `<span style="color:#fda4af;">Severed (${fr.evac_failed_edges} edges cut)</span>` : '—');
  document.getElementById('stage-sim-metrics').innerHTML = `
    <div class="row"><span class="k">CWC Regime</span><span class="v"><span class="status-pill ${pillCls}">${fr.cwc_status}</span></span></div>
    <div class="row"><span class="k">Inundated Area / Vol</span><span class="v">${fr.inundated_area_ha} ha / ${fr.storage_volume_mcm} MCM</span></div>
    <div class="row"><span class="k">Depth (Mean / Max)</span><span class="v">${fr.mean_depth_m} m / ${fr.max_depth_m} m</span></div>
    <div class="row"><span class="k">Submerged Roads</span><span class="v">${fr.submerged_road_km} km (${fr.submerged_road_pct}%)</span></div>
    <div class="row"><span class="k">Tari Bulanda → Tehsil</span><span class="v">${evacTxt}</span></div>
  `;
  clearLayer('stage');
  if (document.getElementById('chk-stage').checked) {
    const b = [[r.bounds[0], r.bounds[1]], [r.bounds[2], r.bounds[3]]];
    activeLayers.stage = L.imageOverlay('data:image/png;base64,' + fr.mask_png, b, { opacity: 0.85 }).addTo(map);
  }
}

function switchReach(reachKey) {
  currentReach = reachKey;
  document.querySelectorAll('#reach-pills .pill').forEach(b => b.classList.remove('active'));
  document.getElementById('btn-reach-' + reachKey).classList.add('active');

  const r = REACHES[reachKey];
  currentEvent = r.default_event;
  document.getElementById('reach-heading').textContent = `${r.title} · ${r.station}`;

  // Disable unavailable model buttons cleanly
  document.getElementById('btn-mod-ahp').disabled = !r.overlays.ahp;
  document.getElementById('btn-mod-depth').disabled = !r.overlays.depth;
  if (!r.overlays[currentModel]) {
    currentModel = 'morph_ens';
    switchModel('morph_ens');
  }

  // Event pills
  const epBox = document.getElementById('event-pills');
  epBox.innerHTML = Object.entries(r.events).map(([k, v]) =>
    `<button class="pill ${k===currentEvent?'active-ev':''}" data-ev="${k}" onclick="switchEvent('${k}')">${v.label}</button>`
  ).join('');

  // CWC telemetry box
  const t = r.cwc_live || {};
  document.getElementById('cwc-box').innerHTML = `
    <div class="row"><span class="k">Live CWC Stage</span><span class="v">${t.latest_level_m ?? '—'} m <span class="status-pill">${r.cwc_alert}</span></span></div>
    <div class="row"><span class="k">24h / 12d Change</span><span class="v">${t.rise_24h_m ?? '—'} m / ${t.rise_12d_m ?? '—'} m</span></div>
    <div class="row"><span class="k">Latest Obs (IST)</span><span class="v">${(t.latest_timestamp_ist || '').slice(0,16)}</span></div>
  `;

  // Stage simulator visibility (Kalpi only)
  clearLayer('stage');
  const simCard = document.getElementById('stage-sim-card');
  if (r.stage_sim) {
    simCard.style.display = 'block';
    document.getElementById('chk-stage').checked = false;
    document.getElementById('rng-stage').max = r.stage_sim.frames.length - 1;
    renderStageFrame(parseInt(document.getElementById('rng-stage').value, 10));
  } else {
    simCard.style.display = 'none';
  }

  // Vector layers
  clearLayer('rivers'); clearLayer('roads'); clearLayer('sub_roads'); clearLayer('priority'); clearLayer('facilities');
  activeLayers.rivers = L.geoJSON(r.rivers, {
    style: f => ({
      color: f.properties.river_role === 'betwa' ? '#f59e0b' : (f.properties.river_role === 'yamuna' ? '#38bdf8' : '#a855f7'),
      weight: f.properties.river_role === 'yamuna' ? 3 : 2.5,
      opacity: 0.9
    })
  });
  activeLayers.roads = L.geoJSON(r.roads, { style: () => ({ color: '#94a3b8', weight: 1.4, opacity: 0.75 }) });
  activeLayers.sub_roads = L.geoJSON(r.submerged_roads, { style: () => ({ color: '#f43f5e', weight: 4.0, opacity: 0.95 }) });
  activeLayers.priority = L.geoJSON(r.priority_5km2, { style: () => ({ color: '#f43f5e', weight: 1, fillOpacity: 0.28 }) });

  const facMarkers = (r.facilities || []).map(f => {
    const isMed = /hospital|clinic|doctors|pharmacy/.test(f.category);
    const isEdu = /school|college|university/.test(f.category);
    const col = isMed ? '#ef4444' : (isEdu ? '#f59e0b' : '#38bdf8');
    const m = L.circleMarker([f.lat, f.lon], {
      radius: 5, color: '#0f172a', weight: 1.2, fillColor: col, fillOpacity: 0.95
    });
    m.bindPopup(`<b>${f.name}</b><br>Type: ${f.category}<br>SAR 2023: ${f.sar_hit ? 'YES' : 'No'} | Top-5km²: ${f.top5_hit ? 'YES' : 'No'}${f.ahp_tier ? ' | AHP Tier: ' + f.ahp_tier : ''}`);
    return m;
  });
  activeLayers.facilities = L.layerGroup(facMarkers);

  renderOverlays();
  toggleLayers();
  renderMetrics();
  renderExposure();
  renderLegend();
  if (document.getElementById('analytics-panel').style.display === 'flex') renderAnalyticsCharts();

  map.fitBounds([[r.bounds[0], r.bounds[1]], [r.bounds[2], r.bounds[3]]]);
}

map.on('click', function(e) {
  const p = REACHES[currentReach].probe;
  const [minLat, minLon, maxLat, maxLon] = p.bounds;
  const lat = e.latlng.lat, lon = e.latlng.lng;
  if (lat < minLat || lat > maxLat || lon < minLon || lon > maxLon) {
    document.getElementById('probe-body').innerHTML = 'Outside active reach bounds.';
    return;
  }
  const row = Math.min(p.rows - 1, Math.max(0, Math.floor((maxLat - lat) / (maxLat - minLat) * p.rows)));
  const col = Math.min(p.cols - 1, Math.max(0, Math.floor((lon - minLon) / (maxLon - minLon) * p.cols)));

  const evRows = Object.entries(REACHES[currentReach].events).map(([ek, evMeta]) => {
    const val = (p.events[ek] && p.events[ek][row]) ? p.events[ek][row][col] : 0;
    const lbl = val === 1 ? 'POSSIBLE NEW WATER (SAR)' : (val === 255 ? 'Missing Coverage' : 'Dry / Permanent Water (0)');
    return `<div class="row"><span class="k">${evMeta.label}</span><span class="v">${lbl}</span></div>`;
  }).join('');

  const ahpRow = p.ahp_tier ? `<div class="row"><span class="k">AHP Tier (1-5)</span><span class="v">${p.ahp_tier[row][col] || '—'}</span></div>` : '';
  const depVal = p.depth_m ? p.depth_m[row][col] : null;
  const depRow = (depVal !== null && depVal >= 0) ? `<div class="row"><span class="k">2D Hydraulic Depth</span><span class="v">${depVal} m</span></div>` : '';

  document.getElementById('probe-body').innerHTML = `
    <div class="row"><span class="k">Coordinates</span><span class="v">${lat.toFixed(5)}, ${lon.toFixed(5)}</span></div>
    <div class="row"><span class="k">DEM Elevation</span><span class="v">${p.elevation[row][col]} m MSL</span></div>
    <div class="row"><span class="k">Rel. Height (Yamuna)</span><span class="v">${p.rel_height[row][col]} m</span></div>
    <div class="row"><span class="k">HAND (Nearest River)</span><span class="v">${p.hand_river[row][col]} m</span></div>
    <div class="row"><span class="k">TPI (150 m Local Relief)</span><span class="v">${p.tpi_150[row][col]} m</span></div>
    <div class="row"><span class="k">Terrain Slope</span><span class="v">${p.slope[row][col]}°</span></div>
    <div class="row"><span class="k">Dist (Yamuna / Full)</span><span class="v">${p.yamuna_dist[row][col]} m / ${p.full_river_dist[row][col]} m</span></div>
    <div class="row"><span class="k" style="color:#fde047;">Morphometry Ens Score</span><span class="v">${p.prob_morph[row][col]}</span></div>
    <div class="row"><span class="k">HAND + Trib RF Score</span><span class="v">${p.prob_hand[row][col]}</span></div>
    <div class="row"><span class="k">Yamuna-Only RF Score</span><span class="v">${p.prob_base[row][col]}</span></div>
    ${ahpRow}${depRow}${evRows}
  `;
});

switchReach('kalpi');
</script>
</body>
</html>
"""
    html = html_template.replace("__REACHES_JSON__", data_json).replace("__SUMMARY_JSON__", summary_json)
    out_html = ROOT / "interactive_flood_map.html"
    out_html.write_text(html, encoding="utf-8")
    print(f"Built upgraded 6-reach interactive_flood_map.html ({out_html.stat().st_size / 1024:.1f} KB)")
    return out_html


if __name__ == "__main__":
    main()
