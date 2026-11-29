"""Evaluate the registered July Hamirpur pair against the archived predictions."""
import argparse
import json

import numpy as np
from osgeo import gdal

from build_hamirpur_terrain_and_freeze import verify_study_window
from evaluate_hamirpur_either_river import ROOT, evaluate, h_dir
from process_hamirpur_event import match_hamirpur_gauges
from process_fresh_events import frozen_grids
from prepare_radar import process_pair
from train_advanced_ml_and_benchmark import read


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--from-raw", action="store_true")
    parser.add_argument("--refresh-gauges", action="store_true")
    args = parser.parse_args()
    manifest = json.loads((ROOT / "regional/hamirpur_july_2023_manifest.json").read_text())
    episode = manifest["episode"]
    config = json.loads((h_dir / "config.json").read_text())
    config["dates"] = episode["dates"]
    verify_study_window(config)
    scenes = []
    for day, filename in zip(config["dates"], episode["scenes"], strict=True):
        scene, = (ROOT / config["scene_directory"]).glob(f"S1A*_{day}T*.zip")
        if scene.name != filename:
            raise ValueError(f"Wrong radar archive for {day}")
        scenes.append(scene)
    frozen_grids("hamirpur", h_dir / "hamirpur-elevation.tif", manifest["frozen_predictions"],
                 ("rf_probability", "river_distance_rank", "either_river_distance_rank"))
    folder = h_dir / "event-2023"
    folder.mkdir(exist_ok=True)
    mask = folder / "hamirpur-possible-new-water.tif"
    paths = [folder / f"hamirpur-{day}-radar-db.tif" for day in config["dates"]]
    if args.from_raw or not all(path.exists() for path in [mask, *paths]):
        process_pair("hamirpur", h_dir, "hamirpur-", config["dates"], folder,
                     scene_folder=scenes[0].parent, dem_path=h_dir / "terrain-source.tif")
    ref = gdal.Open(str(mask))
    for path in paths:
        ds = gdal.Open(str(path))
        if (ds.GetGeoTransform() != ref.GetGeoTransform() or not ds.GetSpatialRef().IsSame(ref.GetSpatialRef())
                or (ds.RasterXSize, ds.RasterYSize) != (ref.RasterXSize, ref.RasterYSize)):
            raise ValueError(f"Radar grid mismatch: {path}")
    before, after = (read(path).astype(np.float32) for path in paths)
    expected = np.where(np.isfinite(before) & np.isfinite(after),
                        (before >= -17) & (after < -17) & (after < before - 3), 255)
    if not np.array_equal(expected, ref.ReadAsArray()):
        raise ValueError("July water mask differs from the two archived radar passes")
    gauge_file = folder / "gauge-matches.json"
    if args.refresh_gauges or not gauge_file.exists():
        match_hamirpur_gauges(config, scenes, gauge_file)
    gauge = json.loads(gauge_file.read_text())
    from datetime import datetime, timezone
    pass_times = [datetime.strptime(p.name.split("_")[4], "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc) for p in scenes]
    if (gauge["station"] != config["station"] or
            [datetime.fromisoformat(m["pass_ist"]) for m in gauge["matches"]] != pass_times):
        raise ValueError("Gauge record belongs to another station or pass")
    result = evaluate(folder, episode["name"])
    result["valid_cells"] = result.pop("usable_cells")
    result.update(orbit=episode["orbit"], pass_direction=episode["pass_direction"], station=config["station"],
                  stage_change_m=gauge["stage_change_m"], prevalence_pct=round(100 * result["radar_positive_cells"] / result["valid_cells"], 4))
    (folder / "evaluation.json").write_text(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
