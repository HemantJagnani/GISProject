from pathlib import Path
import numpy as np
from osgeo import gdal
gdal.UseExceptions()
for folder,prefix,reach in [('pilot-data','agra-pilot-','agra'),('regional','kalpi-','kalpi')]:
    root=Path(folder)
    ref=gdal.Open(str(root/(prefix+'elevation.tif')))
    files=[root/(prefix+k+'.tif') for k in ('slope-degrees','wetness','flow','river-distance-metres')]
    files += [Path('regional')/(reach+'-'+k+'.tif') for k in ('landcover-2021','drainage-km-per-km2','upstream-hectares')]
    files += [root/(reach+'-possible-new-water.tif')]
    for file in files:
        data=gdal.Open(str(file))
        assert (data.RasterXSize,data.RasterYSize)==(ref.RasterXSize,ref.RasterYSize),file
        assert data.GetSpatialRef().IsSame(ref.GetSpatialRef()),file
        assert np.allclose(data.GetGeoTransform(),ref.GetGeoTransform(),rtol=0,atol=1e-6),file
