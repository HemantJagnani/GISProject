"""Summarize the completed July 2023 maps and their observation coverage."""
import json
from pathlib import Path

from osgeo import gdal
import numpy as np

from compare_gauge_models import cell_area_km2

ROOT = Path(__file__).resolve().parents[1]


def main():
    pilot_dir = ROOT / "pilot-data"
    regional = ROOT / "regional"
    pilot_gauges = json.loads((regional / "gauge-scene-matches.json").read_text())["matches"]
    entries = []
    sources = {
        "agra": pilot_dir,
        "bateshwar": ROOT / "reaches/bateshwar",
        "etawah": ROOT / "reaches/etawah",
        "auraiya": ROOT / "reaches/auraiya",
        "kalpi": regional,
    }
    for name, folder in sources.items():
        path = folder / f"{name}-possible-new-water.tif"
        if name in {"agra", "kalpi"}:
            station = "001-LYDAGRA" if name == "agra" else "006-LYDAGR"
            gauges = [g for g in pilot_gauges if g["station"] == station and g["pass_ist"][:4] == "2023"]
        else:
            gauge_file = folder / "gauge-matches.json"
            gauges = json.loads(gauge_file.read_text())["matches"] if gauge_file.exists() else []
        ds = gdal.Open(str(path))
        mask = ds.ReadAsArray()
        if not np.isin(mask, [0, 1, 255]).all():
            raise ValueError(f"Unexpected class in {path}")
        area = cell_area_km2(path)
        valid = int(np.isin(mask, [0, 1]).sum())
        positive = int((mask == 1).sum())
        if not valid:
            raise ValueError(f"No usable observations in {path}")
        ordered = sorted(gauges, key=lambda item: item["pass_ist"])
        dates = sorted(p.stem.split("-")[1] for p in folder.glob(f"{name}-2023*-radar-db.tif"))
        if len(dates) != 2:
            raise ValueError(f"Expected one June/July pair in {folder}")
        if ordered and [g["pass_ist"][:10].replace("-", "") for g in ordered] != dates:
            raise ValueError(f"Gauge and radar dates differ in {folder}")
        entries.append(dict(reach=name, dates=dates, map_path=path.relative_to(ROOT).as_posix(),
                            valid_cells=valid, missing_cells=int(mask.size - valid),
                            possible_new_water_cells=positive,
                            observed_km2=round(valid * area, 4),
                            possible_new_water_km2=round(positive * area, 4),
                            gauge_rise_m=round(ordered[1]["level_m"]-ordered[0]["level_m"], 2) if ordered else None))
    target = regional / "july-2023-reach-inventory.json"
    pending = target.with_suffix(".pending.json")
    pending.write_text(json.dumps(dict(episode="July 2023", reaches=entries), indent=2))
    pending.replace(target)


if __name__ == "__main__":
    main()
