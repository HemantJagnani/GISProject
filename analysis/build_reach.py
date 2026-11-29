"""Build the configured study window from existing Sentinel-1 archives."""
import argparse
import json
from pathlib import Path
from xml.etree import ElementTree as ET
from math import floor

import numpy as np
import requests
from osgeo import gdal
from shapely.geometry import box, shape, Point
from prepare_radar import process_pair, root


def build(config):
    c = json.loads(config.read_text())
    folder = config.parent
    area = box(*c["bounds"])
    assert area.contains(Point(*c["station_lon_lat"]))
    scenes = root / c["scene_directory"]
    records = []
    for day in c["dates"]:
        scene, = scenes.glob(f"S1A*_{day}T*.zip")
        response = requests.get("https://api.daac.asf.alaska.edu/services/search/param",
                                params={"platform":"Sentinel-1A","processingLevel":"GRD_HD","intersectsWith":area.wkt,"start":day[:4]+"-"+day[4:6]+"-"+day[6:]+"T00:00:00Z","end":day[:4]+"-"+day[4:6]+"-"+day[6:]+"T23:59:59Z","output":"geojson"},timeout=60)
        response.raise_for_status()
        feature, = (f for f in response.json()["features"] if f["properties"]["fileName"] == scene.name)
        assert feature["properties"]["fileName"] == scene.name and shape(feature["geometry"]).covers(area)
        records.append(feature["properties"])
    assert records[0]["pathNumber"] == records[1]["pathNumber"]
    west,south,east,north = area.buffer(.05).bounds
    tiles = []
    for lon in range(floor(west),floor(east)+1):
        for lat in range(floor(south),floor(north)+1):
            tile=f"Copernicus_DSM_COG_10_N{lat:02}_00_E{lon:03}_00_DEM"
            local=root/"regional"/(tile+".tif")
            if not local.exists():
                local=folder/(tile+".tif")
            if not local.exists():
                r=requests.get(f"https://copernicus-dem-30m.s3.amazonaws.com/{tile}/{tile}.tif",timeout=120)
                r.raise_for_status()
                pending=local.with_suffix(".pending.tif")
                pending.write_bytes(r.content)
                tile_ds = gdal.Open(str(pending))
                tile_ds.GetRasterBand(1).Checksum()
                tile_ds = None
                pending.replace(local)
            tiles.append(str(local))
    name=c["name"]
    dem=folder/"terrain-source.tif"
    gdal.Warp(str(dem),tiles,outputBounds=(west,south,east,north),dstNodata=-32767)
    grid=folder/(name+"-elevation.tif")
    gdal.Warp(str(grid),str(dem),dstSRS=f"EPSG:{c['epsg']}",outputBounds=c["bounds"],
              outputBoundsSRS="EPSG:4326",xRes=30,yRes=30,resampleAlg="bilinear",dstNodata=-9999)
    graph=ET.parse(scenes/c["reference_graph"])
    graph.find(".//geoRegion").text=area.buffer(.03).envelope.wkt
    graph.find(".//mapProjection").text=f"EPSG:{c['epsg']}"
    graph.write(folder/(name+"-radar.xml"))
    process_pair(name,folder,name+"-",c["dates"],folder,scene_folder=scenes,dem_path=dem)
    ds=gdal.Open(str(grid))
    assert np.all(ds.ReadAsArray()!=-9999)
    before,after=[gdal.Open(str(folder/f"{name}-{day}-radar-db.tif")).ReadAsArray() for day in c["dates"]]
    valid=(before!=-9999)&(after!=-9999)
    labels=gdal.Open(str(folder/f"{name}-possible-new-water.tif"))
    assert ds.GetGeoTransform()==labels.GetGeoTransform() and ds.GetSpatialRef().IsSame(labels.GetSpatialRef())
    assert np.array_equal(labels.ReadAsArray(), np.where(valid,(before>=-17)&(after<-17)&(after<before-3),255))
    result=dict(scenes=[p["fileName"] for p in records],orbit=records[0]["pathNumber"],
                analysis_window=c["bounds"],valid_cells=int(valid.sum()),missing_cells=int((~valid).sum()),
                possible_new_water_cells=int((labels.ReadAsArray()==1).sum()),cell_area_m2=900)
    (folder/"radar-summary.json").write_text(json.dumps(result,indent=2))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config",type=Path)
    build(parser.parse_args().config)
