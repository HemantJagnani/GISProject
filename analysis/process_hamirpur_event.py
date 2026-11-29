"""Phase 3: Process Hamirpur radar pair with SNAP, match CWC gauge readings, and evaluate frozen models."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import xml.etree.ElementTree as ET

from shapely.geometry import box
import requests

from compare_gauge_models import cell_area_km2
from prepare_radar import process_pair

ROOT = Path(__file__).resolve().parents[1]
IST = timezone(timedelta(hours=5, minutes=30))


def match_hamirpur_gauges(config, scenes, out_file=ROOT / "reaches/hamirpur/gauge-matches.json"):
    station = config["station"]
    url = "https://ffs.india-water.gov.in/iam/api/new-entry-data/specification/"
    spec = {
        "where": {
            "expression": {"fieldName": "id.stationCode", "operator": "eq", "value": station, "valueIsRelationField": False}
        },
        "and": {
            "expression": {"fieldName": "id.datatypeCode", "operator": "eq", "value": "HHS", "valueIsRelationField": False}
        }
    }
    try:
        r = requests.get(url, params={"specification": json.dumps(spec, separators=(",", ":"))}, timeout=30)
        r.raise_for_status()
        records = r.json()
    except requests.RequestException as exc:
        cache = out_file
        if cache.exists():
            saved = json.loads(cache.read_text())
            stamps = [datetime.strptime(scene.name.split("_")[4], "%Y%m%dT%H%M%S")
                      .replace(tzinfo=timezone.utc).astimezone(IST).isoformat() for scene in scenes]
            if (saved.get("source") == url and saved.get("station") == station and
                    [m["pass_ist"] for m in saved["matches"]] == stamps):
                print(f"CWC unavailable ({exc}); using saved readings for the same station and passes.")
                return saved
        print(f"CWC unavailable ({exc}); recording missing readings.")
        records = []

    matches = []
    for scene in scenes:
        utc = datetime.strptime(scene.name.split("_")[4], "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)
        local = utc.astimezone(IST)
        cutoff = (local - timedelta(hours=1)).isoformat()[:19]
        local_iso = local.isoformat()[:19]

        readings = []
        for row in records:
            key = row["id"]
            if key["stationCode"] == station and key["datatypeCode"] == "HHS" and cutoff <= key["dataTime"] <= local_iso:
                val = row["dataValidatedValue"] if row["dataValidatedValue"] is not None else row["dataValue"]
                if val is not None and 0 < val < 200:
                    readings.append((key["dataTime"], val))
        if not readings:
            matches.append(dict(pass_ist=local.isoformat(), observed_ist=None, level_m=None, time_lag_minutes=None))
            continue
        stamp, level = max(readings)
        time_lag = (local - datetime.fromisoformat(stamp).replace(tzinfo=IST)).total_seconds() / 60.0
        matches.append({
            "pass_ist": local.isoformat(),
            "observed_ist": stamp + "+05:30",
            "level_m": level,
            "time_lag_minutes": round(time_lag, 1)
        })

    stage_change = None
    trend = None
    if all(m["level_m"] is not None for m in matches):
        stage_change = round(matches[1]["level_m"] - matches[0]["level_m"], 2)
        trend = "rising" if stage_change > 0.1 else ("falling" if stage_change < -0.1 else "steady")

    res = {
        "source": url,
        "station": station,
        "station_name": config.get("station_name", "Hamirpur"),
        "matches": matches,
        "stage_change_m": stage_change,
        "river_trend": trend
    }
    out_file.write_text(json.dumps(res, indent=2))
    print(f"Gauge matches saved to {out_file}: stage change = {stage_change} m ({trend})")
    return res


def process_hamirpur_radar(reach_dir, config):
    scenes_folder = ROOT / config["scene_directory"]
    scenes = [next(scenes_folder.glob(f"S1A*_{day}T*.zip")) for day in config["dates"]]

    # 1. Prepare XML graph
    ref_graph = scenes_folder / config["reference_graph"]
    graph = ET.parse(ref_graph)
    area = box(*config["bounds"])
    graph.find(".//geoRegion").text = area.buffer(0.03).envelope.wkt
    graph.find(".//mapProjection").text = f"EPSG:{config['epsg']}"
    graph_path = reach_dir / f"{config['name']}-radar.xml"
    graph.write(graph_path)
    print(f"Radar graph written to {graph_path}")

    # 2. Run SNAP GPT
    dem_path = reach_dir / "terrain-source.tif"
    print("Running ESA SNAP GPT on Sentinel-1 pair...")
    process_pair(config["name"], reach_dir, f"{config['name']}-", config["dates"], reach_dir,
                 scene_folder=scenes_folder, dem_path=dem_path)
    print("Radar pair processed and water mask generated.")

    # 3. Match gauges
    return scenes


def evaluate_hamirpur():
    reach_dir = ROOT / "reaches/hamirpur"
    manifest_path = ROOT / "regional/hamirpur_experiment_manifest.json"
    manifest = json.loads(manifest_path.read_text())

    from process_fresh_events import evaluate_predictions

    episode = manifest["test_episode"]
    labels = reach_dir / "hamirpur-possible-new-water.tif"
    res = evaluate_predictions("hamirpur", episode["episode"], reach_dir, cell_area_km2(labels),
                               manifest["frozen_predictions"])
    res["episode"] = res.pop("event")
    res.update(orbit=episode["orbit"], pass_direction=episode["pass_direction"],
               station=manifest["gauge_station"]["station_code"])
    path = reach_dir / "evaluation.json"
    path.write_text(json.dumps(res, indent=2))
    print(res["five_km2_disagreement_breakdown"])
    return res


def main():
    reach_dir = ROOT / "reaches/hamirpur"
    config = json.loads((reach_dir / "config.json").read_text())
    import argparse
    from process_fresh_events import frozen_grids
    parser = argparse.ArgumentParser()
    parser.add_argument("--reuse-radar", action="store_true", help="Evaluate previously processed radar and retain saved gauge observations")
    parser.add_argument("--refresh-gauges", action="store_true", help="Retrieve gauge observations even with cached radar")
    args = parser.parse_args()
    manifest = json.loads((ROOT / "regional/hamirpur_experiment_manifest.json").read_text())
    frozen_grids("hamirpur", reach_dir / "hamirpur-elevation.tif", manifest["frozen_predictions"])
    for day, expected in zip(config["dates"], manifest["test_episode"]["scenes"], strict=True):
        scene, = (ROOT / config["scene_directory"]).glob(f"S1A*_{day}T*.zip")
        if scene.name != expected:
            raise ValueError(f"Unexpected archive for {day}: {scene.name}")
    if not args.reuse_radar:
        process_hamirpur_radar(reach_dir, config)
    if not args.reuse_radar or args.refresh_gauges:
        scenes = [ROOT / config["scene_directory"] / n for n in manifest["test_episode"]["scenes"]]
        match_hamirpur_gauges(config, scenes)
    evaluate_hamirpur()


if __name__ == "__main__":
    main()
