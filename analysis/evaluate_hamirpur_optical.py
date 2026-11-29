"""Compare registered optical observations with audited Hamirpur radar selections."""
from datetime import datetime
import json
from pathlib import Path
import hashlib
from cache_optical_data import AUDIT, fetch_and_cache
from process_fresh_events import frozen_grids
from compare_gauge_models import _area_limited_recall, cell_area_km2

import numpy as np
from osgeo import gdal, osr

ROOT = Path(__file__).resolve().parents[1]
h_dir = ROOT / "reaches/hamirpur"
cache_dir = h_dir / "optical_cache"
protocol_path = ROOT / "regional/hamirpur_optical_protocol.json"

def get_aligned_scl(s2_id: str, ref_ds: gdal.Dataset) -> tuple[np.ndarray, gdal.Dataset]:
    scl_path = fetch_and_cache(s2_id)
    src_ds = gdal.Open(str(scl_path))
    x, dx, rx, y, ry, dy = ref_ds.GetGeoTransform()
    w, h = ref_ds.RasterXSize, ref_ds.RasterYSize
    bounds = (x, y + dy * h, x + dx * w, y)
    
    aligned_ds = gdal.Warp("", str(scl_path), format="MEM", dstSRS=ref_ds.GetProjection(),
                           outputBounds=bounds, width=w, height=h, resampleAlg="near", dstNodata=0)
    arr = aligned_ds.ReadAsArray()
    return arr, src_ds

def count_unique_optical_pixels(row_indices, col_indices, ref_ds: gdal.Dataset, src_s2_ds: gdal.Dataset) -> int:
    """Calculate the number of unique 20 m optical source pixels sampled by the selected 30 m grid cells."""
    if len(row_indices) == 0:
        return 0
    ref_gt = ref_ds.GetGeoTransform()
    src_gt = src_s2_ds.GetGeoTransform()
    
    # Coordinates in reference projection
    x_coords = ref_gt[0] + (col_indices + 0.5) * ref_gt[1] + (row_indices + 0.5) * ref_gt[2]
    y_coords = ref_gt[3] + (col_indices + 0.5) * ref_gt[4] + (row_indices + 0.5) * ref_gt[5]
    
    # Coordinate transformation if reference projection differs from source S2 projection
    ref_srs = ref_ds.GetSpatialRef()
    src_srs = src_s2_ds.GetSpatialRef()
    if not ref_srs.IsSame(src_srs):
        tr = osr.CoordinateTransformation(ref_srs, src_srs)
        pts = [tr.TransformPoint(float(x), float(y))[:2] for x, y in zip(x_coords, y_coords)]
        src_x = np.array([p[0] for p in pts])
        src_y = np.array([p[1] for p in pts])
    else:
        src_x = x_coords
        src_y = y_coords
        
    scl_cols = np.floor((src_x - src_gt[0]) / src_gt[1]).astype(int)
    scl_rows = np.floor((src_y - src_gt[3]) / src_gt[5]).astype(int)
    
    unique_coords = set(zip(scl_rows, scl_cols))
    return len(unique_coords)

def classify(before, during):
    clear = np.isin(before, [4, 5, 6]) & np.isin(during, [4, 5, 6])
    missing = (before == 0) | (during == 0)
    cloud = ~missing & (np.isin(before, [3, 8, 9, 10]) | np.isin(during, [3, 8, 9, 10]))
    return dict(clear_both=int(clear.sum()), land_to_water=int((clear & (before != 6) & (during == 6)).sum()),
                water_both_dates=int((clear & (before == 6) & (during == 6)).sum()),
                clear_land_both=int((clear & (before != 6) & (during != 6)).sum()),
                water_to_land=int((clear & (before == 6) & (during != 6)).sum()),
                unresolved=int((~clear).sum()), cloud_or_shadow=int(cloud.sum()),
                missing_coverage=int(missing.sum()), other_unclear=int((~clear & ~missing & ~cloud).sum()))


def evaluate_optical_pair(
    episode_name: str,
    pair_type: str,
    s2_before_id: str,
    s2_during_id: str,
    ref_ds: gdal.Dataset,
    labels: np.ndarray,
    valid_spatial: np.ndarray,
    ny_scores: np.ndarray,
    ne_scores: np.ndarray,
    rf_scores: np.ndarray,
    budget: dict, radar_times: list
) -> dict:
    b_scl, b_src_ds = get_aligned_scl(s2_before_id, ref_ds)
    d_scl, d_src_ds = get_aligned_scl(s2_during_id, ref_ds)
    
    # Valid evaluation domain
    valid_eval = np.isin(labels, [0, 1]) & valid_spatial
    truth = labels == 1
    
    def select(scores, name):
        row = budget[name]
        threshold = row["threshold"]
        selected = valid_eval & (scores >= threshold) if threshold is not None else np.zeros(labels.shape, bool)
        if selected.sum() != row["flagged_cells"] or (selected & truth).sum() != row["hits"]:
            raise ValueError(f"Selection differs from saved {name} budget")
        return selected

    ny_sel = select(ny_scores, "nearest_yamuna")
    ne_sel = select(ne_scores, "nearest_either")
    rf_sel = select(rf_scores, "terrain_forest")
    # 4 Distance Groups (radar-positive)
    pos_mask = truth & valid_eval
    both_found_mask = pos_mask & ny_sel & ne_sel
    gained_mask = pos_mask & (~ny_sel) & ne_sel
    lost_mask = pos_mask & ny_sel & (~ne_sel)
    missed_both_mask = pos_mask & (~ny_sel) & (~ne_sel)
    
    # Terrain RF Groups
    terrain_hits_mask = pos_mask & rf_sel
    terrain_missed_mask = pos_mask & (~rf_sel)
    
    # Radar-Negative Groups (cells selected at 5 km2 where radar said NO)
    neg_mask = (labels == 0) & valid_eval
    ny_neg_mask = neg_mask & ny_sel
    ne_neg_mask = neg_mask & ne_sel
    rf_neg_mask = neg_mask & rf_sel
    
    groups = {
        # Distance groups
        "both_found": both_found_mask,
        "gained_by_betwa": gained_mask,
        "lost_by_betwa": lost_mask,
        "missed_both": missed_both_mask,
        "all_radar_positive": pos_mask,
        # Terrain RF groups
        "terrain_rf_hits": terrain_hits_mask,
        "terrain_rf_missed": terrain_missed_mask,
        # Radar-negative groups
        "nearest_yamuna_negatives": ny_neg_mask,
        "nearest_either_negatives": ne_neg_mask,
        "terrain_rf_negatives": rf_neg_mask
    }
    
    # Read metadata for dates and clouds
    b_meta = json.loads((cache_dir / f"{s2_before_id}_meta.json").read_text(encoding="utf-8"))
    d_meta = json.loads((cache_dir / f"{s2_during_id}_meta.json").read_text(encoding="utf-8"))
    
    # Overall study window optical stats
    w_clear = np.isin(b_scl, [4, 5, 6]) & np.isin(d_scl, [4, 5, 6])
    
    group_results = {}
    for gname, gmask in groups.items():
        n = int(gmask.sum())
        b_vals = b_scl[gmask]
        d_vals = d_scl[gmask]
        
        counts = classify(b_vals, d_vals)
        c_count = counts["clear_both"]
        land_to_water = counts["land_to_water"]
        # Spatial independence
        rows_g, cols_g = np.where(gmask & w_clear)
        u_opt = count_unique_optical_pixels(rows_g, cols_g, ref_ds, d_src_ds)
        
        before_unique = count_unique_optical_pixels(rows_g, cols_g, ref_ds, b_src_ds)
        supp_frac = round(land_to_water / c_count, 4) if c_count > 0 else "unavailable"
        
        group_results[gname] = {
            "total_cells": n,
            "clear_both": c_count,
            "clear_fraction": round(c_count / n, 4) if n else "unavailable",
            "supported_fraction_among_clear": supp_frac,
            **counts,
            "unique_clear_source_pixels_before": before_unique,
            "unique_clear_source_pixels_during": u_opt,
        }

    def scene_info(meta, scene, scl, radar):
        acquired = meta["properties"]["datetime"]
        delta = datetime.fromisoformat(acquired.replace("Z", "+00:00")) - datetime.fromisoformat(radar)
        return dict(id=scene, acquisition_time_utc=acquired, offset_hours=round(delta.total_seconds()/3600, 3),
                    tile_cloud_cover_pct=meta["properties"]["eo:cloud_cover"],
                    study_window_coverage_pct=100 * np.count_nonzero(scl) / scl.size,
                    study_window_cloud_pct=100 * np.count_nonzero(np.isin(scl, [8,9,10])) / scl.size,
                    scl_source_url=meta["assets"]["scl"]["href"])
    return {
        "episode": episode_name,
        "pair_type": pair_type,
        "sentinel2_scenes": {
            "before": scene_info(b_meta, s2_before_id, b_scl, radar_times[0]),
            "during": scene_info(d_meta, s2_during_id, d_scl, radar_times[1]),
        },
        "study_window_clear_cells": int(w_clear.sum()),
        "study_window_clear_pct": round(int(w_clear.sum()) / ref_ds.RasterXSize / ref_ds.RasterYSize * 100.0, 2),
        "groups": group_results
    }

def main():
    if hashlib.sha256(protocol_path.read_bytes()).hexdigest() != AUDIT["protocol_sha256"]:
        raise ValueError("Original optical protocol differs from audited copy")
    protocol = json.loads(protocol_path.read_text())
    episodes = protocol["scene_selection_rules"]["episodes"]
    manifest = json.loads((ROOT / "regional/hamirpur_july_2023_manifest.json").read_text())
    summary = {}
    for key, folder, score_file, output in (
        ("august_2022", h_dir, "either_river_comparison_2022.json", "optical_corroboration_2022.json"),
        ("july_2023", h_dir / "event-2023", "evaluation.json", "optical_corroboration_2023.json"),
    ):
        record = json.loads((folder / score_file).read_text())
        labels_path = folder / "hamirpur-possible-new-water.tif"
        ref = gdal.Open(str(labels_path))
        labels = ref.ReadAsArray()
        rf, ny, ne = frozen_grids("hamirpur", labels_path, manifest["frozen_predictions"],
                                  ("rf_probability", "river_distance_rank", "either_river_distance_rank"))
        valid = np.isfinite(rf) & np.isfinite(ny) & np.isfinite(ne)
        domain = valid & np.isin(labels, [0, 1])
        budget = {}
        for name, scores in (("terrain_forest", rf), ("nearest_yamuna", ny), ("nearest_either", ne)):
            row, = [r for r in record["area_budgets"][name] if r["area_limit_km2"] == 5]
            rebuilt, = _area_limited_recall(scores[domain], labels[domain], [5], cell_area_km2(labels_path))
            if any(row[field] != rebuilt[field] for field in ("threshold", "flagged_cells", "hits")):
                raise ValueError(f"Archived budget mismatch for {key} {name}")
            budget[name] = row
        result = dict(reach="hamirpur", episode=record["episode"])
        times = episodes[key]["radar_passes_ist"]
        for pair in ("primary", "sensitivity"):
            scenes = episodes[key][pair + "_scenes"]
            if pair == "primary":
                for role, stamp in zip(("before", "during"), times):
                    choices = [c for c in AUDIT["passes"][stamp] if c["covers_window"] and abs(c["offset_hours"]) <= 72]
                    if not choices or choices[0]["id"] != scenes[role]:
                        raise ValueError("Primary scene differs from audited catalog selection")
            evaluation = evaluate_optical_pair(record["episode"], pair, scenes["before"], scenes["during"], ref,
                                               labels, valid, ny, ne, rf, budget, times)
            if pair == "sensitivity":
                primary = result["primary_evaluation"]["sentinel2_scenes"]["during"]
                alternate = evaluation["sentinel2_scenes"]["during"]
                eligible = primary["study_window_cloud_pct"] >= 90 and alternate["study_window_cloud_pct"] < 70
                evaluation["pair_type"] = "sensitivity" if eligible else "exploratory outside sensitivity rule"
            result[pair + "_evaluation"] = evaluation
        (folder / output).write_text(json.dumps(result, indent=2, allow_nan=False))
        saved = json.loads((folder / output).read_text())
        summary[key] = saved
    summary["title"] = "Hamirpur optical comparison"
    summary["findings"] = []
    for key in episodes:
        groups = summary[key]["primary_evaluation"]["groups"]
        for group in ("gained_by_betwa", "lost_by_betwa"):
            g = groups[group]
            summary["findings"].append(f"{summary[key]['episode']}, {group.replace('_', ' ')}: "
                                       f"{g['clear_both']} of {g['total_cells']} clear on both dates; "
                                       f"{g['land_to_water']} classified as land then water.")
    (ROOT / "regional/hamirpur_optical_corroboration_summary.json").write_text(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
