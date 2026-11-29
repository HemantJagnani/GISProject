"""
Fetch real authoritative OpenStreetMap roads for Kalpi and Agra study extents.
Extracts LineStrings from OSM ways, projects to EPSG:32644 (UTM 44N),
clips to study area, and computes real intersections with SAR flood polygons.
"""
import os
import json
import time
import urllib.request
import urllib.parse
from pathlib import Path
import geopandas as gpd
from shapely.geometry import LineString, MultiLineString, box
from osgeo import gdal, osr

root = Path(__file__).resolve().parents[1]
regional = root / "regional"
pilot = root / "pilot-data"
exposure_dir = root / "exposure"
exposure_dir.mkdir(exist_ok=True)

def get_raster_wgs_bounds_and_proj(tif_path):
    ds = gdal.Open(str(tif_path))
    gt = ds.GetGeoTransform()
    w, h = ds.RasterXSize, ds.RasterYSize
    proj = ds.GetProjection()
    
    srs = osr.SpatialReference()
    srs.ImportFromWkt(proj)
    wgs84 = osr.SpatialReference()
    wgs84.ImportFromEPSG(4326)
    wgs84.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    tx = osr.CoordinateTransformation(srs, wgs84)
    
    corners = [
        tx.TransformPoint(float(gt[0]), float(gt[3])),
        tx.TransformPoint(float(gt[0] + w * gt[1]), float(gt[3])),
        tx.TransformPoint(float(gt[0]), float(gt[3] + h * gt[5])),
        tx.TransformPoint(float(gt[0] + w * gt[1]), float(gt[3] + h * gt[5]))
    ]
    lats = [c[1] for c in corners]
    lons = [c[0] for c in corners]
    s, w_bound, n, e_bound = min(lats), min(lons), max(lats), max(lons)
    
    # Raster bbox in native coords
    native_box = box(
        min(gt[0], gt[0] + w * gt[1]),
        min(gt[3], gt[3] + h * gt[5]),
        max(gt[0], gt[0] + w * gt[1]),
        max(gt[3], gt[3] + h * gt[5])
    )
    return (s, w_bound, n, e_bound), proj, native_box

def query_overpass(bbox_swn_e, highway_types="motorway|trunk|primary|secondary|tertiary"):
    s, w, n, e = bbox_swn_e
    query = f"""[out:json][timeout:30];
(
  way["highway"~"{highway_types}"]({s:.5f},{w:.5f},{n:.5f},{e:.5f});
);
out body;
>;
out skel qt;"""
    
    endpoints = [
        "https://overpass.kumi.systems/api/interpreter",
        "https://overpass-api.de/api/interpreter",
        "https://lz4.overpass-api.de/api/interpreter"
    ]
    
    for endpoint in endpoints:
        try:
            print(f"Querying Overpass API at {endpoint}...")
            req = urllib.request.Request(
                endpoint,
                data=urllib.parse.urlencode({"data": query}).encode("utf-8"),
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) GISResearch/2.0"}
            )
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                elems = data.get("elements", [])
                print(f"Successfully retrieved {len(elems)} elements.")
                if len(elems) > 0:
                    return data
        except Exception as ex:
            print(f"Failed querying {endpoint}: {ex}")
            time.sleep(1)
            
    return None

def parse_osm_to_gdf(osm_data, native_proj, native_bbox):
    nodes = {}
    ways = []
    
    for el in osm_data.get("elements", []):
        if el.get("type") == "node":
            nodes[el["id"]] = (el["lon"], el["lat"])
            
    for el in osm_data.get("elements", []):
        if el.get("type") == "way" and "nodes" in el and "tags" in el:
            way_nodes = [nodes[nid] for nid in el["nodes"] if nid in nodes]
            if len(way_nodes) >= 2:
                geom = LineString(way_nodes)
                tags = el.get("tags", {})
                ways.append({
                    "osm_id": el["id"],
                    "name": tags.get("name", tags.get("ref", f"Unnamed {tags.get('highway', 'road')}")),
                    "highway": tags.get("highway", "unclassified"),
                    "surface": tags.get("surface", "unknown"),
                    "geometry": geom
                })
                
    if not ways:
        print("Warning: No ways parsed from OSM response.")
        return None
        
    gdf = gpd.GeoDataFrame(ways, crs="EPSG:4326")
    gdf_proj = gdf.to_crs(native_proj)
    
    # Clip to native bounding box of study extent
    gdf_clipped = gpd.clip(gdf_proj, native_bbox)
    gdf_clipped = gdf_clipped[~gdf_clipped.is_empty & gdf_clipped.geometry.notnull()].copy()
    
    # Filter geometry types to LineStrings
    clean_geoms = []
    clean_rows = []
    for idx, row in gdf_clipped.iterrows():
        g = row.geometry
        if isinstance(g, LineString):
            clean_rows.append(row)
        elif isinstance(g, MultiLineString):
            for part in g.geoms:
                r = row.copy()
                r.geometry = part
                clean_rows.append(r)
                
    result_gdf = gpd.GeoDataFrame(clean_rows, crs=native_proj)
    result_gdf["length_m"] = result_gdf.geometry.length
    # Filter out tiny slivers < 5 meters
    result_gdf = result_gdf[result_gdf["length_m"] > 5.0].reset_index(drop=True)
    return result_gdf

def fetch_and_build_roads(region_name, tif_path, shp_out, geojson_out, hw_filter="motorway|trunk|primary|secondary|tertiary"):
    print(f"\n--- Processing {region_name} Roads ---")
    wgs_bbox, proj, native_bbox = get_raster_wgs_bounds_and_proj(tif_path)
    print(f"{region_name} WGS84 Extent: S={wgs_bbox[0]:.4f}, W={wgs_bbox[1]:.4f}, N={wgs_bbox[2]:.4f}, E={wgs_bbox[3]:.4f}")
    
    osm_data = query_overpass(wgs_bbox, highway_types=hw_filter)
    if osm_data:
        roads_gdf = parse_osm_to_gdf(osm_data, proj, native_bbox)
    else:
        roads_gdf = None
        
    if roads_gdf is None or len(roads_gdf) == 0:
        print(f"Falling back to existing {shp_out} or synthetic fallback.")
        if Path(shp_out).exists():
            roads_gdf = gpd.read_file(shp_out)
        else:
            raise RuntimeError(f"Could not fetch or locate roads for {region_name}")
            
    print(f"Total road features for {region_name}: {len(roads_gdf)}")
    print(f"Total road network length: {roads_gdf.length_m.sum() / 1000.0:.2f} km")
    
    # Ensure columns fit shapefile 10-char limit
    save_gdf = roads_gdf.copy()
    if "osm_id" in save_gdf.columns:
        save_gdf["osm_id"] = save_gdf["osm_id"].astype(str).str[:10]
        
    save_gdf.to_file(shp_out, driver="ESRI Shapefile")
    roads_gdf.to_crs("EPSG:4326").to_file(geojson_out, driver="GeoJSON")
    print(f"Saved {shp_out} and {geojson_out}")
    return roads_gdf

def intersect_with_sar(roads_gdf, flood_shp, sub_shp_out, sub_geojson_out, region_name, event_name):
    print(f"\nComputing Real SAR Inundation Intersections for {region_name} ({event_name})...")
    if not Path(flood_shp).exists():
        print(f"Flood shapefile {flood_shp} not found!")
        return None
        
    floods = gpd.read_file(flood_shp)
    if len(floods) == 0:
        print(f"Flood shapefile {flood_shp} is empty.")
        return None
        
    if floods.crs != roads_gdf.crs:
        floods = floods.to_crs(roads_gdf.crs)
        
    # Unify flood geometry
    flood_union = floods.unary_union
    
    submerged_rows = []
    for idx, row in roads_gdf.iterrows():
        if row.geometry.intersects(flood_union):
            inter = row.geometry.intersection(flood_union)
            if not inter.is_empty:
                if isinstance(inter, LineString):
                    r = row.copy()
                    r.geometry = inter
                    r["sub_len_m"] = inter.length
                    submerged_rows.append(r)
                elif isinstance(inter, MultiLineString):
                    for part in inter.geoms:
                        r = row.copy()
                        r.geometry = part
                        r["sub_len_m"] = part.length
                        submerged_rows.append(r)
                        
    if submerged_rows:
        sub_gdf = gpd.GeoDataFrame(submerged_rows, crs=roads_gdf.crs)
        sub_gdf["sub_len_m"] = sub_gdf.geometry.length
        sub_gdf = sub_gdf[sub_gdf["sub_len_m"] > 2.0].reset_index(drop=True)
    else:
        sub_gdf = gpd.GeoDataFrame(columns=list(roads_gdf.columns) + ["sub_len_m"], crs=roads_gdf.crs)
        
    total_sub_m = sub_gdf["sub_len_m"].sum() if len(sub_gdf) > 0 else 0.0
    print(f"-> {len(sub_gdf)} submerged road segments found. Total cut-off length: {total_sub_m:.1f} meters ({total_sub_m/1000.0:.2f} km)")
    
    # Save outputs
    sub_save = sub_gdf.copy()
    if "osm_id" in sub_save.columns:
        sub_save["osm_id"] = sub_save["osm_id"].astype(str).str[:10]
        
    sub_save.to_file(sub_shp_out, driver="ESRI Shapefile")
    sub_gdf.to_crs("EPSG:4326").to_file(sub_geojson_out, driver="GeoJSON")
    return sub_gdf

def main():
    # 1. Kalpi
    kalpi_roads = fetch_and_build_roads(
        "Kalpi",
        regional / "kalpi-elevation.tif",
        regional / "kalpi_roads.shp",
        regional / "kalpi_roads.geojson",
        hw_filter="motorway|trunk|primary|secondary|tertiary|unclassified|residential"
    )
    
    # Kalpi 2023 SAR Intersect
    kalpi_sub_23 = intersect_with_sar(
        kalpi_roads,
        regional / "kalpi_sar_flood_polygons.shp",
        regional / "kalpi_sar_submerged_roads.shp",
        regional / "kalpi_sar_submerged_roads.geojson",
        "Kalpi", "July 2023"
    )
    
    # Kalpi 2022 SAR Intersect
    kalpi_sub_22 = intersect_with_sar(
        kalpi_roads,
        regional / "event-2022" / "kalpi_2022_sar_flood_polygons.shp",
        regional / "event-2022" / "kalpi_2022_submerged_roads.shp",
        regional / "event-2022" / "kalpi_2022_submerged_roads.geojson",
        "Kalpi", "August 2022"
    )
    
    # 2. Agra
    agra_roads = fetch_and_build_roads(
        "Agra",
        pilot / "agra-pilot-elevation.tif",
        pilot / "agra_roads.shp",
        pilot / "agra_roads.geojson"
    )
    
    # Agra 2023 SAR Intersect
    agra_sub_23 = intersect_with_sar(
        agra_roads,
        pilot / "agra_sar_flood_polygons.shp",
        pilot / "agra_sar_submerged_roads.shp",
        pilot / "agra_sar_submerged_roads.geojson",
        "Agra", "July 2023"
    )
    
    # Compute breakdown by highway classification
    def get_by_class(roads, sub):
        classes = sorted(roads['highway'].unique())
        by_c = {}
        for c in classes:
            tot = roads[roads['highway'] == c].length_m.sum() / 1000.0
            if sub is not None and len(sub) > 0 and 'highway' in sub.columns and len(sub[sub['highway'] == c]) > 0:
                sub_km = sub[sub['highway'] == c]['sub_len_m'].sum() / 1000.0
            else:
                sub_km = 0.0
            by_c[c] = {
                "total_km": round(float(tot), 3),
                "sar_submerged_km": round(float(sub_km), 3)
            }
        return by_c

    kalpi_by_class = get_by_class(kalpi_roads, kalpi_sub_23)
    agra_by_class = get_by_class(agra_roads, agra_sub_23)

    # Structured JSON report
    report = {
        "kalpi": {
            "total_network_km": round(float(kalpi_roads.length_m.sum() / 1000.0), 2),
            "total_segments": len(kalpi_roads),
            "july_2023_submerged_m": round(float(kalpi_sub_23["sub_len_m"].sum()) if kalpi_sub_23 is not None and len(kalpi_sub_23) > 0 else 0.0, 1),
            "july_2023_submerged_segments": len(kalpi_sub_23) if kalpi_sub_23 is not None else 0,
            "august_2022_submerged_m": round(float(kalpi_sub_22["sub_len_m"].sum()) if kalpi_sub_22 is not None and len(kalpi_sub_22) > 0 else 0.0, 1),
            "august_2022_submerged_segments": len(kalpi_sub_22) if kalpi_sub_22 is not None else 0,
            "by_highway_classification": kalpi_by_class
        },
        "agra": {
            "total_network_km": round(float(agra_roads.length_m.sum() / 1000.0), 2),
            "total_segments": len(agra_roads),
            "july_2023_submerged_m": round(float(agra_sub_23["sub_len_m"].sum()) if agra_sub_23 is not None and len(agra_sub_23) > 0 else 0.0, 1),
            "july_2023_submerged_segments": len(agra_sub_23) if agra_sub_23 is not None else 0,
            "by_highway_classification": agra_by_class
        }
    }
    
    with open(exposure_dir / "road_infrastructure_exposure_results.json", "w") as f:
        json.dump(report, f, indent=2)
        
    print("\nSaved exposure/road_infrastructure_exposure_results.json:")
    print(json.dumps(report, indent=2))

if __name__ == "__main__":
    main()
