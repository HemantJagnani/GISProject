"""Evaluate nearest-either-river ranking on Hamirpur for August 2022 flood event."""
import json
from process_fresh_events import frozen_grids
from train_advanced_ml_and_benchmark import read
from pathlib import Path
import numpy as np
from osgeo import gdal, osr
import shapely
from scipy.stats import rankdata
from sklearn.metrics import roc_auc_score, average_precision_score

from compare_gauge_models import _area_limited_recall, cell_area_km2

ROOT = Path(__file__).parent.parent
h_dir = ROOT / "reaches/hamirpur"

def river_distances():
    grid_ds = gdal.Open(str(h_dir / "hamirpur-elevation.tif"))
    x0, dx, rx, y0, ry, dy = grid_ds.GetGeoTransform()
    w, h = grid_ds.RasterXSize, grid_ds.RasterYSize
    srs = grid_ds.GetSpatialRef()
    # Parse rivers from river-source.json
    river_data = json.loads((h_dir / "river-source.json").read_text(encoding="utf-8"))
    wgs = osr.SpatialReference()
    wgs.ImportFromEPSG(4326)
    wgs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    project = osr.CoordinateTransformation(wgs, srs)

    yamuna_lines = []
    betwa_lines = []

    for way in river_data["elements"]:
        tags = way.get("tags", {})
        coords = way.get("geometry", [])
        if tags.get("waterway") == "river":
            proj_coords = [project.TransformPoint(n["lon"], n["lat"])[:2] for n in coords]
            if any(tags.get(key, "").strip().casefold() in {"yamuna", "yamuna river", "यमुना", "यमुना नदी"}
                   for key in ("name", "name:en", "name:hi", "official_name")):
                yamuna_lines.append(proj_coords)
            elif any(tags.get(key, "").strip().casefold() in {"betwa", "betwa river", "बेतवा", "बेतवा नदी"}
                     for key in ("name", "name:en", "name:hi", "official_name")):
                betwa_lines.append(proj_coords)

    yamuna_mls = shapely.MultiLineString(yamuna_lines)
    betwa_mls = shapely.MultiLineString(betwa_lines)

    junction = yamuna_mls.intersection(betwa_mls)
    window = shapely.box(x0, y0 + h * dy, x0 + w * dx, y0)
    if junction.geom_type != "Point" or not window.contains(junction):
        raise ValueError("Mapped rivers must meet at a single point inside the reach")
    for line in (shapely.line_merge(yamuna_mls), shapely.line_merge(betwa_mls)):
        if line.geom_type != "LineString":
            raise ValueError("Disconnected named river geometry")
        for end in line.boundary.geoms:
            if window.contains(end) and not end.equals(junction):
                raise ValueError("Mapped river stops inside the study window")

    row, col = np.indices((h, w)) + 0.5
    pts = shapely.points(x0 + col * dx + row * rx, y0 + col * ry + row * dy)

    dist_yamuna_all = shapely.distance(pts, yamuna_mls).astype(np.float32)
    dist_betwa_all = shapely.distance(pts, betwa_mls).astype(np.float32)

    return dist_yamuna_all, dist_betwa_all


def evaluate(folder, episode):
    manifest = json.loads((ROOT / "regional/hamirpur_july_2023_manifest.json").read_text())
    entry = manifest["frozen_predictions"]
    labels_path = folder / "hamirpur-possible-new-water.tif"
    keys = ("rf_probability", "river_distance_rank", "either_river_distance_rank")
    rf, ny, ne = frozen_grids("hamirpur", labels_path, entry, keys)
    # Verify terrain grid alignment before spatial attribution.
    for path in (h_dir / "hamirpur-elevation.tif", h_dir / "hamirpur-either-river-distance-metres.tif"):
        ref = gdal.Open(str(labels_path))
        ds = gdal.Open(str(path))
        if ((ds.RasterXSize, ds.RasterYSize) != (ref.RasterXSize, ref.RasterYSize)
                or ds.GetGeoTransform() != ref.GetGeoTransform() or not ds.GetSpatialRef().IsSame(ref.GetSpatialRef())):
            raise ValueError(f"Misaligned grid: {path}")
    yamuna, betwa = river_distances()
    either = np.minimum(yamuna, betwa)
    spatial = np.isfinite(ne)
    saved = read(h_dir / "hamirpur-either-river-distance-metres.tif")
    if (not np.array_equal(np.isfinite(saved), spatial)
            or not np.array_equal(saved[spatial], either[spatial])
            or not np.array_equal(ne[spatial], rankdata(-either[spatial]))):
        raise ValueError("Archived either-river scores disagree with mapped geometry")
    return compare(read(labels_path), rf, ny, ne, yamuna, betwa, cell_area_km2(labels_path), episode)


def compare(labels, rf, ny, ne, yamuna, betwa, cell_area, episode):
    valid = np.isin(labels, [0, 1]) & np.isfinite(ne) & np.isfinite(ny) & np.isfinite(rf)
    truth = labels[valid].astype(int)
    usable_count = truth.size
    if not usable_count:
        raise ValueError("No common usable cells")
    pos_count = int(truth.sum())
    neg_count = usable_count - pos_count
    rf_scores, nr_yamuna_scores, nr_either_scores = rf[valid], ny[valid], ne[valid]

    budgets_km2 = [1, 2, 5, 10, 20]

    def eval_method(scores):
        rows = _area_limited_recall(scores, truth, budgets_km2, cell_area)
        auc = float(roc_auc_score(truth, scores)) if pos_count and neg_count else None
        ap = float(average_precision_score(truth, scores)) if pos_count else None
        for r in rows:
            r["missed"] = pos_count - r["hits"]
            r["expected_random_hits"] = round((r["flagged_cells"] * pos_count) / usable_count, 2)
            r["precision"] = round(r["hits"] / r["flagged_cells"], 4) if r["flagged_cells"] > 0 else 0.0
            r["recall"] = round(r["hits"] / pos_count, 4) if pos_count > 0 else 0.0
        return {"roc_auc": round(auc, 4) if auc is not None else None, "average_precision": round(ap, 4) if ap is not None else None, "area_budgets": rows}

    res_rf = eval_method(rf_scores)
    res_ny = eval_method(nr_yamuna_scores)
    res_ne = eval_method(nr_either_scores)

    # 5 km2 gain/loss breakdown
    ny_5km = res_ny["area_budgets"][2]
    ne_5km = res_ne["area_budgets"][2]
    rf_5km = res_rf["area_budgets"][2]

    def selected(scores, row):
        return scores >= row["threshold"] if row["threshold"] is not None else np.zeros(scores.shape, bool)
    ny_sel = selected(nr_yamuna_scores, ny_5km)
    ne_sel = selected(nr_either_scores, ne_5km)
    rf_sel = selected(rf_scores, rf_5km)
    truth_pos = (truth == 1)

    gained = int((ne_sel & (~ny_sel) & truth_pos).sum())
    lost = int(((~ne_sel) & ny_sel & truth_pos).sum())
    both_found = int((ne_sel & ny_sel & truth_pos).sum())
    neither_found = int(((~ne_sel) & (~ny_sel) & truth_pos).sum())

    assert gained - lost == ne_5km["hits"] - ny_5km["hits"], "Net gain must equal difference in hits"
    assert gained + lost + both_found + neither_found == pos_count, "Gain/loss partition must sum to total detections"

    out_data = {
        "reach": "hamirpur",
        "episode": episode,
        "description": "Exploratory comparison of Nearest-Either-River (Yamuna + Betwa) against Nearest-Yamuna and Agra-trained Terrain RF",
        "usable_cells": usable_count,
        "radar_positive_cells": pos_count,
        "radar_negative_cells": neg_count,
        "cell_area_km2": cell_area,
        "expected_random_hits_at_5km2": ne_5km["expected_random_hits"],
        "roc_auc": {
            "terrain_forest": res_rf["roc_auc"],
            "nearest_yamuna": res_ny["roc_auc"],
            "nearest_either": res_ne["roc_auc"]
        },
        "average_precision": {
            "terrain_forest": res_rf["average_precision"],
            "nearest_yamuna": res_ny["average_precision"],
            "nearest_either": res_ne["average_precision"]
        },
        "area_budgets": {
            "terrain_forest": res_rf["area_budgets"],
            "nearest_yamuna": res_ny["area_budgets"],
            "nearest_either": res_ne["area_budgets"]
        },
        "five_km2_gain_loss_vs_yamuna": {
            "budget_limit_km2": 5,
            "flagged_cells_yamuna": ny_5km["flagged_cells"],
            "flagged_cells_either": ne_5km["flagged_cells"],
            "hits_nearest_yamuna": ny_5km["hits"],
            "hits_nearest_either": ne_5km["hits"],
            "hits_terrain_forest": rf_5km["hits"],
            "gained_detections": gained,
            "lost_detections": lost,
            "net_gain": gained - lost,
            "both_found": both_found,
            "neither_found": neither_found,
            "sum_check": gained + lost + both_found + neither_found
        }
    }

    y, b = yamuna[valid], betwa[valid]
    groups = {}
    for name, mask in (("yamuna", y < b), ("betwa", b < y), ("equal", y == b)):
        positive = mask & truth_pos
        cells = int(mask.sum())
        count = int(positive.sum())
        groups[name] = dict(cells=cells, area_km2=cells * cell_area, positive=count,
                            detection_rate=count / cells if cells else None,
                            missed_terrain=int((positive & ~rf_sel).sum()),
                            missed_yamuna=int((positive & ~ny_sel).sum()),
                            gained=int((positive & ne_sel & ~ny_sel).sum()),
                            lost=int((positive & ~ne_sel & ny_sel).sum()))
    out_data["river_proximity_groups"] = groups
    return out_data


def rebuild_either_maps():
    from tempfile import TemporaryDirectory
    from freeze_reach_predictions import get_sha256

    entry = json.loads((ROOT / "regional/hamirpur_july_2023_manifest.json").read_text())["frozen_predictions"]
    rank_path = ROOT / entry["either_river_distance_rank_raster"]
    expected = entry["either_river_distance_rank_sha256"]
    if rank_path.exists() and get_sha256(rank_path) != expected:
        raise ValueError("Archived either-river rank checksum mismatch")
    grid_path = h_dir / "hamirpur-elevation.tif"
    ref = gdal.Open(str(grid_path))
    rf, _ = frozen_grids("hamirpur", grid_path, entry)
    valid = np.isfinite(read(grid_path)) & np.isfinite(rf)
    distance = np.minimum(*river_distances())
    ranks = np.full(distance.shape, -9999, dtype=np.float32)
    ranks[valid] = rankdata(-distance[valid])
    distance[~valid] = -9999
    dist_path = h_dir / "hamirpur-either-river-distance-metres.tif"
    with TemporaryDirectory(dir=h_dir) as tmp:
        for target, data in ((rank_path, ranks), (dist_path, distance)):
            staged = Path(tmp) / target.name
            ds = gdal.GetDriverByName("GTiff").Create(str(staged), ref.RasterXSize, ref.RasterYSize, 1, gdal.GDT_Float32)
            ds.SetGeoTransform(ref.GetGeoTransform())
            ds.SetSpatialRef(ref.GetSpatialRef())
            band = ds.GetRasterBand(1)
            band.WriteArray(data)
            band.SetNoDataValue(-9999)
            band.FlushCache()
            band = ds = None
            if target == rank_path and get_sha256(staged) != expected:
                raise ValueError("Geometry failed to reproduce the frozen tributary ranking")
            if target.exists() and get_sha256(staged) != get_sha256(target):
                raise ValueError(f"Rebuilt map differs from archive: {target}")
        for target in (rank_path, dist_path):
            if not target.exists():
                (Path(tmp) / target.name).replace(target)


def main():
    rebuild_either_maps()
    result = evaluate(h_dir, "August 2022")
    (h_dir / "either_river_comparison_2022.json").write_text(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
