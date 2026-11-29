from pathlib import Path
from osgeo import gdal
import numpy as np
gdal.UseExceptions()
folder=Path("reaches/etawah")
grid=gdal.Open(str(folder/"etawah-elevation.tif"))
x,dx,_,y,_,dy=grid.GetGeoTransform()
for name in ("flow","wetness"):
    path=folder/f"etawah-{name}.tif"
    ds=gdal.Warp(str(path),str(folder/f"{name}.tif"),
                 dstSRS=grid.GetProjection(),outputBounds=(x,y+grid.RasterYSize*dy,x+grid.RasterXSize*dx,y),
                 width=grid.RasterXSize,height=grid.RasterYSize,dstNodata=-9999)
    assert ds.GetGeoTransform()==grid.GetGeoTransform() and ds.GetSpatialRef().IsSame(grid.GetSpatialRef())
    arr=ds.ReadAsArray()
    assert np.isfinite(arr).all() and (arr!=-9999).all()
    print(name, int((arr<0).sum()),arr.min(),arr.max())
