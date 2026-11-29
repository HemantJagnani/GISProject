"""Match satellite passes to the preceding complete IST day's gauge observations."""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
from urllib.parse import urlencode
from urllib.request import urlopen
from pathlib import Path

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
HISTORY_URL = "https://ffs.india-water.gov.in/iam/api/new-entry-data/specification/"
IST = timezone(timedelta(hours=5, minutes=30))


def match(daily, history_dir):
    matches = []
    for folder, station in [('pilot-data', '001-LYDAGRA'), ('regional', '006-LYDAGR')]:
        table = pq.read_table(daily, filters=[('station_code', '=', station),
                                              ('datatype_code', '=', 'HHS'),
                                              ('unit', '=', 'm')]).to_pylist()
        if history_dir:
            history = json.loads((history_dir / f"{station}.json").read_text())
        else:
            filters = {}
            for clause, field, value in [("where", "id.stationCode", station), ("and", "id.datatypeCode", "HHS")]:
                filters[clause] = {"expression": {"fieldName": field, "operator": "eq",
                                                  "value": value, "valueIsRelationField": False}}
            query = urlencode({"specification": json.dumps(filters, separators=(",", ":"))})
            with urlopen(HISTORY_URL + "?" + query, timeout=90) as response:
                history = json.load(response)
        observations = {}
        for row in history:
            key = row["id"]
            if key["stationCode"] == station and key["datatypeCode"] == "HHS":
                value = row["dataValidatedValue"]
                if value is None:
                    value = row["dataValue"]
                if value is not None and 0 < value < 200:
                    observations[datetime.fromisoformat(key["dataTime"]).replace(tzinfo=IST)] = value
        for scene in sorted((ROOT / folder).glob('S1A*.zip')):
            utc = datetime.strptime(scene.name.split('_')[4], '%Y%m%dT%H%M%S').replace(tzinfo=timezone.utc)
            local = utc.astimezone(IST)
            day = local.date() - timedelta(days=1)
            rows = [row for row in table if str(row['date_ist']) == day.isoformat()]
            if len(rows) > 1:
                raise ValueError(f'Duplicate daily summary for {station} on {day}')
            row = rows[0] if rows else {}
            if row and not (row['n_obs'] > 0 and 0 < row['min'] <= row['mean'] <= row['max'] < 200):
                raise ValueError(f'Invalid daily summary for {station} on {day}')
            eligible = [ts for ts in observations if local - timedelta(hours=1) <= ts <= local]
            measured = max(eligible, default=None)
            matches.append(dict(station=station, scene=scene.stem, pass_ist=local.isoformat(),
                                observation_day=str(day), previous_day_mean_m=row.get('mean'),
                                observed_at_ist=measured.isoformat() if measured else None,
                                level_m=observations.get(measured), observations=row.get('n_obs', 0)))
    return matches


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('daily', type=Path)
    parser.add_argument("history_dir", nargs="?", type=Path, help="Directory with station-code.json CWC HHS responses")
    args = parser.parse_args()
    daily = args.daily
    result = dict(source='https://diagram-chasing.github.io/cwc-flood-forecasts/daily.parquet',
                  attribution='Central Water Commission, archived by diagram-chasing (ODbL 1.0)',
                  sha256=hashlib.sha256(daily.read_bytes()).hexdigest(), hourly_source=HISTORY_URL, matches=match(daily, args.history_dir))
    (ROOT / 'regional/gauge-scene-matches.json').write_text(json.dumps(result, indent=2))

