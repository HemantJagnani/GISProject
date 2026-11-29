"""Phase 2: Build Hamirpur reach terrain inputs and freeze predictions before radar processing."""
from tempfile import TemporaryDirectory
import json
from math import floor
from pathlib import Path
from datetime import datetime, timezone, timedelta

import numpy as np
import requests
from osgeo import gdal, osr
from shapely.geometry import box, shape, Point, Polygon
from sklearn.ensemble import RandomForestClassifier
from scipy.stats import rankdata

from train_advanced_ml_and_benchmark import river_relative_height, read, pilot
from freeze_reach_predictions import get_sha256, write_raster, samples, reproduce_july_2023
from prepare_reach_terrain import fetch_osm_waterways, build_river_distance

ROOT = Path(__file__).resolve().parents[1]
IST = timezone(timedelta(hours=5, minutes=30))


def verify_study_window(config):
    from zipfile import ZipFile
    from xml.etree import ElementTree

    window = box(*config["bounds"])
    prior = {"agra": ROOT / "pilot-data/agra-pilot-elevation.tif",
             "kalpi": ROOT / "regional/kalpi-elevation.tif"}
    for name in ("etawah", "auraiya", "bateshwar"):
        prior[name] = ROOT / "reaches" / name / f"{name}-elevation.tif"
    separation = {}
    for name, path in prior.items():
        footprint = shape(gdal.Info(str(path), format="json")["wgs84Extent"])
        if window.intersection(footprint).area > 0:
            raise ValueError(f"Hamirpur overlaps the {name} study grid")
        separation["overlaps_" + name] = False
    for day in config["dates"]:
        archive, = (ROOT / config["scene_directory"]).glob(f"S1A*_{day}T*.zip")
        with ZipFile(archive) as z:
            source, = (n for n in z.namelist() if n.endswith("/manifest.safe"))
            metadata = ElementTree.fromstring(z.read(source))
        coords = metadata.find(".//{*}footPrint/{*}coordinates").text
        footprint = Polygon([tuple(map(float, point.split(",")))[::-1] for point in coords.split()])
        if not footprint.covers(window):
            raise ValueError(f"Incomplete Hamirpur coverage in {archive.name}")
    return separation


def build(reach_dir, archived=None):
    source_dir = ROOT / "reaches/hamirpur"
    reach_dir.mkdir(parents=True, exist_ok=True)

    config = json.loads((source_dir / "config.json").read_text())
    separation = verify_study_window(config)
    # 1. Download Copernicus DEM tiles
    area = box(*config["bounds"])
    assert area.contains(Point(*config["station_lon_lat"])), "Station must be inside bounds"
    west, south, east, north = area.buffer(0.05).bounds
    tiles = []
    for lon in range(floor(west), floor(east) + 1):
        for lat in range(floor(south), floor(north) + 1):
            tile = f"Copernicus_DSM_COG_10_N{lat:02}_00_E{lon:03}_00_DEM"
            local = ROOT / "regional" / (tile + ".tif")
            if not local.exists():
                local = source_dir / (tile + ".tif")
            if not local.exists():
                print(f"Downloading {tile} from AWS...")
                r = requests.get(f"https://copernicus-dem-30m.s3.amazonaws.com/{tile}/{tile}.tif", timeout=120)
                r.raise_for_status()
                pending = local.with_suffix(".pending.tif")
                pending.write_bytes(r.content)
                ds_check = gdal.Open(str(pending))
                ds_check.GetRasterBand(1).Checksum()
                ds_check = None
                pending.replace(local)
            tiles.append(str(local))

    # 2. Warp DEM
    dem_source = reach_dir / "terrain-source.tif"
    gdal.Warp(str(dem_source), tiles, outputBounds=(west, south, east, north), dstNodata=-32767)
    grid_path = reach_dir / "hamirpur-elevation.tif"
    gdal.Warp(str(grid_path), str(dem_source), dstSRS=f"EPSG:{config['epsg']}",
              outputBounds=config["bounds"], outputBoundsSRS="EPSG:4326",
              xRes=30, yRes=30, resampleAlg="bilinear", dstNodata=-9999)
    grid = gdal.Open(str(grid_path))
    elev_arr = grid.ReadAsArray()
    assert np.all(elev_arr != -9999), "Elevation grid must not have missing values"
    print(f"2. Elevation grid built: shape {elev_arr.shape}, range [{elev_arr.min():.2f}, {elev_arr.max():.2f}] m")

    # 3. Slope raster
    slope_path = reach_dir / "hamirpur-slope-degrees.tif"
    gdal.DEMProcessing(str(slope_path), grid, "slope", computeEdges=True)
    slope_arr = read(slope_path)
    print(f"3. Slope raster built: range [{slope_arr.min():.2f}, {slope_arr.max():.2f}] deg")

    # 4. OSM River distance
    river_file = source_dir / "river-source.json"
    if not river_file.exists():
        river_data = fetch_osm_waterways(config["bounds"])
        river_file.write_text(json.dumps(river_data, indent=2), encoding="utf-8")
    else:
        river_data = json.loads(river_file.read_text(encoding="utf-8"))

    dist_arr, yamuna_ways, excluded = build_river_distance(reach_dir, "hamirpur", grid, river_data)
    print(f"4. River distance built: min={dist_arr.min():.2f}m, max={dist_arr.max():.2f}m, "
          f"included={yamuna_ways} Yamuna ways, excluded={len(excluded)} other ways")

    near_river_elev = elev_arr[np.isfinite(elev_arr) & (dist_arr >= 0) & (dist_arr <= 100)]
    assert near_river_elev.size > 0, "Near-river elevation samples must exist"
    median_river_elev = float(np.median(near_river_elev))
    print(f"   Near-river elevation samples (<=100m): {near_river_elev.size}, median: {median_river_elev:.2f} m")

    # 5. Train fixed model on Agra July 2023
    train_elev = read(pilot / "agra-pilot-elevation.tif")
    train_slope = read(pilot / "agra-pilot-slope-degrees.tif")
    train_dist = read(pilot / "agra-pilot-river-distance-metres.tif")
    train_labels = read(pilot / "agra-possible-new-water.tif")

    train_feats, train_target, _ = samples(train_elev, train_slope, train_dist, train_labels)

    settings = json.loads((ROOT / "analysis/model-settings.json").read_text())
    model = RandomForestClassifier(**settings["random_forest"], random_state=settings["seed"],
                                   class_weight="balanced", n_jobs=-1)
    model.fit(train_feats, train_target)

    # Verify baseline reproduction
    verified_baseline = reproduce_july_2023(model)
    print("5. Fixed Agra RF trained. July 2023 baseline verified:", verified_baseline)

    # 6. Generate frozen predictions on Hamirpur
    h, w = elev_arr.shape
    features_all = np.stack([river_relative_height(elev_arr, dist_arr),
                             np.log1p(dist_arr), np.log1p(slope_arr)], axis=-1)
    valid_spatial = np.isfinite(features_all).all(axis=-1) & (elev_arr != -9999) & (dist_arr != -9999) & (slope_arr != -9999)

    # RF probability
    prob_array = np.full((h, w), -9999.0, dtype=np.float32)
    scores = model.predict_proba(features_all[valid_spatial])[:, 1]
    prob_array[valid_spatial] = scores
    rf_path = reach_dir / "hamirpur-terrain-rf-prob.tif"
    write_raster(rf_path, prob_array, grid, -9999.0, gdal.GDT_Float32)

    # Nearest river rank
    rank_array = np.full((h, w), -9999.0, dtype=np.float32)
    dist_valid = dist_arr[valid_spatial]
    ranks = rankdata(-dist_valid).astype(np.float32)
    rank_array[valid_spatial] = ranks
    dist_path = reach_dir / "hamirpur-river-distance-rank.tif"
    write_raster(dist_path, rank_array, grid, -9999.0, gdal.GDT_Float32)

    rf_sha = get_sha256(rf_path)
    dist_sha = get_sha256(dist_path)
    print(f"6. Frozen predictions generated:\n  RF: {rf_path.name} (SHA: {rf_sha})\n  Rank: {dist_path.name} (SHA: {dist_sha})")

    if archived is not None:
        if (rf_sha, dist_sha) != (archived["rf_probability_sha256"], archived["river_distance_rank_sha256"]):
            raise ValueError("Rebuilt predictions differ from the frozen Hamirpur experiment")
        return

    # 7. Write dated experiment manifest
    created_at = datetime.now(IST).isoformat()
    manifest = {
        "manifest_version": "1.0",
        "created_at_ist": created_at,
        "objective": "Spatial transfer test of Agra July 2023 3-input terrain Random Forest and Nearest-River baseline on genuinely new reach: Hamirpur (August 2022 event, Orbit 129 ascending)",
        "selected_reach": {
            "name": "hamirpur",
            "study_window_epsg_4326": config["bounds"],
            "epsg": 32644,
            "grid_dimensions": [int(w), int(h)],
            "cell_size_m": [30.0, 30.0],
            "total_grid_cells": int(w * h),
            "valid_terrain_cells": int(valid_spatial.sum()),
            "overlap_check_with_existing_reaches": separation,
            "selection_rationale": "Located on the Lower Yamuna mainstem at the Betwa confluence; 100% covered by existing local Sentinel-1 Orbit 129 archive; active CWC HHS telemetry gauge station 016-LYDAGRA within the window; complete separation from previous study windows.",
            "river_geometry": {
                "river": "Yamuna",
                "osm_yamuna_ways_included": yamuna_ways,
                "osm_excluded_waterways": excluded,
                "min_distance_to_yamuna_m": float(dist_arr.min()),
                "max_distance_to_yamuna_m": float(dist_arr.max()),
                "elevation_samples_within_100m": int(near_river_elev.size),
                "median_river_elevation_m": median_river_elev
            }
        },
        "test_episode": {
            "episode": "August 2022",
            "orbit": 129,
            "pass_direction": "ascending",
            "polarization": "VV",
            "acquisition_gap_days": 12,
            "scenes": [
                "S1A_IW_GRDH_1SDV_20220809T124642_20220809T124711_044476_054EB7_806F.zip",
                "S1A_IW_GRDH_1SDV_20220821T124643_20220821T124712_044651_05549B_DB70.zip"
            ],
            "scene_history": "Same Orbit 129 archive was evaluated on Auraiya and Bateshwar in multi-event fresh evaluation; never evaluated or processed for Hamirpur."
        },
        "gauge_station": {
            "station_code": "016-LYDAGRA",
            "station_name": "Hamirpur",
            "station_lon_lat": config["station_lon_lat"],
            "river": "Yamuna",
        },
        "training_event": {
            "reach": "agra",
            "episode": "July 2023",
            "orbit": 63,
            "features": [
                "river_relative_height (elevation minus median elevation within 100 m of river)",
                "log1p(distance to mapped Yamuna centreline in metres)",
                "log1p(slope in degrees)"
            ],
            "model_settings": settings
        },
        "radar_change_screening_rule": {
            "description": "August 21 signal < -17 dB, August 9 signal >= -17 dB, and drop exceeding 3 dB",
            "formula": "(before >= -17.0) & (after < -17.0) & (after < before - 3.0)",
            "missing_value": 255
        },
        "frozen_predictions": {
            "rf_probability_raster": "reaches/hamirpur/hamirpur-terrain-rf-prob.tif",
            "rf_probability_sha256": rf_sha,
            "river_distance_rank_raster": "reaches/hamirpur/hamirpur-river-distance-rank.tif",
            "river_distance_rank_sha256": dist_sha
        },
        "evaluation_budgets_km2": [1, 2, 5, 10, 20],
        "primary_comparison_budget_km2": 5,
        "radar_water_mask_generated_at_freeze_time": False
    }

    manifest_path = ROOT / "regional/hamirpur_experiment_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2))
    print(f"7. Dated experiment manifest written to {manifest_path} with frozen prediction checksums.")


def build_hamirpur_reach():
    folder = ROOT / "reaches/hamirpur"
    manifest = ROOT / "regional/hamirpur_experiment_manifest.json"
    if manifest.is_file():
        entry = json.loads(manifest.read_text())["frozen_predictions"]
        for key in ("rf_probability", "river_distance_rank"):
            if get_sha256(ROOT / entry[key + "_raster"]) != entry[key + "_sha256"]:
                raise ValueError(f"Archived Hamirpur {key} checksum mismatch")
        with TemporaryDirectory() as tmp:
            build(Path(tmp), entry)
        print("Verified both predictions without overwriting the archived experiment.")
    elif (folder / "hamirpur-possible-new-water.tif").exists():
        raise ValueError("A radar mask already exists; cannot recreate an original pre-event freeze.")
    else:
        build(folder)


if __name__ == "__main__":
    build_hamirpur_reach()
