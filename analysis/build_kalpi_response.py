"""Build the July 2023 Kalpi inspection exercise from archived project layers."""
import json
from pathlib import Path

import numpy as np
from shapely import STRtree
from shapely.geometry import Point, box, mapping, shape
from shapely.ops import transform, unary_union

if __package__:
    from .geo_io import read_geotiff, utm44n_to_wgs84, wgs84_to_utm44n
else:
    from geo_io import read_geotiff, utm44n_to_wgs84, wgs84_to_utm44n

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "frontend/public/data/kalpi-response.json"
# Approximate locations from the existing Kalpi routing exercise.
SITES = (
    ("tari-bulanda", "Tari Bulanda hamlet", "Settlement", 374960, 2891400),
    ("kalpi-tehsil", "Kalpi Tehsil approach", "Access checkpoint", 373500, 2893500),
)
RADIUS_M = 500
POPULATION = ROOT / "regional/kalpi-worldpop-2023.tif"
POPULATION_SOURCE = "https://hub.worldpop.org/doi/10.5258/SOTON/WP00839"
POPULATION_WINDOW = (79.69, 26.09, 79.81, 26.17)


def population_overlap(zone, detected_area, raster, source_window=POPULATION_WINDOW):
    """Apportion native population counts by area without resampling them as density."""
    counts = raster["array"]
    x0, dx, _, y0, _, dy = raster["geotransform"]
    geographic_zone = transform(utm44n_to_wgs84, zone)
    height, width = counts.shape
    if not (box(*source_window).covers(geographic_zone)
            and box(x0, y0 + height * dy, x0 + width * dx, y0).covers(geographic_zone)):
        return None, None
    west, south, east, north = geographic_zone.bounds
    row_start = max(0, int(np.floor((north - y0) / dy)))
    row_end = min(counts.shape[0], int(np.ceil((south - y0) / dy)))
    col_start = max(0, int(np.floor((west - x0) / dx)))
    col_end = min(counts.shape[1], int(np.ceil((east - x0) / dx)))
    total = overlap = 0.0
    for row in range(row_start, row_end):
        for col in range(col_start, col_end):
            count = counts[row, col]
            if not np.isfinite(count) or count < 0:
                continue
            left, top = x0 + col * dx, y0 + row * dy
            cell = transform(wgs84_to_utm44n, box(left, top + dy, left + dx, top))
            piece = cell.intersection(zone)
            total += count * piece.area / cell.area
            overlap += count * piece.intersection(detected_area).area / cell.area
    # The constrained product only allocates people to its modeled settlement cells.
    return round(float(total), 1), round(float(overlap), 1)


def local_roads(index, zone, detected_area, repeated_area):
    clipped = []
    overlaps = []
    overlap_metres = repeat_metres = 0.0
    for i in sorted(index.query(zone)):
        road = index.geometries[i].intersection(zone)
        if road.length:
            clipped.append({
                "type": "Feature",
                "geometry": mapping(transform(utm44n_to_wgs84, road)),
                "properties": {},
            })
            overlap = road.intersection(detected_area)
            if overlap.length:
                overlap_metres += overlap.length
                overlaps.append({"type": "Feature", "geometry": mapping(transform(utm44n_to_wgs84, overlap)),
                                 "properties": {}})
            repeat_metres += road.intersection(repeated_area).length
    return {
        "access_roads": {"type": "FeatureCollection", "features": clipped},
        "road_water_overlap": {"type": "FeatureCollection", "features": overlaps},
        "road_overlap_m": round(overlap_metres),
        "repeat_road_overlap_m": round(repeat_metres),
    }


def build_sites(points, radar, history, roads, pop_raster, source_window=POPULATION_WINDOW):
    for other in history.values():
        if other["shape"] != radar["shape"] or other["geotransform"] != radar["geotransform"]:
            raise ValueError("Historical radar grids are misaligned")
    labels = radar["array"]
    if any(not np.isin(item["array"], [0, 1, 255]).all() for item in history.values()):
        raise ValueError("Unexpected Kalpi radar labels")
    repeats = sum(item["array"] == 1 for item in history.values()) >= 2
    x0, dx, _, y0, _, dy = radar["geotransform"]
    rows, cols = np.ogrid[:labels.shape[0], :labels.shape[1]]
    x, y = x0 + (cols + 0.5) * dx, y0 + (rows + 0.5) * dy
    road_index = STRtree([transform(wgs84_to_utm44n, shape(road["geometry"])) for road in roads]) if roads is not None else None

    def pixel_geometry(mask):
        return unary_union([
            box(x0 + c * dx, y0 + (r + 1) * dy, x0 + (c + 1) * dx, y0 + r * dy)
            for r, c in zip(*np.where(mask))
        ])

    for key, name, kind, east, north in points:
        nearby = (x - east) ** 2 + (y - north) ** 2 <= RADIUS_M ** 2
        detections = nearby & (labels == 1)
        positives = int(np.count_nonzero(detections))
        valid = int(np.count_nonzero(nearby & np.isin(labels, [0, 1])))
        # Count the whole 500 m circle, including any portion outside the raster.
        col = int(np.floor((east - x0) / dx))
        row = int(np.floor((north - y0) / dy))
        margin = int(np.ceil(RADIUS_M / min(dx, -dy))) + 1
        local_rows, local_cols = np.ogrid[row-margin:row+margin+1, col-margin:col+margin+1]
        expected = int(np.count_nonzero(
            (x0 + (local_cols + 0.5) * dx - east) ** 2 +
            (y0 + (local_rows + 0.5) * dy - north) ** 2 <= RADIUS_M ** 2
        ))
        lon, lat = utm44n_to_wgs84(east, north)
        zone = Point(east, north).buffer(RADIUS_M)
        residents = exposed = None
        detected_area = pixel_geometry(detections)
        if pop_raster:
            residents, exposed = population_overlap(zone, detected_area, pop_raster, source_window)
            if valid != expected:
                exposed = None
        roads_summary = (local_roads(road_index, zone, detected_area, pixel_geometry(nearby & repeats))
                         if road_index is not None else
                         dict(access_roads=None, road_water_overlap=None, road_overlap_m=None, repeat_road_overlap_m=None))
        if len(history) < 2:
            roads_summary["repeat_road_overlap_m"] = None
        yield {
            "id": key, "name": name, "kind": kind, "center": [lat, lon],
            "radar_cells": positives, "survey_cells": expected, "observed_cells": valid,
            "possible_water_ha": round(positives * radar["pixel_area_km2"] * 100, 2),
            "residents_in_search": residents,
            "residents_exposed": exposed,
            "historical_checks": [
                {"episode": episode, "detections": int(np.count_nonzero(nearby & (item["array"] == 1))),
                 "observed_cells": int(np.count_nonzero(nearby & np.isin(item["array"], [0, 1])))}
                for episode, item in history.items()
            ],
            "repeat_cells": int(np.count_nonzero(nearby & repeats)) if len(history) >= 2 else None,
            **roads_summary,
            "field_check": ("Check the settlement approach and confirm whether residents need assistance."
                            if kind != "Access checkpoint" else
                            "Check the approach road and confirm whether this site is designated and open."),
        }


def build_response():
    regional = ROOT / "regional"
    radar = read_geotiff(regional / "kalpi-possible-new-water.tif", as_float=False)
    earlier = read_geotiff(regional / "event-2022/kalpi-possible-new-water.tif", as_float=False)
    pop_raster = read_geotiff(POPULATION) if POPULATION.is_file() else None
    roads = json.loads((regional / "kalpi_roads.geojson").read_text(encoding="utf-8"))["features"]
    scenes = json.loads((regional / "kalpi-scenes.json").read_text(encoding="utf-8"))
    acquired = sorted(scene["startTime"] for scene in scenes)
    if len(acquired) != 2 or not acquired[-1].startswith("2023-07-11"):
        raise ValueError("Expected the archived Kalpi July 2023 radar pair")
    routing = json.loads((ROOT / "exposure/network_evacuation_severance.json").read_text(encoding="utf-8"))
    sites = list(build_sites(SITES, radar, {"August 2022": earlier, "July 2023": radar}, roads, pop_raster))
    sites.sort(key=lambda site: (-bool(site["radar_cells"]), -site["radar_cells"], site["id"]))
    site_centers = {site["id"]: site["center"][::-1] for site in sites}
    gaps = []
    for site_id, endpoint in (("tari-bulanda", "origin"), ("kalpi-tehsil", "destination")):
        node = routing[f"{endpoint}_network_lonlat"]
        gaps.append({
            "type": "Feature",
            "properties": {"site_id": site_id},
            "geometry": {"type": "LineString", "coordinates": [site_centers[site_id], node]},
        })
    return {
        "reach": "kalpi", "event": "2023", "radius_m": RADIUS_M,
        "before_utc": acquired[0], "during_utc": acquired[1], "sites": sites,
        "population_source": {"year": 2023, "label": "WorldPop Global2 · R2025A · 100 m", "url": POPULATION_SOURCE}
        if pop_raster else None,
        "routing": {
            "baseline_km": routing["baseline_evac_distance_km"],
            "origin_snap_m": round(routing["origin_snap_distance_m"]),
            "destination_snap_m": round(routing["destination_snap_distance_m"]),
            "baseline_route": routing["baseline_route"],
            "network_gaps": {"type": "FeatureCollection", "features": gaps},
            "first_blocked_stage_m": routing["first_blocked_test_stage_m"],
            "stages": routing["evacuation_simulation"],
        },
    }


if __name__ == "__main__":
    result = build_response()
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print("Kalpi inspection exercise exported.")
