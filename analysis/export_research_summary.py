"""Aggregate verified repository outputs into frontend/public/data/research-atlas.json.

Pure read-only export: does NOT retrain models, alter predictions, or modify
existing manifest/reach/response JSON schemas verified by verify_outputs.py.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np

from analysis.geo_io import read_geotiff

ROOT = Path(__file__).resolve().parents[1]
OUT_PATH = ROOT / "frontend/public/data/research-atlas.json"

MASK_PATHS: dict[tuple[str, str], Path] = {
    ("agra", "2023"): ROOT / "pilot-data/agra-possible-new-water.tif",
    ("agra", "2024"): ROOT / "pilot-data/event-2024/agra-possible-new-water.tif",
    ("bateshwar", "2023"): ROOT / "reaches/bateshwar/bateshwar-possible-new-water.tif",
    ("bateshwar", "2024"): ROOT / "reaches/bateshwar/event-2024/bateshwar-possible-new-water.tif",
    ("bateshwar", "2022"): ROOT / "reaches/bateshwar/event-2022/bateshwar-possible-new-water.tif",
    ("etawah", "2023"): ROOT / "reaches/etawah/etawah-possible-new-water.tif",
    ("auraiya", "2023"): ROOT / "reaches/auraiya/auraiya-possible-new-water.tif",
    ("auraiya", "2022"): ROOT / "reaches/auraiya/event-2022/auraiya-possible-new-water.tif",
    ("kalpi", "2023"): ROOT / "regional/kalpi-possible-new-water.tif",
    ("kalpi", "2022"): ROOT / "regional/event-2022/kalpi-possible-new-water.tif",
    ("hamirpur", "2022"): ROOT / "reaches/hamirpur/hamirpur-possible-new-water.tif",
    ("hamirpur", "2023"): ROOT / "reaches/hamirpur/event-2023/hamirpur-possible-new-water.tif",
}

ELEV_DIST_PATHS: dict[str, tuple[Path, Path]] = {
    "agra": (ROOT / "pilot-data/agra-pilot-elevation.tif", ROOT / "pilot-data/agra-pilot-river-distance-metres.tif"),
    "bateshwar": (ROOT / "reaches/bateshwar/bateshwar-elevation.tif", ROOT / "reaches/bateshwar/bateshwar-river-distance-metres.tif"),
    "etawah": (ROOT / "reaches/etawah/etawah-elevation.tif", ROOT / "reaches/etawah/etawah-river-distance-metres.tif"),
    "auraiya": (ROOT / "reaches/auraiya/auraiya-elevation.tif", ROOT / "reaches/auraiya/auraiya-river-distance-metres.tif"),
    "kalpi": (ROOT / "regional/kalpi-elevation.tif", ROOT / "regional/kalpi-river-distance-metres.tif"),
    "hamirpur": (ROOT / "reaches/hamirpur/hamirpur-elevation.tif", ROOT / "reaches/hamirpur/hamirpur-river-distance-metres.tif"),
}


def load_json(rel_path: str | Path) -> Any:
    path = rel_path if isinstance(rel_path, Path) else ROOT / rel_path
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _compute_near_river_median(reach: str) -> float | None:
    dem_p, dist_p = ELEV_DIST_PATHS[reach]
    if not (dem_p.exists() and dist_p.exists()):
        return None
    dem = read_geotiff(dem_p)["array"]
    dist = read_geotiff(dist_p)["array"]
    near = np.isfinite(dem) & np.isfinite(dist) & (dist >= 0) & (dist <= 100)
    if not np.any(near):
        return None
    return round(float(np.nanmedian(dem[near])), 2)


def _load_gauge_matches_by_reach_event(station_map: dict[str, str]) -> dict[tuple[str, str], dict[str, Any]]:
    out: dict[tuple[str, str], dict[str, Any]] = {}

    # 1. Agra & Kalpi from regional/gauge-scene-matches.json
    gsm = load_json("regional/gauge-scene-matches.json") or {}
    station_to_reach = {code: r for r, code in station_map.items()}
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for m in gsm.get("matches", []):
        rkey = station_to_reach.get(m["station"])
        if not rkey:
            continue
        year = m["pass_ist"][:4]
        grouped.setdefault((rkey, year), []).append(m)

    for (rkey, year), rows in grouped.items():
        rows_sorted = sorted(rows, key=lambda x: x["pass_ist"])
        if len(rows_sorted) == 2:
            b, d = rows_sorted
            lag_b = round((datetime.fromisoformat(b["pass_ist"]) - datetime.fromisoformat(b["observed_at_ist"])).total_seconds() / 60.0, 1)
            lag_d = round((datetime.fromisoformat(d["pass_ist"]) - datetime.fromisoformat(d["observed_at_ist"])).total_seconds() / 60.0, 1)
            out[(rkey, year)] = {
                "station": b["station"],
                "before_pass_ist": b["pass_ist"],
                "during_pass_ist": d["pass_ist"],
                "before_observed_ist": b["observed_at_ist"],
                "during_observed_ist": d["observed_at_ist"],
                "before_level_m": round(float(b["level_m"]), 2),
                "during_level_m": round(float(d["level_m"]), 2),
                "rise_m": round(float(d["level_m"]) - float(b["level_m"]), 2),
                "lag_minutes": [lag_b, lag_d],
                "previous_day_mean_during_m": round(float(d["previous_day_mean_m"]), 2) if d.get("previous_day_mean_m") is not None else None,
                "source": gsm.get("source"),
            }

    # 2. Bateshwar, Etawah, Auraiya, Hamirpur from reaches/**/gauge-matches.json
    for rkey in ("bateshwar", "etawah", "auraiya", "hamirpur"):
        for gpath in sorted((ROOT / "reaches" / rkey).glob("**/gauge-matches.json")):
            gd = load_json(gpath)
            if not gd or len(gd.get("matches", [])) != 2:
                continue
            rows_sorted = sorted(gd["matches"], key=lambda x: x["pass_ist"])
            b, d = rows_sorted
            year = d["pass_ist"][:4]
            b_obs = b.get("observed_ist") or b.get("observed_at_ist")
            d_obs = d.get("observed_ist") or d.get("observed_at_ist")
            lag_b = round((datetime.fromisoformat(b["pass_ist"]) - datetime.fromisoformat(b_obs)).total_seconds() / 60.0, 1) if b_obs else None
            lag_d = round((datetime.fromisoformat(d["pass_ist"]) - datetime.fromisoformat(d_obs)).total_seconds() / 60.0, 1) if d_obs else None
            out[(rkey, year)] = {
                "station": gd.get("station", station_map.get(rkey)),
                "before_pass_ist": b["pass_ist"],
                "during_pass_ist": d["pass_ist"],
                "before_observed_ist": b_obs,
                "during_observed_ist": d_obs,
                "before_level_m": round(float(b["level_m"]), 2),
                "during_level_m": round(float(d["level_m"]), 2),
                "rise_m": round(float(d["level_m"]) - float(b["level_m"]), 2),
                "lag_minutes": [lag_b, lag_d],
                "previous_day_mean_during_m": None,
                "source": gd.get("source"),
            }
    return out


def main() -> Path:
    manifest = load_json("frontend/public/data/manifest.json")
    live_cwc = load_json("exposure/live_cwc_alert_status.json") or {"stations": {}}
    hand_bench = load_json("regional/hand_transfer_benchmark.json") or {}
    stage_hybrid = load_json("regional/stage_hybrid_benchmark.json") or {}
    prep_summary = load_json("regional/reach_terrain_preparation_summary.json") or {}
    fresh_manifest = load_json("regional/fresh_episode_experiment_manifest.json") or {}
    ham22_manifest = load_json("regional/hamirpur_experiment_manifest.json") or {}
    ham23_manifest = load_json("regional/hamirpur_july_2023_manifest.json") or {}
    opt_agra24 = load_json("regional/optical_corroboration_and_candidate_events.json") or {}
    opt_fresh = load_json("regional/fresh_episode_optical_disagreement.json") or {}
    opt_ham = load_json("regional/hamirpur_optical_corroboration_summary.json") or {}
    fusion = load_json("regional/multi_sensor_fusion_results.json") or {}
    audit = load_json("regional/label_cleanup_and_dem_audit.json") or {}
    adv_ml = load_json("regional/advanced_ml_benchmark_results.json") or {}
    ablation = load_json("regional/ablation_study_results.json") or {}
    xai = load_json("exposure/xai_physical_response_curves.json") or {}
    gauge_loo = load_json("regional/event-held-out-gauge-comparison.json") or {}
    multi_ev = load_json("regional/multi_event_benchmark_results.json") or {}
    multi_reach = load_json("regional/multi_reach_transfer_summary.json") or {}
    ham22_either = load_json("reaches/hamirpur/either_river_comparison_2022.json") or {}
    ham23_either = load_json("reaches/hamirpur/event-2023/evaluation.json") or {}
    lc_exp = load_json("exposure/exposure_analysis_results.json") or {}
    hyd_depth = load_json("exposure/hydraulic_depth_results.json") or {}
    flat_depth = load_json("exposure/flood_depth_volume_results.json") or {}
    roads_exp = load_json("exposure/road_infrastructure_exposure_results.json") or {}
    fac_exp = load_json("exposure/facility_and_population_exposure.json") or {}
    stage_curves = load_json("exposure/gauge_stage_inundation_curves.json") or {}
    evac_sev = load_json("exposure/network_evacuation_severance.json") or {}

    station_map = {r["key"]: r["station"] for r in manifest["reaches"]}
    gauge_matches = _load_gauge_matches_by_reach_event(station_map)

    # Study reaches registry (all values computed from existing files)
    study_reaches = []
    reach_roles = {
        "agra": "Training & Development Reach",
        "bateshwar": "Downstream Transfer Reach",
        "etawah": "Downstream Transfer Reach",
        "auraiya": "Downstream Transfer Reach",
        "kalpi": "Primary Holdout Reach",
        "hamirpur": "Confluence Spatial Transfer Reach",
    }

    for r_meta in manifest["reaches"]:
        rkey = r_meta["key"]
        r_payload = load_json(f"frontend/public/data/reaches/{rkey}.json") or {}
        dem_p, _ = ELEV_DIST_PATHS[rkey]
        dem_g = read_geotiff(dem_p)
        h, w = dem_g["shape"]
        dem_arr = dem_g["array"]
        cwc_st = live_cwc.get("stations", {}).get(rkey, {})
        ahp_res = load_json(f"susceptibility/{rkey}/results.json")

        study_reaches.append({
            "key": rkey,
            "title": r_meta["title"],
            "shortLabel": r_meta["shortLabel"],
            "station": r_meta["station"],
            "role": reach_roles.get(rkey, "Study Reach"),
            "bounds": r_payload.get("bounds"),
            "rivers": r_payload.get("rivers"),
            "grid_shape": [int(h), int(w)],
            "total_cells": int(h * w),
            "cell_area_km2": round(float(dem_g["pixel_area_km2"]), 6),
            "dem_min_m": round(float(np.nanmin(dem_arr)), 2),
            "dem_max_m": round(float(np.nanmax(dem_arr)), 2),
            "near_river_median_m": _compute_near_river_median(rkey),
            "mapped_rivers": hand_bench.get("reaches_river_networks", {}).get(rkey, []),
            "event_keys": list((r_payload.get("events") or {}).keys()),
            "overlays_available": {k: bool(v) for k, v in (r_payload.get("overlays") or {}).items()},
            "has_stage_simulator": bool(r_payload.get("stage_sim")),
            "has_full_road_classification": rkey in roads_exp,
            "has_ahp_local": ahp_res is not None,
            "facilities_count": len(r_payload.get("facilities") or []),
            "warning_level_m": cwc_st.get("warning_level_m"),
            "danger_level_m": cwc_st.get("danger_level_m"),
            "cwc_telemetry": cwc_st.get("telemetry"),
            "cwc_alert_status": cwc_st.get("alert_status"),
            "negative_flow_share": (prep_summary.get(rkey) or {}).get("negative_flow_accumulation_share"),
        })

    # Episodes registry across all reach-events
    episodes_catalog = []
    for r_meta in manifest["reaches"]:
        rkey = r_meta["key"]
        r_payload = load_json(f"frontend/public/data/reaches/{rkey}.json") or {}
        for ev_key, ev_data in (r_payload.get("events") or {}).items():
            mask_p = MASK_PATHS.get((rkey, ev_key))
            valid_cells = missing_cells = pos_cells = 0
            if mask_p and mask_p.exists():
                m_arr = read_geotiff(mask_p, as_float=False)["array"]
                valid_cells = int(np.isin(m_arr, [0, 1]).sum())
                missing_cells = int((m_arr == 255).sum())
                pos_cells = int((m_arr == 1).sum())

            resp_data = load_json(f"frontend/public/data/response/{rkey}-{ev_key}.json") or {}
            g_match = gauge_matches.get((rkey, ev_key))
            bench_match = next(
                (x for x in hand_bench.get("evaluations", []) if x["reach"] == rkey and ev_key in x["episode"]),
                None,
            )

            # Optical corroboration mapping
            optical_info: dict[str, Any] | None = None
            if (rkey, ev_key) == ("agra", "2024") and opt_agra24.get("optical_comparison"):
                oc = opt_agra24["optical_comparison"]
                optical_info = {
                    "type": "scene_pair_audit",
                    "status": "cloud_obscured",
                    "clear_both": oc["clear_both"],
                    "confirmed_new_water": oc["optical_new_water"],
                    "radar_positive": oc["radar_positive"],
                    "scenes": opt_agra24.get("sentinel2_optical_scenes_agra_july2024"),
                    "note": "Before scene had 99.997% tile cloud cover; 0 of 96 radar positives were clear on both dates.",
                }
            elif f"{rkey}_{ev_key}" in opt_fresh:
                of = opt_fresh[f"{rkey}_{ev_key}"]
                ov = of["disagreement_overall"]
                optical_info = {
                    "type": "5km2_disagreement_audit",
                    "status": "cloud_obscured" if ov["clear_both"] == 0 else "nearly_all_obscured",
                    "disagreement_cells": ov["cells"],
                    "clear_both": ov["clear_both"],
                    "confirmed_new_water": ov["optical_new_water"],
                    "unresolved": ov["unresolved"],
                    "scenes": of.get("sentinel2_scenes"),
                    "note": f"{ov['unresolved']} of {ov['cells']} 5 km² model-disagreement cells were cloud/shadow unresolved.",
                }
            elif rkey == "hamirpur":
                h_key = "august_2022" if ev_key == "2022" else "july_2023"
                ho = opt_ham.get(h_key, {}).get("primary_evaluation")
                if ho:
                    g_all = ho["groups"]["all_radar_positive"]
                    optical_info = {
                        "type": "full_reach_optical_audit",
                        "status": "corroborated" if g_all["clear_both"] > 0 else "cloud_obscured",
                        "study_window_clear_pct": ho["study_window_clear_pct"],
                        "radar_positive": g_all["total_cells"],
                        "clear_both": g_all["clear_both"],
                        "confirmed_new_water": g_all["land_to_water"],
                        "water_both_dates": g_all["water_both_dates"],
                        "clear_land_both": g_all["clear_land_both"],
                        "unresolved": g_all["unresolved"],
                        "supported_fraction_among_clear": g_all["supported_fraction_among_clear"],
                        "scenes": ho.get("sentinel2_scenes"),
                        "note": (
                            f"{g_all['land_to_water']} of {g_all['clear_both']} clear radar-positive cells confirmed as land-to-water ({round(100 * g_all['supported_fraction_among_clear'], 1)}%); {g_all['unresolved']} cloud/shadow unresolved."
                            if g_all["clear_both"] > 0
                            else "During-flood Sentinel-2 scene was 100% cloud-covered across the study window."
                        ),
                    }

            # Freeze verification metadata where applicable
            freeze_info: dict[str, Any] | None = None
            if rkey in fresh_manifest.get("frozen_predictions", {}) and ev_key in ("2022", "2024"):
                fp = fresh_manifest["frozen_predictions"][rkey]
                freeze_info = {"protocol": "SHA-256 pre-registered blind evaluation", "rf_sha256": fp["rf_probability_sha256"]}
            elif rkey == "kalpi" and ev_key == "2022":
                k22 = load_json("regional/event-2022/evaluation.json")
                if k22:
                    freeze_info = {"protocol": "SHA-256 frozen Agra RF evaluation", "rf_sha256": k22["score_array_sha256"]}
            elif rkey == "hamirpur" and ev_key == "2022":
                freeze_info = {"protocol": "SHA-256 frozen spatial transfer", "rf_sha256": ham22_manifest.get("frozen_predictions", {}).get("rf_probability_sha256")}
            elif rkey == "hamirpur" and ev_key == "2023":
                freeze_info = {"protocol": "SHA-256 frozen spatial transfer", "rf_sha256": ham23_manifest.get("frozen_predictions", {}).get("rf_probability_sha256")}

            sites = resp_data.get("sites", [])
            episodes_catalog.append({
                "reach": rkey,
                "reach_title": r_meta["title"],
                "event_key": ev_key,
                "episode_label": resp_data.get("episode") or ev_data.get("label"),
                "display_label": ev_data.get("label"),
                "before_date": resp_data.get("before_date"),
                "during_date": resp_data.get("during_date"),
                "valid_cells": valid_cells,
                "missing_cells": missing_cells,
                "radar_positive_cells": pos_cells,
                "possible_water_ha": round(pos_cells * 0.09, 2),
                "observed_area_km2": round(valid_cells * 0.0009, 2),
                "prevalence_pct": bench_match["prevalence_pct"] if bench_match else round(100.0 * pos_cells / max(valid_cells, 1), 4),
                "expected_random_5km2": bench_match["expected_random_5km2"] if bench_match else None,
                "is_training_event": bool(bench_match.get("is_training_event")) if bench_match else (rkey == "agra" and ev_key == "2023"),
                "gauge": g_match,
                "optical": optical_info,
                "freeze": freeze_info,
                "settlement_count": len(sites),
                "sites_with_detections": sum(1 for s in sites if s.get("radar_cells", 0) > 0),
                "sites_without_detections": sum(1 for s in sites if s.get("observed_cells", 0) > 0 and s.get("radar_cells", 0) == 0),
            })

    # AHP susceptibility summary
    ahp_reaches = {}
    for rkey in ("agra", "bateshwar", "etawah", "auraiya"):
        res = load_json(f"susceptibility/{rkey}/results.json")
        if res:
            ahp_reaches[rkey] = res

    # Strip heavy route geometries from evacuation_severance (already in response/kalpi-2023.json)
    evac_summary = {
        k: v for k, v in evac_sev.items() if k not in ("baseline_route",)
    }
    if "evacuation_simulation" in evac_summary:
        evac_summary["evacuation_simulation"] = [
            {k: v for k, v in row.items() if k != "route"}
            for row in evac_summary["evacuation_simulation"]
        ]

    payload = {
        "generated_at_note": "Aggregated strictly from verified repository outputs",
        "cwc_snapshot_checked_at_ist": live_cwc.get("checked_at_ist"),
        "study_reaches": study_reaches,
        "episodes": episodes_catalog,
        "ahp": {
            "reaches": ahp_reaches,
            "kalpi_transferred_auc": (adv_ml.get("kalpi_holdout_auc") or {}).get("Fixed 5-Factor AHP"),
        },
        "agra_kalpi_benchmark": {
            "benchmark": adv_ml,
            "ablation": ablation,
            "xai_response_curves": xai,
        },
        "hand_transfer": hand_bench,
        "stage_hybrid": stage_hybrid,
        "gauge_loo_experiments": {
            "leave_one_event_out": gauge_loo,
            "kalpi_multi_event": multi_ev,
        },
        "hamirpur_confluence": {
            "august_2022": ham22_either,
            "july_2023": ham23_either,
            "multi_reach_ordered": multi_reach.get("all_evaluations_ordered", []),
        },
        "optical_and_fusion": {
            "hamirpur": opt_ham,
            "fresh_disagreement": opt_fresh,
            "agra_2024": opt_agra24,
            "multi_sensor_fusion": fusion,
        },
        "label_and_dem_audit": audit,
        "exposure": {
            "landcover": lc_exp,
            "hydraulic_depth": hyd_depth,
            "flat_pool_depth": flat_depth,
            "roads": roads_exp,
            "facilities_and_population_proxy": fac_exp,
        },
        "scenarios": {
            "kalpi_stage_curves": stage_curves,
            "kalpi_evacuation_severance": evac_summary,
        },
    }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    print(f"Exported {OUT_PATH.relative_to(ROOT)} ({OUT_PATH.stat().st_size / 1024:.1f} KB)")
    return OUT_PATH


if __name__ == "__main__":
    main()
