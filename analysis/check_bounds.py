import geopandas as gpd
gdf_a = gpd.read_file('pilot-data/agra_sar_flood_polygons.shp')
print("Agra flood bounds:", gdf_a.total_bounds)
for idx, r in gdf_a.head(3).iterrows():
    c = r.geometry.centroid
    print(f"Agra Polygon {idx+1}: Area={r.Area_ha:.2f}ha, Centroid=({c.x:.1f}, {c.y:.1f})")
