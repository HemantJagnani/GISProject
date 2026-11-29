"""Check Sentinel-2 scene classifications at radar detections and discover Agra radar passes."""
import json
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from xml.etree import ElementTree

import numpy as np
import requests
from osgeo import gdal, osr
from shapely.geometry import Polygon, shape

ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / "pilot-data"
REGIONAL = ROOT / "regional"


def get_json(url, params):
    response = requests.get(url, params=params, timeout=60)
    response.raise_for_status()
    return response.json()


def orbit_from_manifest():
    scene, = PILOT.glob("S1A*_20240713T*.zip")
    with ZipFile(scene) as archive:
        manifest, = (name for name in archive.namelist() if name.endswith("/manifest.safe"))
        root = ElementTree.fromstring(archive.read(manifest))
    return int(root.find(".//{*}relativeOrbitNumber[@type='start']").text)


def main():
    gdal.UseExceptions()
    grid = gdal.Open(str(PILOT / "event-2024/agra-possible-new-water.tif"))
    mask = grid.ReadAsArray()
    x, dx, _, y, _, dy = grid.GetGeoTransform()
    bounds = (x, y + dy * grid.RasterYSize, x + dx * grid.RasterXSize, y)
    west, south, east, north = bounds
    wgs = osr.SpatialReference()
    wgs.ImportFromEPSG(4326)
    wgs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    tx = osr.CoordinateTransformation(grid.GetSpatialRef(), wgs)
    footprint = Polygon([tx.TransformPoint(a,b)[:2] for a,b in
                         [(west,south),(east,south),(east,north),(west,north)]])
    orbit = orbit_from_manifest()
    catalog = get_json("https://api.daac.asf.alaska.edu/services/search/param", {
        "intersectsWith":footprint.wkt, "relativeOrbit":orbit, "platform":"Sentinel-1A",
        "processingLevel":"GRD_HD", "start":"2024-07-24", "end":"2024-09-12", "output":"geojson"})
    candidates = [dict(scene=p["fileName"], url=p["url"], relative_orbit=int(p["pathNumber"]),
                       start=p["startTime"], gauge_status="pending")
                  for feature in catalog["features"] for p in [feature["properties"]]
                  if shape(feature["geometry"]).covers(footprint) and p["flightDirection"].upper()=="DESCENDING"]
    scenes = []
    layers = []
    with TemporaryDirectory() as tmp:
        for date, span in [("2024-07-01","2024-06-28/2024-07-04"),("2024-07-13","2024-07-10/2024-07-16")]:
            start,end=span.split("/")
            features=get_json("https://earth-search.aws.element84.com/v1/search", {
                "collections":"sentinel-2-l2a","bbox":",".join(map(str,footprint.bounds)),
                "datetime":start+"T00:00:00Z/"+end+"T23:59:59Z","limit":100})["features"]
            radar=datetime.fromisoformat(date+"T00:44:51+00:00")
            options=[f for f in features if shape(f["geometry"]).covers(footprint)]
            if not options:
                layers.append(np.zeros_like(mask))
                continue
            def priority(f):
                delta=datetime.fromisoformat(f["properties"]["datetime"].replace("Z","+00:00"))-radar
                return abs(delta.total_seconds()),f["properties"]["eo:cloud_cover"]
            item=min(options,key=priority)
            url=item["assets"]["scl"]["href"]
            response=requests.get(url,timeout=90)
            response.raise_for_status()
            path=Path(tmp)/(date+".tif")
            path.write_bytes(response.content)
            aligned=gdal.Warp("",str(path),format="MEM",dstSRS=grid.GetProjection(),outputBounds=bounds,
                              width=grid.RasterXSize,height=grid.RasterYSize,resampleAlg="near",dstNodata=0)
            layers.append(aligned.ReadAsArray())
            scenes.append(dict(id=item["id"],radar_date=date,tile_cloud_percent=item["properties"]["eo:cloud_cover"],scl_url=url))
    before,after=layers
    positive=mask==1
    clear=positive & np.isin(before,[4,5,6]) & np.isin(after,[4,5,6])
    result=dict(sentinel2_optical_scenes_agra_july2024=scenes,
                optical_comparison=dict(radar_positive=int(positive.sum()),clear_both=int(clear.sum()),
                    optical_new_water=int((clear & (before!=6) & (after==6)).sum()),
                    water_on_later_image=int((positive & (after==6)).sum())),
                sentinel1_candidates=dict(relative_orbit=orbit,catalog_matches=candidates))
    target=REGIONAL/"optical_corroboration_and_candidate_events.json"
    pending=target.with_suffix(".pending.json")
    pending.write_text(json.dumps(result,indent=2))
    pending.replace(target)
    print(result["optical_comparison"],len(candidates),"catalog matches")


if __name__=="__main__":
    main()
