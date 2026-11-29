"""Optical corroboration of model disagreement locations using Sentinel-2 L2A scene classification."""
import json
from pathlib import Path
import numpy as np
import requests
from osgeo import gdal
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def analyze_optical_disagreement(reach_name, event_name, event_dir, s2_before_id, s2_after_id):
    eval_file = event_dir / "evaluation.json"
    eval_data = json.loads(eval_file.read_text())

    # Load grids
    labels_ds = gdal.Open(str(event_dir / f"{reach_name}-possible-new-water.tif"))
    labels = labels_ds.ReadAsArray()
    from process_fresh_events import frozen_grids
    rf_scores, nr_scores = frozen_grids(reach_name, event_dir / f"{reach_name}-possible-new-water.tif")
    valid = np.isin(labels, [0, 1]) & np.isfinite(rf_scores) & np.isfinite(nr_scores)
    def threshold(model):
        return next(row["threshold"] for row in eval_data["area_budgets"][model] if row["area_limit_km2"] == 5)
    rf_5km_th = threshold("terrain_forest")
    nr_5km_th = threshold("nearest_river")

    rf_sel = (rf_scores >= rf_5km_th) if rf_5km_th is not None else np.zeros_like(valid)
    nr_sel = (nr_scores >= nr_5km_th) if nr_5km_th is not None else np.zeros_like(valid)

    pos_mask = (labels == 1) & valid
    only_terrain_mask = pos_mask & rf_sel & (~nr_sel)
    only_distance_mask = pos_mask & (~rf_sel) & nr_sel
    disagreement_mask = only_terrain_mask | only_distance_mask

    print(f"\n--- Optical Corroboration for {reach_name} ({event_name}) ---")
    print(f"Disagreement cells at 5 km2: total={disagreement_mask.sum()} (only_terrain={only_terrain_mask.sum()}, only_distance={only_distance_mask.sum()})")

    # Fetch SCL for both S2 scenes
    def fetch_scl(item_id):
        url = f"https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/{item_id}"
        r = requests.get(url, timeout=30)
        r.raise_for_status()
        scl_url = r.json()["assets"]["scl"]["href"]
        props = r.json()["properties"]
        return scl_url, props["datetime"], props.get("eo:cloud_cover", 0.0)

    with TemporaryDirectory() as tmp:
        b_url, b_dt, b_cloud = fetch_scl(s2_before_id)
        a_url, a_dt, a_cloud = fetch_scl(s2_after_id)
        print(f"  Before S2: {s2_before_id} ({b_dt}), tile cloud={b_cloud:.1f}%")
        print(f"  After S2:  {s2_after_id} ({a_dt}), tile cloud={a_cloud:.1f}%")

        b_res = requests.get(b_url, timeout=90)
        a_res = requests.get(a_url, timeout=90)

        b_res.raise_for_status()
        a_res.raise_for_status()
        b_path = Path(tmp) / "before_scl.tif"
        a_path = Path(tmp) / "after_scl.tif"
        b_path.write_bytes(b_res.content)
        a_path.write_bytes(a_res.content)

        # Warp to reach grid
        x, dx, rx, y, ry, dy = labels_ds.GetGeoTransform()
        w, h = labels_ds.RasterXSize, labels_ds.RasterYSize
        bounds = (x, y + dy * h, x + dx * w, y)

        b_ds = gdal.Warp("", str(b_path), format="MEM", dstSRS=labels_ds.GetProjection(),
                         outputBounds=bounds, width=w, height=h, resampleAlg="near", dstNodata=0)
        a_ds = gdal.Warp("", str(a_path), format="MEM", dstSRS=labels_ds.GetProjection(),
                         outputBounds=bounds, width=w, height=h, resampleAlg="near", dstNodata=0)

        b_scl = b_ds.ReadAsArray()
        a_scl = a_ds.ReadAsArray()

        def eval_subset(subset_mask, name_sub):
            n = int(subset_mask.sum())
            if n == 0:
                return {"cells": 0, "clear_both": 0, "optical_new_water": 0, "water_on_later_image": 0, "missing_on_either_date": 0, "unresolved": 0}
            b_vals = b_scl[subset_mask]
            a_vals = a_scl[subset_mask]
            clear = np.isin(b_vals, [4, 5, 6]) & np.isin(a_vals, [4, 5, 6])
            clear_count = int(clear.sum())
            new_water = int((clear & (b_vals != 6) & (a_vals == 6)).sum())
            water_later = int(((a_vals == 6) & clear).sum())
            unresolved = n - clear_count
            print(f"    {name_sub} (n={n}): Clear on both={clear_count} ({clear_count/n*100:.1f}%), "
                  f"Optical new water={new_water}, Water on later image={water_later}, Unresolved={unresolved} ({unresolved/n*100:.1f}%)")
            return {
                "cells": n,
                "clear_both": clear_count,
                "optical_new_water": new_water,
                "water_on_later_image": water_later,
                "missing_on_either_date": int(((b_vals == 0) | (a_vals == 0)).sum()),
                "unresolved": unresolved
            }

        res = {
            "reach": reach_name,
            "event": event_name,
            "sentinel2_scenes": {
                "before": {"id": s2_before_id, "datetime": b_dt, "tile_cloud_cover_pct": b_cloud},
                "during": {"id": s2_after_id, "datetime": a_dt, "tile_cloud_cover_pct": a_cloud}
            },
            "disagreement_overall": eval_subset(disagreement_mask, "All Disagreements"),
            "only_terrain_found": eval_subset(only_terrain_mask, "Only Terrain Found"),
            "only_river_distance_found": eval_subset(only_distance_mask, "Only River Distance Found")
        }
        return res


def main():
    # 1. Auraiya August 2022
    aur_opt = analyze_optical_disagreement("auraiya", "August 2022", ROOT / "reaches/auraiya/event-2022",
                                          "S2A_44RLQ_20220809_0_L2A", "S2A_44RLQ_20220819_0_L2A")

    # 2. Bateshwar July 2024
    bat_opt = analyze_optical_disagreement("bateshwar", "July 2024", ROOT / "reaches/bateshwar/event-2024",
                                          "S2A_44RKQ_20240629_0_L2A", "S2B_44RKQ_20240714_0_L2A")

    common = analyze_optical_disagreement("bateshwar", "August 2022", ROOT / "reaches/bateshwar/event-2022",
                                          "S2A_44RKQ_20220809_0_L2A", "S2A_44RKQ_20220819_0_L2A")
    out_file = ROOT / "regional/fresh_episode_optical_disagreement.json"
    out_file.write_text(json.dumps({"auraiya_2022": aur_opt, "bateshwar_2024": bat_opt, "bateshwar_2022": common}, indent=2))
    print(f"\nOptical disagreement results saved to {out_file}")


if __name__ == "__main__":
    main()
