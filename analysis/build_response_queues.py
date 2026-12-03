"""Build archived inspection queues for named places across the six study reaches."""
import json
import re
from collections import Counter

import numpy as np
from shapely.geometry import LineString, box, shape
from shapely.ops import transform, unary_union

if __package__:
    from .build_kalpi_response import POPULATION_SOURCE, RADIUS_M, ROOT, build_response, build_sites
    from .geo_io import read_geotiff, wgs84_to_utm44n
else:
    from build_kalpi_response import POPULATION_SOURCE, RADIUS_M, ROOT, build_response, build_sites
    from geo_io import read_geotiff, wgs84_to_utm44n


OUTPUT = ROOT / "frontend/public/data/response"
WINDOWS = {
    "agra": (78.005, 27.090, 78.165, 27.300),
    "bateshwar": (78.50, 26.87, 78.65, 27.01),
    "etawah": (78.91, 26.68, 79.06, 26.82),
    "auraiya": (79.41, 26.36, 79.56, 26.50),
    "kalpi": (79.69, 26.09, 79.81, 26.17),
    "hamirpur": (80.08, 25.89, 80.23, 26.03),
}
EVENT_LABELS = {"2022": "August 2022", "2023": "July 2023", "2024": "July 2024"}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def event_masks(reach, regional):
    folder = {"agra": ROOT / "pilot-data", "kalpi": regional}.get(reach, ROOT / "reaches" / reach)
    masks = [folder / f"{reach}-possible-new-water.tif",
             *sorted(folder.glob(f"event-*/{reach}-possible-new-water.tif"))]
    for mask in masks:
        dates = sorted(p.name.split("-")[1] for p in mask.parent.glob(f"{reach}-*-radar-db.tif"))
        if len(dates) != 2 or not all(re.fullmatch(r"\d{8}", date) for date in dates):
            raise ValueError(f"Expected exact radar dates for {mask}")
        yield dates[-1][:4], dates, read_geotiff(mask, as_float=False)


def build_access_network(roads):
    """Split mapped road lines at shared vertices and preserve the actual road shapes."""
    lines = []
    for road in roads:
        geometry = shape(road["geometry"])
        parts = list(geometry.geoms) if geometry.geom_type == "MultiLineString" else [geometry]
        for part in parts:
            if part.geom_type == "LineString" and part.length:
                lines.append((part, road.get("properties", {})))
    owners = Counter(node for line, _ in lines for node in set(line.coords))
    nodes = {}
    edges = []
    projections = []
    for line, props in lines:
        coords = list(line.coords)
        start = 0
        for end in range(1, len(coords)):
            if end != len(coords) - 1 and owners[coords[end]] < 2:
                continue
            section = coords[start:end+1]
            start = end
            projected = transform(wgs84_to_utm44n, LineString(section))
            if not projected.length:
                continue
            a = nodes.setdefault(section[0], len(nodes))
            b = nodes.setdefault(section[-1], len(nodes))
            edges.append({"a": a, "b": b, "metres": round(projected.length, 1),
                          "name": props.get("name") or props.get("ref") or "Unnamed mapped road",
                          "coords": [[lat, lon] for lon, lat in section]})
            projections.append(projected)
    return {"nodes": [[lat, lon] for lon, lat in nodes], "edges": edges}, projections


def detected_road_edges(radar, roads):
    x, dx, _, y, _, dy = radar["geotransform"]
    flooded = unary_union([
        box(x + col*dx, y + (row+1)*dy, x + (col+1)*dx, y + row*dy)
        for row, col in zip(*np.where(radar["array"] == 1))
    ])
    return [i for i, road in enumerate(roads) if road.intersection(flooded).length > 0]


def build_queues():
    regional = ROOT / "regional"
    gazetteer = read_json(regional / "response-geonames-places.json")
    kalpi = build_response()
    for reach, window in WINDOWS.items():
        places = gazetteer["reaches"][reach]
        points = [(f"geonames-{p['id']}", p["name"], "Named settlement point",
                   *wgs84_to_utm44n(p["lon"], p["lat"])) for p in places]
        events = list(event_masks(reach, regional))
        history = {EVENT_LABELS[year]: raster for year, _, raster in sorted(events)}
        raster_path = regional / f"{reach}-worldpop-2023.tif"
        population = read_geotiff(raster_path) if raster_path.is_file() else None
        road_path = {"agra": ROOT / "pilot-data/agra_roads.geojson", "kalpi": regional / "kalpi_roads.geojson"}.get(
            reach, ROOT / "reaches" / reach / "response-roads.geojson")
        roads = read_json(road_path)["features"] if road_path.is_file() else None
        network, projected_roads = build_access_network(roads or [])
        facilities = read_json(ROOT / "exposure/facilities_cache" / f"{reach}_facilities.json")
        for year, dates, radar in events:
            sites = [site for site in build_sites(points, radar, history, roads, population, window)
                     if site["observed_cells"]]
            # Collapse near-duplicate names in the gazetteer without merging separate places.
            unique = {}
            for site in sites:
                key = (site["name"].casefold(), *[round(value, 3) for value in site["center"]])
                unique.setdefault(key, site)
            sites = list(unique.values())
            if reach == "kalpi" and year == "2023":
                sites.extend(kalpi["sites"])
            for site in sites:
                east, north = wgs84_to_utm44n(*site["center"][::-1])
                nearby = []
                for entry in facilities:
                    if "lon" not in entry or "lat" not in entry:
                        continue
                    x, y = wgs84_to_utm44n(entry["lon"], entry["lat"])
                    if (x - east)**2 + (y - north)**2 <= RADIUS_M**2:
                        nearby.append({"name": entry["name"], "category": entry["category"]})
                site["nearby_facilities"] = sorted(nearby, key=lambda entry: (entry["category"], entry["name"]))
            sites.sort(key=lambda site: (
                not site["radar_cells"],
                -(site["residents_exposed"] or 0),
                -site["radar_cells"],
                site["name"],
                site["id"],
            ))
            if not sites:
                raise ValueError(f"No observed inspection sites for {reach} {year}")
            yield {
                "reach": reach, "event": year, "radius_m": RADIUS_M,
                "episode": EVENT_LABELS[year],
                "before_date": f"{dates[0][:4]}-{dates[0][4:6]}-{dates[0][6:]}",
                "during_date": f"{dates[1][:4]}-{dates[1][4:6]}-{dates[1][6:]}", "sites": sites,
                "routing": kalpi["routing"] if (reach, year) == ("kalpi", "2023") else None,
                "access_network": {**network, "radar_overlap": detected_road_edges(radar, projected_roads)},
                "population_source": {"year": 2023, "label": "WorldPop Global2 · R2025A · 100 m",
                                      "url": POPULATION_SOURCE} if population else None,
                "place_source": "https://www.geonames.org/",
            }


if __name__ == "__main__":
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for queue in build_queues():
        filename = OUTPUT / f"{queue['reach']}-{queue['event']}.json"
        filename.write_text(json.dumps(queue, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
        print(f"{filename.name}: {len(queue['sites'])} sites")
