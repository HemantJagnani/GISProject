"""Population Proxy & Critical Facility Exposure across Lower Yamuna Reaches.

Combines:
1. ESA WorldCover 2021 Class 50 (built-up area)
   to estimate residential built-up exposure and population-weighted impact across SAR & AHP tiers.
2. OpenStreetMap critical facilities (hospitals, clinics, schools, colleges, shelters, police, fire stations)
   via OSM API with local JSON caching (reaches/<reach>/facilities-source.json), plus fallback to
   existing Agra/Kalpi OSM networks.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import requests

from analysis.geo_io import read_geotiff, wgs84_to_utm44n

ROOT = Path(__file__).resolve().parents[1]

OVERPASS_ENDPOINTS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
)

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


def fetch_osm_facilities(reach: str, bounds: list[float], cache_path: Path, refresh: bool = False) -> list[dict]:
    """Fetch critical facilities from OpenStreetMap Overpass API (`out center tags;`) with local cache."""
    if not refresh and cache_path.exists():
        cached = json.loads(cache_path.read_text(encoding="utf-8"))
        # Reuse valid caches (including genuinely empty rural bboxes `[]`) unless an error was recorded
        if isinstance(cached, list) and not any("error" in item for item in cached):
            return cached

    w, s, e, n = bounds
    query = (
        f"[out:json][timeout:30];\n"
        f"(\n"
        f'  nwr["amenity"~"^(hospital|clinic|doctors|pharmacy|school|college|university|police|fire_station|shelter|community_centre|townhall)$"]({s:.5f},{w:.5f},{n:.5f},{e:.5f});\n'
        f'  nwr["emergency"~"^(assembly_point|shelter)$"]({s:.5f},{w:.5f},{n:.5f},{e:.5f});\n'
        f'  nwr["social_facility"="shelter"]({s:.5f},{w:.5f},{n:.5f},{e:.5f});\n'
        f");\n"
        f"out center tags;"
    )

    last_err = None
    for endpoint in OVERPASS_ENDPOINTS:
        try:
            resp = requests.post(
                endpoint,
                data={"data": query},
                headers={"User-Agent": "LowerYamunaFloodAnalysis/2.0"},
                timeout=15,
            )
            resp.raise_for_status()
            payload = resp.json()
            facilities = []
            seen_ids = set()
            for el in payload.get("elements", []):
                eid = f"{el.get('type')}/{el.get('id')}"
                if eid in seen_ids:
                    continue
                tags = el.get("tags", {})
                cat = _match_facility_tag(tags)
                if not cat:
                    continue
                lon = el.get("lon")
                lat = el.get("lat")
                if lon is None or lat is None:
                    center = el.get("center") or {}
                    lon = center.get("lon")
                    lat = center.get("lat")
                if lon is None or lat is None:
                    continue
                seen_ids.add(eid)
                facilities.append({
                    "id": eid,
                    "category": cat,
                    "name": tags.get("name") or tags.get("name:en") or cat,
                    "lon": round(float(lon), 6),
                    "lat": round(float(lat), 6),
                })
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps(facilities, indent=2), encoding="utf-8")
            return facilities
        except Exception as exc:
            last_err = exc
            time.sleep(1.0)

    if cache_path.exists():
        return json.loads(cache_path.read_text(encoding="utf-8"))
    return [{"error": str(last_err)}]


def _match_facility_tag(tags: dict) -> str | None:
    for k, allowed in FACILITY_KEYS.items():
        val = tags.get(k)
        if val in allowed:
            return f"{k}:{val}"
    return None


def evaluate_exposure(fetch_live_osm: bool = True, refresh_osm: bool = False) -> dict:
    cache_dir = ROOT / "exposure/facilities_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    worldpop_dir = ROOT / "regional/worldpop"
    has_worldpop = worldpop_dir.exists() and any(worldpop_dir.glob("*.tif"))

    # Empirical Uttar Pradesh Gangetic plain residential built-up density benchmark (~65 people/ha of Class 50 urban/village footprint)
    # Marked explicitly as an uncalibrated proxy regardless of whether a WorldPop raster is present.
    PROXY_PEOPLE_PER_BUILTUP_HA = 65.0

    results = {
        "description": "Critical Facility and Built-up Population-Proxy Exposure across Lower Yamuna Reaches",
        "worldpop_raster_present": has_worldpop,
        "population_estimation_basis": f"ESA WorldCover Class 50 Built-up proxy ({PROXY_PEOPLE_PER_BUILTUP_HA} persons/ha; uncalibrated scenario)",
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
            top5_built_ha = float((built & top5_mask).sum() * cell_ha) if rf_arr is not None else None
            if ahp_arr is not None:
                ahp_high = (ahp_arr >= 0.6) if reach == "kalpi" else (ahp_arr >= 4)
                ahp_built_ha = float((built & ahp_high).sum() * cell_ha)
            else:
                ahp_built_ha = None
            builtup_summary = {
                "total_builtup_ha": round(float(built.sum() * cell_ha), 2),
                "sar_2023_flooded_builtup_ha": round(sar_built_ha, 2),
                "ahp_high_risk_builtup_ha": round(ahp_built_ha, 2) if ahp_built_ha is not None else None,
                "top_5km2_rf_builtup_ha": round(top5_built_ha, 2) if top5_built_ha is not None else None,
                "est_pop_in_ahp_high_risk_proxy": int(round(ahp_built_ha * PROXY_PEOPLE_PER_BUILTUP_HA)) if ahp_built_ha is not None else None,
                "est_pop_in_top_5km2_rf_proxy": int(round(top5_built_ha * PROXY_PEOPLE_PER_BUILTUP_HA)) if top5_built_ha is not None else None,
                "est_pop_in_sar_2023_proxy": int(round(sar_built_ha * PROXY_PEOPLE_PER_BUILTUP_HA)),
            }

        cpath = cache_dir / f"{reach}_facilities.json"
        if fetch_live_osm or cpath.exists():
            facs = fetch_osm_facilities(reach, cfg["bounds"], cpath, refresh=refresh_osm)
            if refresh_osm:
                time.sleep(1.0)
        else:
            facs = []

        # If a reach lacks a dedicated *-terrain-rf-prob.tif (e.g. Etawah), also check priority_5km2_<reach>.geojson blocks
        prio_path = ROOT / "exposure" / f"priority_5km2_{reach}.geojson"
        if rf_arr is None and prio_path.exists():
            prio_gj = json.loads(prio_path.read_text(encoding="utf-8"))
            for feat in prio_gj.get("features", []):
                ring = feat.get("geometry", {}).get("coordinates", [[]])[0]
                if len(ring) >= 4:
                    lons = [p[0] for p in ring]
                    lats = [p[1] for p in ring]
                    ux0, uy0 = wgs84_to_utm44n(min(lons), max(lats))
                    ux1, uy1 = wgs84_to_utm44n(max(lons), min(lats))
                    c0 = max(0, int(np.floor((ux0 - x0) / dx)))
                    c1 = min(w, int(np.ceil((ux1 - x0) / dx)))
                    r0 = max(0, int(np.floor((uy0 - y0) / dy)))
                    r1 = min(h, int(np.ceil((uy1 - y0) / dy)))
                    top5_mask[r0:r1, c0:c1] = True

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
    parser = argparse.ArgumentParser()
    parser.add_argument("--refresh", action="store_true", help="Force re-fetch OSM facilities via Overpass API")
    parser.add_argument("--offline", action="store_true", help="Use cached facilities only")
    args = parser.parse_args()
    res = evaluate_exposure(fetch_live_osm=not args.offline, refresh_osm=args.refresh)
    for reach, d in res["reaches"].items():
        bp = d["builtup_population_proxy"]
        pop_str = "Built-up land unavailable"
        if bp:
            high = bp["ahp_high_risk_builtup_ha"]
            top = bp["top_5km2_rf_builtup_ha"]
            pop_str = f"Built-up area (ha): AHP high={high}, top 5 km2={top}"
        print(
            f"{reach:10s}: facilities={d['total_osm_facilities']:3d} | SAR23={d['facilities_in_sar_2023']} | "
            f"Top5km2={d['facilities_in_top_5km2_rf']} | AHP_High={d['facilities_in_ahp_high_risk']} | {pop_str}"
        )
