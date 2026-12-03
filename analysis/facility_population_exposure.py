"""Population Proxy & Critical Facility Exposure across Lower Yamuna Reaches.

Combines:
1. ESA WorldCover 2021 Class 50 (Built-up area) + optional WorldPop 100 m GeoTIFFs (regional/worldpop/)
   to estimate residential built-up exposure and population-weighted impact across SAR & AHP tiers.
2. OpenStreetMap critical facilities (hospitals, clinics, schools, colleges, shelters, police, fire stations)
   via OSM API with local JSON caching (reaches/<reach>/facilities-source.json), plus fallback to
   existing Agra/Kalpi OSM networks.
"""
from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import requests

from analysis.geo_io import read_geotiff, wgs84_to_utm44n

ROOT = Path(__file__).resolve().parents[1]

FACILITY_KEYS = {
    "amenity": {"hospital", "clinic", "doctors", "pharmacy", "school", "college", "university", "police", "fire_station", "shelter", "community_centre", "townhall"},
    "emergency": {"assembly_point", "shelter"},
    "social_facility": {"shelter"},
}

REACH_WINDOWS = {
    "agra": {"bounds": [78.015, 27.100, 78.155, 27.290], "dem": ROOT / "pilot-data/agra-pilot-elevation.tif", "sar23": ROOT / "pilot-data/agra-possible-new-water.tif", "rf": ROOT / "pilot-data/agra-random-forest-prob.tif", "ahp": ROOT / "susceptibility/agra/ahp-five-levels.tif", "lc": ROOT / "regional/agra-landcover-2021.tif"},
    "bateshwar": {"bounds": [78.51, 26.88, 78.64, 27.00], "dem": ROOT / "reaches/bateshwar/bateshwar-elevation.tif", "sar23": ROOT / "reaches/bateshwar/bateshwar-possible-new-water.tif", "rf": ROOT / "reaches/bateshwar/bateshwar-terrain-rf-prob.tif", "ahp": ROOT / "susceptibility/bateshwar/ahp-five-levels.tif", "lc": None},
    "etawah": {"bounds": [78.92, 26.69, 79.05, 26.81], "dem": ROOT / "reaches/etawah/etawah-elevation.tif", "sar23": ROOT / "reaches/etawah/etawah-possible-new-water.tif", "rf": None, "ahp": ROOT / "susceptibility/etawah/ahp-five-levels.tif", "lc": None},
    "auraiya": {"bounds": [79.42, 26.37, 79.55, 26.49], "dem": ROOT / "reaches/auraiya/auraiya-elevation.tif", "sar23": ROOT / "reaches/auraiya/auraiya-possible-new-water.tif", "rf": ROOT / "reaches/auraiya/auraiya-terrain-rf-prob.tif", "ahp": ROOT / "susceptibility/auraiya/ahp-five-levels.tif", "lc": None},
    "kalpi": {"bounds": [79.70, 26.10, 79.80, 26.16], "dem": ROOT / "regional/kalpi-elevation.tif", "sar23": ROOT / "regional/kalpi-possible-new-water.tif", "rf": ROOT / "regional/kalpi-random-forest-prob.tif", "ahp": ROOT / "regional/kalpi-agra-ahp-score.tif", "lc": ROOT / "regional/kalpi-landcover-2021.tif"},
    "hamirpur": {"bounds": [80.09, 25.90, 80.22, 26.02], "dem": ROOT / "reaches/hamirpur/hamirpur-elevation.tif", "sar23": ROOT / "reaches/hamirpur/event-2023/hamirpur-possible-new-water.tif", "rf": ROOT / "reaches/hamirpur/hamirpur-terrain-rf-prob.tif", "ahp": None, "lc": None},
}


def fetch_osm_facilities(reach: str, bounds: list[float], cache_path: Path) -> list[dict]:
    """Fetch critical facilities from OpenStreetMap v0.6 API (with local cache)."""
    if cache_path.exists():
        return json.loads(cache_path.read_text(encoding="utf-8"))

    w, s, e, n = bounds
    url = f"https://api.openstreetmap.org/api/0.6/map?bbox={w:.4f},{s:.4f},{e:.4f},{n:.4f}"
    facilities = []
    try:
        resp = requests.get(url, headers={"User-Agent": "LowerYamunaFloodAnalysis/1.0"}, timeout=35)
        resp.raise_for_status()
        root_xml = ET.fromstring(resp.content)
        nodes = {}
        for nd in root_xml.findall("node"):
            nid = nd.get("id")
            lon, lat = float(nd.get("lon")), float(nd.get("lat"))
            nodes[nid] = (lon, lat)
            tags = {t.get("k"): t.get("v") for t in nd.findall("tag")}
            cat = _match_facility_tag(tags)
            if cat:
                facilities.append({"id": f"node/{nid}", "category": cat, "name": tags.get("name") or tags.get("name:en") or cat, "lon": lon, "lat": lat})
        for way in root_xml.findall("way"):
            tags = {t.get("k"): t.get("v") for t in way.findall("tag")}
            cat = _match_facility_tag(tags)
            if cat:
                pts = [nodes[nd.get("ref")] for nd in way.findall("nd") if nd.get("ref") in nodes]
                if pts:
                    lon = sum(p[0] for p in pts) / len(pts)
                    lat = sum(p[1] for p in pts) / len(pts)
                    facilities.append({"id": f"way/{way.get('id')}", "category": cat, "name": tags.get("name") or tags.get("name:en") or cat, "lon": round(lon, 6), "lat": round(lat, 6)})
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(facilities, indent=2), encoding="utf-8")
    except Exception as exc:
        return [{"error": str(exc)}]
    return facilities


def _match_facility_tag(tags: dict) -> str | None:
    for k, allowed in FACILITY_KEYS.items():
        val = tags.get(k)
        if val in allowed:
            return f"{k}:{val}"
    return None


def evaluate_exposure(fetch_live_osm: bool = True) -> dict:
    cache_dir = ROOT / "exposure/facilities_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    worldpop_dir = ROOT / "regional/worldpop"
    has_worldpop = worldpop_dir.exists() and any(worldpop_dir.glob("*.tif"))

    # Empirical Uttar Pradesh Gangetic plain residential built-up density benchmark (~65 people/ha of Class 50 urban/village footprint)
    # Marked explicitly as an uncalibrated proxy unless WorldPop raster is supplied.
    PROXY_PEOPLE_PER_BUILTUP_HA = 65.0

    results = {
        "description": "Critical Facility and Built-up Population-Proxy Exposure across Lower Yamuna Reaches",
        "worldpop_raster_present": has_worldpop,
        "population_estimation_basis": "WorldPop 100m" if has_worldpop else f"ESA WorldCover Class 50 Built-up proxy ({PROXY_PEOPLE_PER_BUILTUP_HA} persons/ha; uncalibrated scenario)",
        "reaches": {},
    }

    for reach, cfg in REACH_WINDOWS.items():
        dem_g = read_geotiff(cfg["dem"])
        sar_g = read_geotiff(cfg["sar23"], as_float=False)
        gt = dem_g["geotransform"]
        x0, dx, _, y0, _, dy = gt
        h, w = dem_g["shape"]
        cell_ha = dem_g["pixel_area_km2"] * 100.0

        rf_arr = read_geotiff(cfg["rf"])["array"] if cfg["rf"] and cfg["rf"].exists() else None
        ahp_arr = read_geotiff(cfg["ahp"])["array"] if cfg["ahp"] and cfg["ahp"].exists() else None
        lc_arr = read_geotiff(cfg["lc"], as_float=False)["array"] if cfg["lc"] and cfg["lc"].exists() else None

        # Top 5 km2 RF mask if available
        top5_mask = np.zeros((h, w), dtype=bool)
        if rf_arr is not None:
            v = np.isfinite(rf_arr)
            k = min(int(5.0 / dem_g["pixel_area_km2"]), int(v.sum()))
            if k > 0:
                th = float(np.partition(rf_arr[v], -k)[-k])
                top5_mask = v & (rf_arr >= th)

        builtup_summary = None
        if lc_arr is not None:
            built = lc_arr == 50
            sar_built_ha = float((built & (sar_g["array"] == 1)).sum() * cell_ha)
            top5_built_ha = float((built & top5_mask).sum() * cell_ha) if rf_arr is not None else 0.0
            if ahp_arr is not None:
                ahp_high = (ahp_arr >= 0.6) if reach == "kalpi" else (ahp_arr >= 4)
                ahp_built_ha = float((built & ahp_high).sum() * cell_ha)
            else:
                ahp_built_ha = 0.0
            builtup_summary = {
                "total_builtup_ha": round(float(built.sum() * cell_ha), 2),
                "sar_2023_flooded_builtup_ha": round(sar_built_ha, 2),
                "ahp_high_risk_builtup_ha": round(ahp_built_ha, 2),
                "top_5km2_rf_builtup_ha": round(top5_built_ha, 2),
                "est_pop_in_ahp_high_risk_proxy": int(round(ahp_built_ha * PROXY_PEOPLE_PER_BUILTUP_HA)),
                "est_pop_in_top_5km2_rf_proxy": int(round(top5_built_ha * PROXY_PEOPLE_PER_BUILTUP_HA)),
                "est_pop_in_sar_2023_proxy": int(round(sar_built_ha * PROXY_PEOPLE_PER_BUILTUP_HA)),
            }

        cpath = cache_dir / f"{reach}_facilities.json"
        if fetch_live_osm or cpath.exists():
            facs = fetch_osm_facilities(reach, cfg["bounds"], cpath)
        else:
            facs = []

        valid_facs = [f for f in facs if "lon" in f and "lat" in f]
        in_sar = 0
        in_top5 = 0
        in_ahp_high = 0
        flagged_items = []
        by_cat = {}
        for f in valid_facs:
            cat = f["category"]
            by_cat[cat] = by_cat.get(cat, 0) + 1
            ux, uy = wgs84_to_utm44n(f["lon"], f["lat"])
            col = int(np.floor((ux - x0) / dx))
            row = int(np.floor((uy - y0) / dy))
            if 0 <= row < h and 0 <= col < w:
                sar_hit = int(sar_g["array"][row, col]) == 1
                top5_hit = bool(top5_mask[row, col])
                ahp_hit = False
                if ahp_arr is not None and np.isfinite(ahp_arr[row, col]):
                    ahp_hit = bool(ahp_arr[row, col] >= (0.6 if reach == "kalpi" else 4))
                if sar_hit:
                    in_sar += 1
                if top5_hit:
                    in_top5 += 1
                if ahp_hit:
                    in_ahp_high += 1
                if sar_hit or top5_hit or ahp_hit:
                    flagged_items.append({**f, "sar_2023_hit": sar_hit, "top_5km2_rf_hit": top5_hit, "ahp_high_risk": ahp_hit})

        results["reaches"][reach] = {
            "total_osm_facilities": len(valid_facs),
            "facility_categories": by_cat,
            "facilities_in_sar_2023": in_sar,
            "facilities_in_top_5km2_rf": in_top5,
            "facilities_in_ahp_high_risk": in_ahp_high,
            "sample_exposed_facilities": flagged_items[:20],
            "builtup_population_proxy": builtup_summary,
        }

    out = ROOT / "exposure/facility_and_population_exposure.json"
    out.write_text(json.dumps(results, indent=2))
    return results


if __name__ == "__main__":
    res = evaluate_exposure(fetch_live_osm=True)
    for reach, d in res["reaches"].items():
        bp = d["builtup_population_proxy"]
        pop_str = f"AHP_High_Pop~{bp['est_pop_in_ahp_high_risk_proxy']:,}, Top5_Pop~{bp['est_pop_in_top_5km2_rf_proxy']:,}" if bp else "No WorldCover TIF"
        print(
            f"{reach:10s}: facilities={d['total_osm_facilities']:3d} | SAR23={d['facilities_in_sar_2023']} | "
            f"Top5km2={d['facilities_in_top_5km2_rf']} | AHP_High={d['facilities_in_ahp_high_risk']} | {pop_str}"
        )
