"""Match Etawah gauge observations to the configured radar passes."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import requests


def lookup_matches(station, scenes):
    source="https://ffs.india-water.gov.in/iam/api/new-entry-data/specification/"
    spec={}
    for clause,field,value in [("where","id.stationCode",station),("and","id.datatypeCode","HHS")]:
        spec[clause]={"expression":{"fieldName":field,"operator":"eq","valueIsRelationField":False,"value":value}}
    response=requests.get(source,params={"specification":json.dumps(spec,separators=(",",":"))},timeout=90)
    response.raise_for_status()
    records=response.json()
    matches=[]
    local_zone=timezone(timedelta(hours=5,minutes=30))
    for scene in scenes:
        local=datetime.strptime(scene.name.split("_")[4],"%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc).astimezone(local_zone)
        cutoff=(local-timedelta(hours=1)).isoformat()[:19]
        readings=[]
        for row in records:
            key=row["id"]
            if key["stationCode"]==station and key["datatypeCode"]=="HHS" and cutoff<=key["dataTime"]<=local.isoformat()[:19]:
                level=row["dataValidatedValue"] if row["dataValidatedValue"] is not None else row["dataValue"]
                if level is not None and 0<level<300:
                    readings.append((key["dataTime"],level))
        stamp,level=max(readings)
        matches.append(dict(pass_ist=local.isoformat(),observed_ist=stamp+"+05:30",level_m=level))
    return dict(source=source, station=station, matches=matches)


def gauge_matches(config):
    c = json.loads(config.read_text())
    scenes = []
    for day in c["dates"]:
        scene, = (config.resolve().parents[2] / c["scene_directory"]).glob(f"S1A*_{day}T*.zip")
        scenes.append(scene)
    result = lookup_matches(c["station"], scenes)
    (config.parent / "gauge-matches.json").write_text(json.dumps(result, indent=2))


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("config",type=Path)
    gauge_matches(parser.parse_args().config)
