"""Test connectivity between two approximate road locations under modeled water levels."""
import json
from pathlib import Path
import numpy as np
import geopandas as gpd
from osgeo import gdal
import networkx as nx
from shapely.geometry import Point

root = Path(__file__).resolve().parents[1]
regional = root / "regional"
exposure_dir = root / "exposure"
exposure_dir.mkdir(exist_ok=True)

def build_evacuation_graph():
    print("\n=======================================================")
    print("  TOPOLOGICAL EVACUATION GRAPH & SEVERANCE MODELING")
    print("=======================================================")
    
    # 1. Load DEM and Roads
    ds_dem = gdal.Open(str(regional / "kalpi-elevation.tif"))
    gt = ds_dem.GetGeoTransform()
    dem = ds_dem.GetRasterBand(1).ReadAsArray().astype(np.float32)
    nd = ds_dem.GetRasterBand(1).GetNoDataValue()
    if nd is not None:
        dem[dem == nd] = np.nan
        
    roads_gdf = gpd.read_file(regional / "kalpi_roads.shp")
    print(f"Loaded {len(roads_gdf)} road segments ({roads_gdf.length_m.sum()/1000:.2f} km)")
    
    # Hydraulic gradient coefficients (referenced to bridge 374500, 2892500)
    x_ref, y_ref = 374500.0, 2892500.0
    cx, cy = -0.000243, -0.000110
    
    def get_elev(x, y):
        c = int(np.floor((x - gt[0]) / gt[1]))
        r = int(np.floor((y - gt[3]) / gt[5]))
        if 0 <= r < dem.shape[0] and 0 <= c < dem.shape[1]:
            val = dem[r, c]
            return val if np.isfinite(val) else np.nan
        return np.nan

    # 2. Construct Graph G = (V, E)
    G = nx.MultiGraph()
    
    edge_records = []
    
    # Split ways at vertices shared by different roads, including interior junctions.
    from collections import Counter
    from shapely.geometry import LineString
    owners = Counter()
    for line in roads_gdf.geometry:
        owners.update(set(line.coords))
    segments = []
    for _, road in roads_gdf.iterrows():
        coordinates = list(road.geometry.coords)
        start = 0
        for i in range(1, len(coordinates)):
            if i == len(coordinates) - 1 or owners[coordinates[i]] > 1:
                segments.append((road, LineString(coordinates[start:i + 1])))
                start = i
    for idx, (row, geom) in enumerate(segments):
        u, v = geom.coords[0], geom.coords[-1]
        length_m = float(geom.length)
        
        # Profile elevation along the road segment (sample every 15m)
        num_pts = max(3, int(length_m / 15.0))
        sample_pts = [geom.interpolate(i / float(num_pts - 1), normalized=True) for i in range(num_pts)]
        elevs = [get_elev(p.x, p.y) for p in sample_pts]
        
        if not np.all(np.isfinite(elevs)):
            continue
        min_elev = float(np.min(elevs))
        mean_elev = float(np.mean(elevs))
        
        # Find critical gauge stage H_crit: stage where local water depth >= 0.30m
        # Local WSE = H_gauge + cx*(x - x_ref) + cy*(y - y_ref)
        # Depth = WSE - z = H_gauge + cx*(x-x_ref) + cy*(y-y_ref) - z >= 0.30
        # H_gauge >= z + 0.30 - (cx*(x-x_ref) + cy*(y-y_ref))
        crit_stages = []
        for p, z in zip(sample_pts, elevs):
            grad_offset = cx * (p.x - x_ref) + cy * (p.y - y_ref)
            h_req = z + 0.30 - grad_offset
            crit_stages.append(h_req)
            
        h_crit = float(np.min(crit_stages))
        
        G.add_edge(u, v, 
                   edge_id=idx,
                   name=row.get('name', 'Road'),
                   highway=row.get('highway', 'road'),
                   weight=length_m,
                   min_elev=round(min_elev, 2),
                   mean_elev=round(mean_elev, 2),
                   h_crit=round(h_crit, 2),
                   geometry=geom)
                   
        edge_records.append({
            "edge_id": idx,
            "name": row.get('name', 'Road'),
            "highway": row.get('highway', 'road'),
            "length_m": round(length_m, 1),
            "min_elev_m": round(min_elev, 1),
            "h_crit_gauge_m": round(h_crit, 2)
        })

    print(f"Constructed Topological Road Graph: {G.number_of_nodes()} nodes, {G.number_of_edges()} edges")

    # 3. Define Evacuation Origin & Safe Shelter Nodes
    # Origin: Tari Bulanda hamlet in active meander (approx UTM 374960, 2891400)
    origin_pt = Point(374960, 2891400)
    
    # Destination Safe Haven: Kalpi Tehsil HQ / High Bluff (approx UTM 373500, 2893500)
    shelter_pt = Point(373500, 2893500)
    
    # Find nearest nodes in graph
    nodes = list(G.nodes)
    origin_node = min(nodes, key=lambda n: (n[0]-origin_pt.x)**2 + (n[1]-origin_pt.y)**2)
    shelter_node = min(nodes, key=lambda n: (n[0]-shelter_pt.x)**2 + (n[1]-shelter_pt.y)**2)
    
    print(f"Origin Node (Tari Bulanda Hamlet) : {origin_node}")
    print(f"Safe Haven Node (Kalpi Tehsil HQ) : {shelter_node}")
    
    # Baseline Dry Shortest Path
    try:
        baseline_path = nx.shortest_path(G, origin_node, shelter_node, weight='weight')
        baseline_dist_m = nx.shortest_path_length(G, origin_node, shelter_node, weight='weight')
        print(f"Baseline Shortest Evacuation Path: {baseline_dist_m/1000:.2f} km ({len(baseline_path)} nodes)")
    except nx.NetworkXNoPath:
        baseline_path = []
        baseline_dist_m = 0.0
        print("Warning: Disconnected graph components.")

    # 4. Simulate Evacuation Routing Across Rising Flood Stages
    stages = np.arange(95.0, 111.5, 0.5)
    routing_timeline = []
    
    critical_severance_stage = None
    
    for h_stage in stages:
        # Create subgraph of passable edges (where h_stage < edge['h_crit'])
        passable_edges = [
            (u, v, d) for u, v, d in G.edges(data=True) if h_stage < d['h_crit']
        ]
        
        G_sub = nx.MultiGraph()
        for u, v, d in passable_edges:
            G_sub.add_edge(u, v, weight=d['weight'])
            
        is_connected = False
        evac_dist_m = float('inf')
        detour_pct = float('inf')
        
        if G_sub.has_node(origin_node) and G_sub.has_node(shelter_node):
            try:
                evac_dist_m = nx.shortest_path_length(G_sub, origin_node, shelter_node, weight='weight')
                is_connected = True
                detour_pct = ((evac_dist_m - baseline_dist_m) / baseline_dist_m) * 100.0 if baseline_dist_m > 0 else 0.0
            except nx.NetworkXNoPath:
                is_connected = False
                
        if baseline_dist_m > 0 and not is_connected and critical_severance_stage is None:
            critical_severance_stage = round(float(h_stage), 2)
            
        routing_timeline.append({
            "gauge_stage_m": round(float(h_stage), 1),
            "passable_edges": len(passable_edges),
            "failed_edges": len(G.edges) - len(passable_edges),
            "is_reachable": is_connected,
            "evacuation_distance_m": round(evac_dist_m, 1) if is_connected else None,
            "detour_penalty_pct": round(detour_pct, 1) if is_connected else None
        })

    # A failure at the first sampled stage only gives an upper bound.
    first_blocked = critical_severance_stage
    if first_blocked == stages[0]:
        critical_severance_stage = None

    # Save structured JSON
    out_json = exposure_dir / "network_evacuation_severance.json"
    with open(out_json, "w") as f:
        json.dump({
            "reach": "Kalpi Lower Yamuna",
            "total_nodes": G.number_of_nodes(),
            "total_edges": G.number_of_edges(),
            "origin_settlement": "Tari Bulanda Hamlet",
            "destination_shelter": "Kalpi Tehsil Emergency Hub",
            "baseline_evac_distance_km": round(baseline_dist_m / 1000.0, 2) if baseline_dist_m > 0 else None,
            "critical_severance_stage_m": critical_severance_stage,
            "first_blocked_test_stage_m": first_blocked,
            "origin_snap_distance_m": origin_pt.distance(Point(origin_node)),
            "destination_snap_distance_m": shelter_pt.distance(Point(shelter_node)),
            "edges": edge_records,
            "evacuation_simulation": routing_timeline
        }, f, indent=2)
    print(f"Saved Network Evacuation JSON -> {out_json.name}")



if __name__ == "__main__":
    build_evacuation_graph()
