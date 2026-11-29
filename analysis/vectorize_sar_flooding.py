"""Polygonize connected cells and export each contiguous patch meeting the area cutoff."""
import json
from pathlib import Path
import geopandas as gpd
from osgeo import gdal, ogr
from shapely import from_wkb

gdal.UseExceptions()
root=Path(__file__).resolve().parents[1]

def polygonize(source, output, cutoff, minimum_ha, identifier):
    ds=gdal.Open(str(source))
    band=ds.GetRasterBand(1)
    values=band.ReadAsArray()
    mask=(values >= cutoff) & (values != band.GetNoDataValue())
    pixels=gdal.GetDriverByName('MEM').Create('', ds.RasterXSize, ds.RasterYSize,1,gdal.GDT_Byte)
    pixels.SetGeoTransform(ds.GetGeoTransform())
    pixels.SetProjection(ds.GetProjection())
    pixels.GetRasterBand(1).WriteArray(mask)
    vector=ogr.GetDriverByName('Memory').CreateDataSource('')
    layer=vector.CreateLayer('patch',ds.GetSpatialRef(),ogr.wkbPolygon)
    gdal.Polygonize(pixels.GetRasterBand(1),pixels.GetRasterBand(1),layer,-1,[])
    patches=[from_wkb(bytes(f.GetGeometryRef().ExportToWkb())) for f in layer]
    patches=sorted((p for p in patches if p.area >= minimum_ha*10000),key=lambda p:-p.area)
    frame=gpd.GeoDataFrame({identifier:range(1,len(patches)+1),'Area_ha':[p.area/10000 for p in patches],
                            'Perim_m':[p.length for p in patches]},geometry=patches,crs=ds.GetProjection())
    frame.to_file(output.with_suffix('.shp'),driver='ESRI Shapefile',index=False)
    frame.to_crs(4326).to_file(output.with_suffix('.geojson'),driver='GeoJSON',index=False)
    assert len(gpd.read_file(output.with_suffix('.shp')))==len(patches)

for name,folder in [('kalpi','regional'),('agra','pilot-data')]:
    base=root/folder
    polygonize(base/f'{name}-possible-new-water.tif',base/f'{name}_sar_flood_polygons',1,.18,'Polygon_ID')

# Vectorize August 2022 Event Footprint
base_2022 = root / 'regional' / 'event-2022'
if (base_2022 / 'kalpi-possible-new-water.tif').exists():
    polygonize(base_2022 / 'kalpi-possible-new-water.tif', base_2022 / 'kalpi_2022_sar_flood_polygons', 1, .18, 'Polygon_ID')

base=root/'regional'
threshold=json.loads((base/'advanced_ml_benchmark_results.json').read_text())['optimal_decision_threshold']
polygonize(base/'kalpi-random-forest-prob.tif',base/'kalpi_rf_high_risk_zones',threshold,.5,'Zone_ID')
