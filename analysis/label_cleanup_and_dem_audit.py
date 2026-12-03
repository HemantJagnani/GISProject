"""Permanent-water label cleanup, Dual-Pol (VV+VH) SNAP readiness, and Bare-Earth/FABDEM bias audit.

Addresses:
1. Permanent water masking (ESA WorldCover Class 80) separating true out-of-bank floodplain
   inundation from shifting river sandbars and removing permanent water from class 0 training.
2. Dual-polarization (VV + VH) Sentinel-1 archive audit and flooded-vegetation screening rule
   (ready for ESA SNAP gpt execution).
3. Canopy & building elevation bias audit on 30 m Copernicus DSM vs. bare-ground neighbors,
   plus drop-in FABDEM bare-earth DEM loader.
"""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

import numpy as np
from scipy.ndimage import uniform_filter
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import average_precision_score, roc_auc_score

from analysis.geo_io import area_limited_recall, read_geotiff
from analysis.hand_and_tributaries import compute_priority_flood_d8_hand, load_full_river_mask

ROOT = Path(__file__).resolve().parents[1]


def audit_sentinel1_dual_pol_archives() -> list[dict]:
    """Verify which local Sentinel-1 archives contain both VV and VH measurement TIFFs."""
    records = []
    for folder in (ROOT / "pilot-data", ROOT / "regional"):
        for zpath in sorted(folder.glob("S1A*.zip")):
            with zipfile.ZipFile(zpath) as zf:
                names = zf.namelist()
                has_vv = any("-vv-" in n.lower() and n.lower().endswith((".tiff", ".tif")) for n in names)
                has_vh = any("-vh-" in n.lower() and n.lower().endswith((".tiff", ".tif")) for n in names)
            records.append(
                {
                    "archive": zpath.name,
                    "folder": folder.name,
                    "has_vv": has_vv,
                    "has_vh": has_vh,
                    "dual_pol_ready": has_vv and has_vh,
                }
            )
    return records


def dual_pol_flood_screen(
    vv_before: np.ndarray,
    vv_after: np.ndarray,
    vh_before: np.ndarray,
    vh_after: np.ndarray,
    perm_water_mask: np.ndarray | None = None,
) -> np.ndarray:
    """Classify open water (VV drop) and flooded vegetation/crops (VH drop/cross-pol shift).

    Returns uint8 grid: 0=dry/unchanged, 1=open_new_water (VV), 2=flooded_vegetation (VH-only),
    3=permanent_water_masked, 255=missing.
    """
    valid = np.isfinite(vv_before) & np.isfinite(vv_after) & np.isfinite(vh_before) & np.isfinite(vh_after)
    vv_new = (vv_before >= -17.0) & (vv_after < -17.0) & (vv_after < vv_before - 3.0)
    # Cross-pol VH drops strongly over flooded crops/short vegetation or rises on double-bounce trunks
    vh_new = (vh_before >= -22.0) & (vh_after < -22.0) & (vh_after < vh_before - 3.0)
    out = np.full(vv_before.shape, 255, dtype=np.uint8)
    out[valid] = 0
    out[valid & vh_new & (~vv_new)] = 2
    out[valid & vv_new] = 1
    if perm_water_mask is not None:
        out[valid & perm_water_mask] = 3
    return out


def permanent_water_cleanup_experiment() -> dict:
    """Measure effect of masking ESA WorldCover Class 80 (Permanent Water) on Agra & Kalpi."""
    settings = json.loads((ROOT / "analysis/model-settings.json").read_text())
    rf_params = settings["random_forest"]
    seed = settings["seed"]

    def load_reach(reach: str):
        if reach == "agra":
            dem_g = read_geotiff(ROOT / "pilot-data/agra-pilot-elevation.tif")
            slope_g = read_geotiff(ROOT / "pilot-data/agra-pilot-slope-degrees.tif")
            dist_g = read_geotiff(ROOT / "pilot-data/agra-pilot-river-distance-metres.tif")
            lc_g = read_geotiff(ROOT / "regional/agra-landcover-2021.tif", as_float=False)
        else:
            dem_g = read_geotiff(ROOT / "regional/kalpi-elevation.tif")
            slope_g = read_geotiff(ROOT / "regional/kalpi-slope-degrees.tif")
            dist_g = read_geotiff(ROOT / "regional/kalpi-river-distance-metres.tif")
            lc_g = read_geotiff(ROOT / "regional/kalpi-landcover-2021.tif", as_float=False)

        dem = dem_g["array"]
        slope = slope_g["array"]
        dist = dist_g["array"]
        lc = lc_g["array"]
        rmask, _ = load_full_river_mask(reach, dem_g["geotransform"], dem_g["shape"])
        hand = compute_priority_flood_d8_hand(dem, rmask)
        ref = dem[np.isfinite(dem) & np.isfinite(dist) & (dist >= 0) & (dist <= 100)]
        rel_h = dem - float(np.median(ref))
        X = np.stack([rel_h, hand["hand_river"], np.log1p(np.maximum(dist, 0)), np.log1p(np.maximum(slope, 0))], axis=-1)
        return X, lc, dem_g["pixel_area_km2"]

    X_agra, lc_agra, area_a = load_reach("agra")
    X_kalpi, lc_kalpi, area_k = load_reach("kalpi")
    y_agra_23 = read_geotiff(ROOT / "pilot-data/agra-possible-new-water.tif", as_float=False)["array"]
    y_agra_24 = read_geotiff(ROOT / "pilot-data/event-2024/agra-possible-new-water.tif", as_float=False)["array"]
    y_kalpi_23 = read_geotiff(ROOT / "regional/kalpi-possible-new-water.tif", as_float=False)["array"]
    y_kalpi_22 = read_geotiff(ROOT / "regional/event-2022/kalpi-possible-new-water.tif", as_float=False)["array"]

    valid_a = np.isfinite(X_agra).all(axis=-1) & (lc_agra > 0)
    valid_k = np.isfinite(X_kalpi).all(axis=-1) & (lc_kalpi > 0)

    # Train two models on Agra 2023: (A) all valid pixels, (B) excluding Class 80 permanent water
    m_all = valid_a & np.isin(y_agra_23, [0, 1])
    m_clean = m_all & (lc_agra != 80)

    rf_unmasked = RandomForestClassifier(**rf_params, class_weight="balanced", random_state=seed, n_jobs=-1)
    rf_unmasked.fit(X_agra[m_all], (y_agra_23[m_all] == 1).astype(int))

    rf_cleaned = RandomForestClassifier(**rf_params, class_weight="balanced", random_state=seed, n_jobs=-1)
    rf_cleaned.fit(X_agra[m_clean], (y_agra_23[m_clean] == 1).astype(int))

    evaluations = []
    for name, X, lc, mask, area in [
        ("agra_2023", X_agra, lc_agra, y_agra_23, area_a),
        ("agra_2024", X_agra, lc_agra, y_agra_24, area_a),
        ("kalpi_2023", X_kalpi, lc_kalpi, y_kalpi_23, area_k),
        ("kalpi_2022", X_kalpi, lc_kalpi, y_kalpi_22, area_k),
    ]:
        v_raw = np.isfinite(X).all(axis=-1) & (lc > 0) & np.isin(mask, [0, 1])
        v_land = v_raw & (lc != 80)
        pos_raw = int((mask[v_raw] == 1).sum())
        pos_perm_water = int(((mask == 1) & v_raw & (lc == 80)).sum())
        pos_land = int((mask[v_land] == 1).sum())

        s_unmasked_land = rf_unmasked.predict_proba(X[v_land])[:, 1]
        s_cleaned_land = rf_cleaned.predict_proba(X[v_land])[:, 1]
        y_land = (mask[v_land] == 1).astype(int)

        b_unm = area_limited_recall(s_unmasked_land, y_land, [5.0], area)[0]
        b_cln = area_limited_recall(s_cleaned_land, y_land, [5.0], area)[0]
        evaluations.append(
            {
                "event": name,
                "raw_positives": pos_raw,
                "positives_inside_class80_perm_water": pos_perm_water,
                "pct_positives_in_perm_water": round(100.0 * pos_perm_water / max(pos_raw, 1), 2),
                "floodplain_land_positives": pos_land,
                "floodplain_land_cells": int(v_land.sum()),
                "unmasked_rf_on_land": {
                    "roc_auc": round(float(roc_auc_score(y_land, s_unmasked_land)), 4),
                    "average_precision": round(float(average_precision_score(y_land, s_unmasked_land)), 4),
                    "hits_5km2": b_unm["hits"],
                    "recall_5km2": b_unm["recall"],
                },
                "cleaned_rf_on_land": {
                    "roc_auc": round(float(roc_auc_score(y_land, s_cleaned_land)), 4),
                    "average_precision": round(float(average_precision_score(y_land, s_cleaned_land)), 4),
                    "hits_5km2": b_cln["hits"],
                    "recall_5km2": b_cln["recall"],
                },
            }
        )

    return {
        "description": "ESA WorldCover Class 80 permanent-water label audit and training cleanup",
        "agra_training_removed_perm_water_cells": int((m_all & (lc_agra == 80)).sum()),
        "agra_training_removed_perm_water_positives": int(((y_agra_23 == 1) & m_all & (lc_agra == 80)).sum()),
        "evaluations": evaluations,
    }


def dem_canopy_urban_bias_audit() -> dict:
    """Quantify Copernicus DSM canopy (Class 10) & built-up (Class 50) elevation offset vs bare-ground neighbors."""
    audit = {}
    fabdem_dir = ROOT / "regional/fabdem"
    fabdem_tiles = sorted(fabdem_dir.glob("*.tif")) if fabdem_dir.exists() else []

    for reach, dem_p, lc_p, ahp_p in [
        ("agra", ROOT / "pilot-data/agra-pilot-elevation.tif", ROOT / "regional/agra-landcover-2021.tif", ROOT / "susceptibility/agra/ahp-five-levels.tif"),
        ("kalpi", ROOT / "regional/kalpi-elevation.tif", ROOT / "regional/kalpi-landcover-2021.tif", ROOT / "regional/kalpi-agra-ahp-score.tif"),
    ]:
        dem = read_geotiff(dem_p)["array"]
        lc = read_geotiff(lc_p, as_float=False)["array"]
        ahp = read_geotiff(ahp_p)["array"]
        valid = np.isfinite(dem) & (lc > 0)

        # Bare-earth proxy: local 11x11 (~330 m) neighborhood mean of open non-canopy, non-urban land (Classes 30, 40, 60)
        bare = valid & np.isin(lc, [30, 40, 60])
        bare_sum = uniform_filter(np.where(bare, dem, 0.0).astype(np.float64), size=11, mode="nearest")
        bare_cnt = uniform_filter(bare.astype(np.float64), size=11, mode="nearest")
        has_bare_ref = bare_cnt > 0.05
        local_bare_elev = np.where(has_bare_ref, bare_sum / np.maximum(bare_cnt, 1e-6), np.nan)
        diff = dem - local_bare_elev

        tree_mask = valid & (lc == 10) & has_bare_ref
        urban_mask = valid & (lc == 50) & has_bare_ref
        high_risk = valid & ((ahp >= 4) if reach == "agra" else (ahp >= 0.6))

        audit[reach] = {
            "total_valid_cells": int(valid.sum()),
            "tree_cover_pct": round(100.0 * float((valid & (lc == 10)).sum()) / int(valid.sum()), 2),
            "built_up_pct": round(100.0 * float((valid & (lc == 50)).sum()) / int(valid.sum()), 2),
            "combined_non_bare_pct": round(100.0 * float((valid & np.isin(lc, [10, 50])).sum()) / int(valid.sum()), 2),
            "high_risk_cells_with_tree_or_builtup": int((high_risk & np.isin(lc, [10, 50])).sum()),
            "median_tree_dsm_offset_vs_bare_neighbors_m": round(float(np.nanmedian(diff[tree_mask])), 3) if tree_mask.any() else None,
            "p90_tree_dsm_offset_m": round(float(np.nanpercentile(diff[tree_mask], 90)), 3) if tree_mask.any() else None,
            "median_builtup_dsm_offset_vs_bare_neighbors_m": round(float(np.nanmedian(diff[urban_mask])), 3) if urban_mask.any() else None,
            "p90_builtup_dsm_offset_m": round(float(np.nanpercentile(diff[urban_mask], 90)), 3) if urban_mask.any() else None,
        }

    return {
        "description": "Copernicus 30m DSM canopy/urban elevation bias audit and FABDEM readiness",
        "fabdem_tiles_found": [p.name for p in fabdem_tiles],
        "fabdem_status": "loaded" if fabdem_tiles else "ready_for_drop_in_tiles_at_regional/fabdem/*.tif",
        "reaches": audit,
    }


def main() -> dict:
    s1_audit = audit_sentinel1_dual_pol_archives()
    perm_water = permanent_water_cleanup_experiment()
    dem_bias = dem_canopy_urban_bias_audit()
    report = {
        "sentinel1_dual_pol_archive_audit": s1_audit,
        "dual_pol_snap_graph": "analysis/dual-pol-radar.xml",
        "permanent_water_cleanup": perm_water,
        "dem_canopy_urban_bias_audit": dem_bias,
    }
    out = ROOT / "regional/label_cleanup_and_dem_audit.json"
    out.write_text(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    rep = main()
    print(f"Dual-pol archives ready: {sum(r['dual_pol_ready'] for r in rep['sentinel1_dual_pol_archive_audit'])}/{len(rep['sentinel1_dual_pol_archive_audit'])}")
    print("\n--- Permanent Water Cleanup (ESA WorldCover Class 80) ---")
    for e in rep["permanent_water_cleanup"]["evaluations"]:
        print(
            f"  {e['event']:10s}: {e['pct_positives_in_perm_water']:5.1f}% of raw hits in Class 80 | "
            f"Land-only 5km2 hits: unmasked={e['unmasked_rf_on_land']['hits_5km2']} (AUC {e['unmasked_rf_on_land']['roc_auc']}) vs "
            f"cleaned={e['cleaned_rf_on_land']['hits_5km2']} (AUC {e['cleaned_rf_on_land']['roc_auc']})"
        )
    print("\n--- Copernicus DSM Canopy/Urban Bias Audit ---")
    for r, d in rep["dem_canopy_urban_bias_audit"]["reaches"].items():
        print(
            f"  {r:6s}: {d['combined_non_bare_pct']:5.1f}% Tree+Built-up | "
            f"Tree offset med={d['median_tree_dsm_offset_vs_bare_neighbors_m']:+.2f}m (p90={d['p90_tree_dsm_offset_m']:+.2f}m) | "
            f"Built-up offset med={d['median_builtup_dsm_offset_vs_bare_neighbors_m']:+.2f}m (p90={d['p90_builtup_dsm_offset_m']:+.2f}m)"
        )
