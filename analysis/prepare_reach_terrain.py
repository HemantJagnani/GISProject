"""Prepare terrain and river inputs for reach geographic transfer."""
import json
import os
import subprocess
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np
import requests
import shapely
from osgeo import gdal, osr

from train_advanced_ml_and_benchmark import river_relative_height, read

ROOT = Path(__file__).resolve().parents[1]


def fetch_osm_waterways(bounds, buffer=0.03):
    min_lon, min_lat, max_lon, max_lat = bounds
    bbox = f"{min_lon - buffer:.4f},{min_lat - buffer:.4f},{max_lon + buffer:.4f},{max_lat + buffer:.4f}"
    url = f"https://api.openstreetmap.org/api/0.6/map?bbox={bbox}"
    headers = {"User-Agent": "LowerYamunaFloodAnalysis/1.0"}
    response = requests.get(url, headers=headers, timeout=60)
    response.raise_for_status()
    root_xml = ET.fromstring(response.content)
    nodes = {}
    for node in root_xml.findall("node"):
        nodes[node.get("id")] = (float(node.get("lon")), float(node.get("lat")))
    elements = []
    for way in root_xml.findall("way"):
        tags = {tag.get("k"): tag.get("v") for tag in way.findall("tag")}
        if "waterway" in tags:
            geom = []
            for nd in way.findall("nd"):
                ref = nd.get("ref")
                if ref in nodes:
                    geom.append({"lon": nodes[ref][0], "lat": nodes[ref][1]})
            if geom:
                elements.append({
                    "id": int(way.get("id")),
                    "tags": tags,
                    "geometry": geom
                })
    return {
        "source": "https://api.openstreetmap.org/api/0.6/map",
        "attribution": "OpenStreetMap contributors (ODbL)",
        "queried_bbox": bbox,
        "elements": elements
    }


def get_or_fetch_river_source(folder, config):
    river_file = folder / "river-source.json"
    if river_file.exists():
        return json.loads(river_file.read_text(encoding="utf-8"))
    data = fetch_osm_waterways(config["bounds"])
    river_file.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


def build_river_distance(folder, name, grid, river_data):
    wgs = osr.SpatialReference()
    wgs.ImportFromEPSG(4326)
    wgs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    project = osr.CoordinateTransformation(wgs, grid.GetSpatialRef())

    lines = []
    excluded_waterways = []
    for way in river_data["elements"]:
        tags = way.get("tags", {})
        if tags.get("waterway") == "river" and any(
            tags.get(key, "").strip().casefold() in {"yamuna", "yamuna river", "यमुना", "यमुना नदी"}
            for key in ("name", "name:en", "name:hi", "official_name")
        ):
            lines.append([project.TransformPoint(n["lon"], n["lat"])[:2] for n in way["geometry"]])
        else:
            excluded_waterways.append((way.get("id"), tags.get("name"), tags.get("waterway")))

    if not lines:
        raise ValueError(f"The river source contains no named Yamuna ways for {name}.")

    reference = shapely.MultiLineString(lines)
    x0, dx, rx, y0, ry, dy = grid.GetGeoTransform()
    row, col = np.indices((grid.RasterYSize, grid.RasterXSize)) + 0.5
    dist = shapely.distance(shapely.points(x0 + col * dx + row * rx, y0 + col * ry + row * dy), reference)

    if not np.isfinite(dist).all() or dist.min() > 30:
        raise ValueError(f"The Yamuna geometry does not cover the {name} grid: min distance={dist.min():.2f}")

    path = folder / f"{name}-river-distance-metres.tif"
    out = gdal.GetDriverByName("GTiff").Create(str(path), grid.RasterXSize, grid.RasterYSize, 1, gdal.GDT_Float32)
    out.SetGeoTransform(grid.GetGeoTransform())
    out.SetProjection(grid.GetProjection())
    out.GetRasterBand(1).SetNoDataValue(-9999)
    out.GetRasterBand(1).WriteArray(dist)
    out = None

    return dist, len(lines), excluded_waterways


def build_drainage(folder, name, grid, epsg):
    terrain_source = folder / "terrain-source.tif"
    if not terrain_source.exists():
        return False, 0.0

    drainage_context = folder / "drainage-context.tif"
    if not drainage_context.exists():
        gdal.Warp(str(drainage_context), str(terrain_source),
                  dstSRS=f"EPSG:{epsg}", xRes=30, yRes=30, resampleAlg="bilinear", dstNodata=-32767)

    flow_raw = folder / "flow.tif"
    wetness_raw = folder / "wetness.tif"
    if not (flow_raw.exists() and wetness_raw.exists()):
        grass_script = ROOT / "analysis/grass_reach_drainage.py"
        cmd = [
            r"C:\Program Files\QGIS 3.44.15\bin\grass85.bat",
            "--tmp-project", str(drainage_context),
            "--exec",
            r"C:\Program Files\QGIS 3.44.15\bin\python-grass85.bat",
            str(grass_script), str(drainage_context), str(folder)
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"GRASS drainage computation failed: {res.stderr}")
    # Clip to reach study window
    x0, dx, rx, y0, ry, dy = grid.GetGeoTransform()
    bounds = (x0, y0 + grid.RasterYSize * dy, x0 + grid.RasterXSize * dx, y0)

    for prefix in ("flow", "wetness"):
        target_path = folder / f"{name}-{prefix}.tif"
        gdal.Warp(str(target_path), str(folder / f"{prefix}.tif"),
                  dstSRS=grid.GetSpatialRef(),
                  outputBounds=bounds,
                  xRes=dx, yRes=-dy,
                  resampleAlg="near",
                  dstNodata=-9999)

    flow_ds = gdal.Open(str(folder / f"{name}-flow.tif"))
    flow_arr = flow_ds.ReadAsArray()
    valid_flow = flow_arr != -9999
    neg_share = float(((flow_arr < 0) & valid_flow).sum() / valid_flow.sum()) if valid_flow.sum() > 0 else 0.0
    return True, neg_share


def prepare_reach(name):
    folder = ROOT / "reaches" / name
    config_file = folder / "config.json"
    if not config_file.exists():
        raise FileNotFoundError(f"Configuration not found for reach: {name}")

    config = json.loads(config_file.read_text())
    elevation_path = folder / f"{name}-elevation.tif"
    grid = gdal.Open(str(elevation_path))

    # 1. Slope raster
    slope_path = folder / f"{name}-slope-degrees.tif"
    gdal.DEMProcessing(str(slope_path), grid, "slope", computeEdges=True)
    slope_arr = read(slope_path)

    # 2. River distance
    river_data = get_or_fetch_river_source(folder, config)
    dist_arr, yamuna_ways, excluded = build_river_distance(folder, name, grid, river_data)

    # 3. Check river elevation reference
    elev_arr = read(elevation_path)
    near_river_elev = elev_arr[np.isfinite(elev_arr) & (dist_arr >= 0) & (dist_arr <= 100)]
    if near_river_elev.size == 0:
        raise ValueError(f"No valid elevation measurements within 100m of river in {name}")
    median_river_elev = float(np.median(near_river_elev))

    # 4. Drainage
    has_drainage, neg_flow_share = build_drainage(folder, name, grid, config["epsg"])

    # 5. Check alignment with labels
    labels_path = folder / f"{name}-possible-new-water.tif"
    radar = gdal.Open(str(labels_path))
    assert radar.GetGeoTransform() == grid.GetGeoTransform(), f"GeoTransform mismatch in {name}"
    assert radar.GetSpatialRef().IsSame(grid.GetSpatialRef()), f"SpatialRef mismatch in {name}"
    assert radar.RasterXSize == grid.RasterXSize and radar.RasterYSize == grid.RasterYSize

    labels_arr = radar.ReadAsArray()
    valid_cells = int(np.isin(labels_arr, [0, 1]).sum())
    radar_pos = int((labels_arr == 1).sum())

    summary = {
        "reach": name,
        "grid_shape": [grid.RasterYSize, grid.RasterXSize],
        "pixel_size_m": [grid.GetGeoTransform()[1], abs(grid.GetGeoTransform()[5])],
        "epsg": config["epsg"],
        "valid_cells": valid_cells,
        "missing_cells": int(labels_arr.size - valid_cells),
        "radar_positive_cells": radar_pos,
        "yamuna_ways_included": yamuna_ways,
        "excluded_waterways_count": len(excluded),
        "sample_excluded_waterways": excluded[:5],
        "river_distance_min_m": float(dist_arr.min()),
        "river_distance_max_m": float(dist_arr.max()),
        "elevation_samples_within_100m": int(near_river_elev.size),
        "median_river_elevation_m": median_river_elev,
        "has_drainage": has_drainage,
        "negative_flow_accumulation_share": neg_flow_share
    }
    return summary


def main():
    results = {}
    for reach in ["etawah", "bateshwar", "auraiya"]:
        print(f"Preparing terrain inputs for {reach}...")
        summary = prepare_reach(reach)
        results[reach] = summary
        print(f"  {reach}: valid_cells={summary['valid_cells']}, radar_pos={summary['radar_positive_cells']}, "
              f"median_river_elev={summary['median_river_elevation_m']}m, neg_flow={summary['negative_flow_accumulation_share']:.4f}")
    out_path = ROOT / "regional/reach_terrain_preparation_summary.json"
    out_path.write_text(json.dumps(results, indent=2))
    print(f"Summary written to {out_path}")


if __name__ == "__main__":
    main()
