"""Measure surveyed road centreline overlap with radar candidate-water polygons."""
import argparse
from pathlib import Path
import geopandas as gpd

def intersect_roads(roads, patches, projected_crs):
    if roads.crs is None or patches.crs is None:
        raise ValueError("Roads and water polygons must each declare their CRS")
    roads=roads.to_crs(projected_crs)
    if not roads.crs.is_projected or roads.crs.axis_info[0].unit_name.lower() not in ("metre","meter"):
        raise ValueError("Choose a projected CRS with metre units")
    if not roads.geom_type.isin(["LineString","MultiLineString"]).all():
        raise ValueError("Expected road centreline geometries")
    water=patches.to_crs(projected_crs).geometry.union_all()
    result=roads.copy()
    result.geometry=roads.geometry.intersection(water)
    result['overlap_m']=result.length
    return result[result.overlap_m>0].copy()

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for arg in ('roads','water','output'):
        parser.add_argument(arg,type=Path)
    parser.add_argument('--crs',default='EPSG:32644')
    args=parser.parse_args()
    intersect_roads(gpd.read_file(args.roads),gpd.read_file(args.water),args.crs).to_file(args.output,index=False)
