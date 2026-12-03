"""Live CWC Hourly Gauge Monitor, ASF Sentinel-1 Triggering, and Top 5 km2 Priority Exporter.

Queries the live Central Water Commission (CWC) HHS API across all 6 Lower Yamuna stations,
computes recent 24h / 72h / 12-day stage rises, optionally checks ASF for recent Sentinel-1 passes,
and runs the Stage-Conditioned Hybrid Model (Bank-Proximity + HAND RF) to export top-5-km2
priority inspection GeoJSON polygons.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import requests
from scipy.ndimage import gaussian_filter
from scipy.stats import rankdata
from sklearn.ensemble import RandomForestClassifier
import lightgbm as lgb
import xgboost as xgb

from analysis.geo_io import utm44n_to_wgs84
from analysis.hand_and_tributaries import _load_reach_terrain, extract_portable_features, pct_rank
from analysis.stage_hybrid_model import logistic_gate

ROOT = Path(__file__).resolve().parents[1]
CWC_API = "https://ffs.india-water.gov.in/iam/api/new-entry-data/specification/"
ASF_API = "https://api.daac.asf.alaska.edu/services/search/param"
IST = timezone(timedelta(hours=5, minutes=30))

STATIONS = {
    "agra": {"station": "001-LYDAGRA", "name": "Agra", "bounds": [78.015, 27.100, 78.155, 27.290], "warning_m": 151.4, "danger_m": 152.4},
    "bateshwar": {"station": "033-LYDAGRA", "name": "Bateshwar", "bounds": [78.51, 26.88, 78.64, 27.00], "warning_m": None, "danger_m": None},
    "etawah": {"station": "002-LYDAGRA", "name": "Etawah", "bounds": [78.92, 26.69, 79.05, 26.81], "warning_m": 120.92, "danger_m": 121.92},
    "auraiya": {"station": "005-LYDAGRA", "name": "Auraiya", "bounds": [79.42, 26.37, 79.55, 26.49], "warning_m": 112.0, "danger_m": 113.0},
    "kalpi": {"station": "006-LYDAGR", "name": "Kalpi", "bounds": [79.70, 26.10, 79.80, 26.16], "warning_m": 107.0, "danger_m": 108.0},
    "hamirpur": {"station": "016-LYDAGRA", "name": "Hamirpur", "bounds": [80.09, 25.90, 80.22, 26.02], "warning_m": 102.63, "danger_m": 103.63},
}


def fetch_cwc_station_latest(station_code: str, timeout: int = 15) -> dict:
    """Fetch recent hourly HHS telemetry from CWC API for a station."""
    spec = {
        "where": {"expression": {"fieldName": "id.stationCode", "operator": "eq", "valueIsRelationField": False, "value": station_code}},
        "and": {"expression": {"fieldName": "id.datatypeCode", "operator": "eq", "valueIsRelationField": False, "value": "HHS"}},
    }
    r = requests.get(CWC_API, params={"specification": json.dumps(spec, separators=(",", ":"))}, timeout=timeout)
    r.raise_for_status()
    rows = r.json()
    series = []
    for row in rows:
        key = row.get("id", {})
        val = row.get("dataValidatedValue") if row.get("dataValidatedValue") is not None else row.get("dataValue")
        if val is not None and 0 < float(val) < 300:
            series.append((key["dataTime"], float(val)))
    series.sort(key=lambda x: x[0])
    if not series:
        return {"status": "no_readings"}

    latest_ts, latest_val = series[-1]
    latest_dt = datetime.fromisoformat(latest_ts)

    def val_near_hours_ago(hours: int) -> float | None:
        target = (latest_dt - timedelta(hours=hours)).isoformat()[:19]
        prior = [v for t, v in series if t <= target]
        return prior[-1] if prior else None

    v24 = val_near_hours_ago(24)
    v72 = val_near_hours_ago(72)
    v12d = val_near_hours_ago(24 * 12)
    return {
        "status": "live",
        "latest_timestamp_ist": latest_ts + "+05:30",
        "latest_level_m": round(latest_val, 3),
        "rise_24h_m": round(latest_val - v24, 3) if v24 is not None else None,
        "rise_72h_m": round(latest_val - v72, 3) if v72 is not None else None,
        "rise_12d_m": round(latest_val - v12d, 3) if v12d is not None else None,
        "record_count": len(series),
    }


def query_latest_sentinel1(bounds: list[float], days_back: int = 24) -> list[dict]:
    """Query ASF DAAC for the most recent Sentinel-1A GRD_HD scenes intersecting bounds."""
    w, s, e, n = bounds
    wkt = f"POLYGON(({w} {s},{e} {s},{e} {n},{w} {n},{w} {s}))"
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days_back)
    r = requests.get(
        ASF_API,
        params={
            "platform": "Sentinel-1A",
            "processingLevel": "GRD_HD",
            "intersectsWith": wkt,
            "start": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "end": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "output": "geojson",
        },
        timeout=15,
    )
    r.raise_for_status()
    feats = r.json().get("features", [])
    return [
        {
            "scene": f["properties"]["fileName"],
            "start_utc": f["properties"]["startTime"],
            "relative_orbit": f["properties"].get("pathNumber"),
            "direction": f["properties"].get("flightDirection"),
            "url": f["properties"].get("url"),
        }
        for f in feats[:5]
    ]


def export_top_5km2_priority_geojson(reach: str, terrain: dict, hybrid_score: np.ndarray, out_path: Path, budget_km2: float = 5.0) -> dict:
    """Export top-budget priority cells as WGS84 GeoJSON boxes (merged/decimated for compact GIS display)."""
    valid = np.isfinite(hybrid_score)
    flat_scores = hybrid_score[valid]
    max_cells = int(budget_km2 / terrain["cell_area_km2"])
    cutoff = float(np.partition(flat_scores, -max_cells)[-max_cells]) if len(flat_scores) > max_cells else float(np.min(flat_scores))
    selected = valid & (hybrid_score >= cutoff)

    # Export connected/block-sampled priority squares as GeoJSON features
    gt = terrain["geotransform"]
    x0, dx, _, y0, _, dy = gt
    rows, cols = np.where(selected)
    # Group into 3x3 (90 m) blocks if dense so GeoJSON remains fast & compact for web/QGIS
    block_map: dict[tuple[int, int], list[float]] = {}
    for r, c in zip(rows, cols):
        key = (int(r // 3), int(c // 3))
        block_map.setdefault(key, []).append(float(hybrid_score[r, c]))

    features = []
    for (br, bc), vals in block_map.items():
        r0, r1 = br * 3, min(terrain["shape"][0], (br + 1) * 3)
        c0, c1 = bc * 3, min(terrain["shape"][1], (bc + 1) * 3)
        ux0, uy0 = x0 + c0 * dx, y0 + r0 * dy
        ux1, uy1 = x0 + c1 * dx, y0 + r1 * dy
        lon0, lat0 = utm44n_to_wgs84(ux0, uy1)
        lon1, lat1 = utm44n_to_wgs84(ux1, uy0)
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "reach": reach,
                    "mean_priority_score": round(float(np.mean(vals)), 4),
                    "flagged_30m_cells": len(vals),
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[round(lon0, 5), round(lat0, 5)], [round(lon1, 5), round(lat0, 5)], [round(lon1, 5), round(lat1, 5)], [round(lon0, 5), round(lat1, 5)], [round(lon0, 5), round(lat0, 5)]]],
                },
            }
        )
    gj = {"type": "FeatureCollection", "features": features}
    out_path.write_text(json.dumps(gj))
    return {"flagged_cells": int(selected.sum()), "flagged_km2": round(float(selected.sum()) * terrain["cell_area_km2"], 4), "geojson_blocks": len(features), "path": str(out_path.relative_to(ROOT))}


def run_monitor(rise_trigger_m: float = 0.5, query_asf: bool = True, export_priority: bool = True) -> dict:
    from analysis.geo_io import read_geotiff

    settings = json.loads((ROOT / "analysis/model-settings.json").read_text())
    # Train portable Agra Morphometry Ensemble (RF + LightGBM + XGBoost) once if exporting priority GeoJSONs
    ens_models = None
    if export_priority:
        t_agra = _load_reach_terrain("agra")
        y_agra = read_geotiff(ROOT / "pilot-data/agra-possible-new-water.tif", as_float=False)["array"]
        X_ag_grid = extract_portable_features(t_agra)
        v = np.isfinite(X_ag_grid).all(axis=-1) & np.isin(y_agra, [0, 1])
        X_tr = X_ag_grid[v]
        y_tr = (y_agra[v] == 1).astype(int)
        pw = float((y_tr == 0).sum() / max(y_tr.sum(), 1))
        seed = settings["seed"]
        m_rf = RandomForestClassifier(n_estimators=100, max_depth=12, class_weight="balanced", random_state=seed, n_jobs=-1).fit(X_tr, y_tr)
        m_lgb = lgb.LGBMClassifier(n_estimators=200, learning_rate=0.04, num_leaves=24, min_child_samples=50, scale_pos_weight=pw, subsample=0.8, colsample_bytree=0.8, random_state=seed, n_jobs=-1, verbose=-1).fit(X_tr, y_tr)
        m_xgb = xgb.XGBClassifier(n_estimators=200, learning_rate=0.04, max_depth=5, min_child_weight=20, scale_pos_weight=pw, subsample=0.8, colsample_bytree=0.8, random_state=seed, n_jobs=-1, eval_metric="logloss").fit(X_tr, y_tr)
        ens_models = (m_rf, m_lgb, m_xgb)

    report = {
        "checked_at_ist": datetime.now(IST).isoformat(),
        "rise_trigger_threshold_m": rise_trigger_m,
        "stations": {},
    }

    for reach, cfg in STATIONS.items():
        try:
            tele = fetch_cwc_station_latest(cfg["station"])
        except Exception as exc:
            tele = {"status": "offline_or_error", "error": str(exc)}

        lvl = tele.get("latest_level_m")
        rise_12d = tele.get("rise_12d_m") or 0.0
        rise_24h = tele.get("rise_24h_m") or 0.0
        max_rise = max(rise_12d, rise_24h)

        alert_level = "NORMAL"
        if cfg["danger_m"] and lvl is not None and lvl >= cfg["danger_m"]:
            alert_level = "DANGER_EXCEEDED"
        elif cfg["warning_m"] and lvl is not None and lvl >= cfg["warning_m"]:
            alert_level = "WARNING_EXCEEDED"
        elif max_rise >= rise_trigger_m:
            alert_level = "RISE_TRIGGERED"

        asf_scenes = []
        if query_asf:
            try:
                asf_scenes = query_latest_sentinel1(cfg["bounds"])
            except Exception as exc:
                asf_scenes = [{"error": str(exc)}]

        priority_export = None
        if export_priority and ens_models is not None:
            tr = _load_reach_terrain(reach)
            h, w = tr["shape"]
            X_r_grid = extract_portable_features(tr)
            v = np.isfinite(X_r_grid).all(axis=-1)
            X_r = X_r_grid[v]
            m_rf, m_lgb, m_xgb = ens_models
            ens_v = (pct_rank(m_rf.predict_proba(X_r)[:, 1]) + pct_rank(m_lgb.predict_proba(X_r)[:, 1]) + pct_rank(m_xgb.predict_proba(X_r)[:, 1])) / 3.0
            ens_grid = np.zeros((h, w), dtype=np.float32)
            ens_grid[v] = ens_v
            rf_rank = pct_rank(gaussian_filter(ens_grid, sigma=0.7)[v])
            bank_rank = pct_rank(-tr["dist_full_rivers"][v])
            gate_w = logistic_gate(max_rise, h0=1.0, scale=0.25)
            comb = np.full((h, w), np.nan, dtype=np.float32)
            comb[v] = (1.0 - gate_w) * bank_rank + gate_w * rf_rank
            out_gj = ROOT / "exposure" / f"priority_5km2_{reach}.geojson"
            priority_export = export_top_5km2_priority_geojson(reach, tr, comb, out_gj, 5.0)
            priority_export["stage_gate_terrain_weight"] = round(gate_w, 4)
            priority_export["model"] = "stage_hybrid_portable_morph_ensemble"

        report["stations"][reach] = {
            "station_code": cfg["station"],
            "station_name": cfg["name"],
            "warning_level_m": cfg["warning_m"],
            "danger_level_m": cfg["danger_m"],
            "telemetry": tele,
            "alert_status": alert_level,
            "recent_sentinel1_passes": asf_scenes,
            "priority_5km2_export": priority_export,
        }

    out_json = ROOT / "exposure/live_cwc_alert_status.json"
    out_json.write_text(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-asf", action="store_true")
    parser.add_argument("--no-export", action="store_true")
    args = parser.parse_args()
    rep = run_monitor(query_asf=not args.no_asf, export_priority=not args.no_export)
    for reach, st in rep["stations"].items():
        t = st["telemetry"]
        print(
            f"{reach:10s} ({st['station_code']}): status={st['alert_status']:16s} | "
            f"level={t.get('latest_level_m')} m | 24h={t.get('rise_24h_m')} | 12d={t.get('rise_12d_m')} | "
            f"S1_passes={len(st['recent_sentinel1_passes'])}"
        )
