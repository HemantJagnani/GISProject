"""Export exact EPSG:32644 500 m settlement inspection circles and partial-coverage masks.

Generates lightweight static files at `frontend/public/data/response-geom/<reach>-<event>.json`
strictly additive to `response/*.json` so existing output verification schemas remain unchanged.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from analysis.geo_io import read_geotiff, utm44n_to_wgs84, wgs84_to_utm44n

try:
    from shapely.geometry import Point, box, mapping
    from shapely.ops import transform, unary_union
    HAS_SHAPELY = True
except ImportError:
    HAS_SHAPELY = False

ROOT = Path(__file__).resolve().parents[1]
RESPONSE_DIR = ROOT / "frontend/public/data/response"
OUT_DIR = ROOT / "frontend/public/data/response-geom"

MASK_PATHS = {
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


def _circle_polygon_wgs84(east: float, north: float, radius_m: float, segments: int = 128) -> tuple[dict, float]:
    """Return exact GeoJSON Polygon for EPSG:32644 circle and its UTM planar area in m^2."""
    angles = np.linspace(0.0, 2.0 * math.pi, segments + 1)
    ex = east + radius_m * np.cos(angles)
    ny = north + radius_m * np.sin(angles)
    area_m2 = 0.5 * abs(float(np.sum(ex[:-1] * ny[1:] - ex[1:] * ny[:-1])))
    lons, lats = utm44n_to_wgs84(ex, ny)
    ring = [[round(float(lo), 6), round(float(la), 6)] for lo, la in zip(lons, lats)]
    ring[-1] = ring[0]
    return {"type": "Polygon", "coordinates": [ring]}, round(area_m2, 1)


def _rect_wgs84(x_min: float, y_min: float, x_max: float, y_max: float) -> list[list[float]]:
    corners = [(x_min, y_min), (x_max, y_min), (x_max, y_max), (x_min, y_max), (x_min, y_min)]
    return [
        [round(float(lo), 6), round(float(la), 6)]
        for lo, la in (utm44n_to_wgs84(cx, cy) for cx, cy in corners)
    ]


def _unobserved_region_geojson(
    east: float,
    north: float,
    radius_m: float,
    radar: dict,
) -> dict | None:
    """Return WGS84 Polygon/MultiPolygon for unobserved or out-of-window cells inside the 500 m UTM circle."""
    arr = radar["array"]
    x0, dx, _, y0, _, dy = radar["geotransform"]
    h, w = arr.shape
    c0 = int(math.floor((east - x0) / dx))
    r0 = int(math.floor((north - y0) / dy))
    margin = int(math.ceil(radius_m / min(dx, -dy))) + 2

    missing_boxes_utm: list[tuple[float, float, float, float]] = []
    for r in range(r0 - margin, r0 + margin + 1):
        run_start: int | None = None
        for c in range(c0 - margin, c0 + margin + 2):
            in_circle = False
            is_unobs = False
            if c <= c0 + margin:
                cx = x0 + (c + 0.5) * dx
                cy = y0 + (r + 0.5) * dy
                in_circle = (cx - east) ** 2 + (cy - north) ** 2 <= radius_m ** 2
                if in_circle:
                    in_bounds = 0 <= r < h and 0 <= c < w
                    is_unobs = (not in_bounds) or (int(arr[r, c]) not in (0, 1))
            if is_unobs and run_start is None:
                run_start = c
            elif not is_unobs and run_start is not None:
                # Row strip [run_start .. c - 1]
                x_min = x0 + run_start * dx
                x_max = x0 + c * dx
                y_max = y0 + r * dy
                y_min = y0 + (r + 1) * dy
                missing_boxes_utm.append((x_min, y_min, x_max, y_max))
                run_start = None

    if not missing_boxes_utm:
        return None

    if HAS_SHAPELY:
        zone = Point(east, north).buffer(radius_m, quad_segs=32)
        unobs_union = unary_union([box(*b) for b in missing_boxes_utm]).intersection(zone)
        if unobs_union.is_empty:
            return None
        wgs_geom = transform(utm44n_to_wgs84, unobs_union)
        return mapping(wgs_geom)

    # Pure-Python strip MultiPolygon fallback (preserving exact unobserved cell runs)
    polys = [[_rect_wgs84(*b)] for b in missing_boxes_utm]
    return {"type": "MultiPolygon", "coordinates": polys}


def main() -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cache_radars: dict[tuple[str, str], dict] = {}
    count_files = 0

    for fp in sorted(RESPONSE_DIR.glob("*.json")):
        payload = json.loads(fp.read_text(encoding="utf-8"))
        reach = payload["reach"]
        event = payload["event"]
        radius_m = float(payload["radius_m"])
        key = (reach, event)
        if key not in MASK_PATHS:
            continue
        if key not in cache_radars:
            cache_radars[key] = read_geotiff(MASK_PATHS[key], as_float=False)
        radar = cache_radars[key]

        sites_geom = {}
        for s in payload["sites"]:
            lat, lon = s["center"]
            east, north = wgs84_to_utm44n(lon, lat)
            circle_gj, area_m2 = _circle_polygon_wgs84(east, north, radius_m, segments=128)
            is_partial = s["observed_cells"] < s["survey_cells"]
            unobs = _unobserved_region_geojson(east, north, radius_m, radar) if is_partial else None
            sites_geom[s["id"]] = {
                "utm_center": [round(east, 2), round(north, 2)],
                "circle_utm_area_m2": area_m2,
                "observed_pct": round(100.0 * s["observed_cells"] / max(1, s["survey_cells"]), 1),
                "is_partial_coverage": is_partial,
                "search_circle": circle_gj,
                "unobserved_region": unobs,
            }

        out_file = OUT_DIR / fp.name
        out_obj = {
            "reach": reach,
            "event": event,
            "radius_m": radius_m,
            "analysis_crs": "EPSG:32644",
            "sites": sites_geom,
        }
        out_file.write_text(json.dumps(out_obj, separators=(",", ":")), encoding="utf-8")
        count_files += 1

    print(f"Exported {count_files} exact EPSG:32644 settlement geometry files -> {OUT_DIR} (shapely={HAS_SHAPELY})")
    return OUT_DIR


if __name__ == "__main__":
    main()
