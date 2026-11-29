import geopandas as gpd
from pathlib import Path

root = Path(__file__).resolve().parents[1]
regional = root / "regional"

roads = gpd.read_file(regional / "kalpi_roads.shp")
hazard = gpd.read_file(regional / "kalpi_rf_high_risk_zones.shp")

inter = roads.intersects(hazard.union_all())
exposed = roads[inter].copy()
exposed.to_file(regional / "kalpi_rf_exposed_roads.shp", driver="ESRI Shapefile")
exposed.to_crs(4326).to_file(regional / "kalpi_rf_exposed_roads.geojson", driver="GeoJSON")
print(f"Exported {len(exposed)} exposed roads to kalpi_rf_exposed_roads.geojson ({exposed.length_m.sum():.1f}m)")
