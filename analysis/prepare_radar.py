"""Reprocess both local Sentinel-1 pairs on their existing terrain grids."""
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import numpy as np
from scipy.ndimage import median_filter
from osgeo import gdal, ogr

gdal.UseExceptions()
root = Path(__file__).resolve().parents[1]
gpt = os.environ.get('SNAP_GPT') or shutil.which('gpt') or Path(os.environ['ProgramFiles'])/'esa-snap/bin/gpt.exe'
def process_pair(name, folder, prefix, dates, output, *, scene_folder=None, dem_path=None):
    output.mkdir(exist_ok=True, parents=True)
    grid = gdal.Open(str(folder/(prefix+'elevation.tif')))
    x, dx, _, y, _, dy = grid.GetGeoTransform()
    w,h = grid.RasterXSize,grid.RasterYSize
    inside = np.ones((h,w),bool)
    if name=='kalpi':
        area=gdal.GetDriverByName('MEM').Create('',w,h,1,gdal.GDT_Byte)
        area.SetGeoTransform(grid.GetGeoTransform())
        area.SetProjection(grid.GetProjection())
        poly=ogr.Open(str(folder/'kalpi-holdout.geojson'))
        gdal.RasterizeLayer(area,[1],poly.GetLayer(),burn_values=[1])
        inside=area.ReadAsArray().astype(bool)
    def write(path,arr,kind,nodata):
        staged=path.with_suffix('.pending.tif')
        ds=gdal.GetDriverByName('GTiff').Create(str(staged),w,h,1,kind,options=['COMPRESS=DEFLATE'])
        ds.SetGeoTransform(grid.GetGeoTransform())
        ds.SetProjection(grid.GetProjection())
        ds.GetRasterBand(1).SetNoDataValue(nodata)
        ds.GetRasterBand(1).WriteArray(arr)
        ds=None
        assert np.array_equal(gdal.Open(str(staged)).ReadAsArray(),arr)
        staged.replace(path)
    with TemporaryDirectory() as scratch:
        images=[]
        for date in dates:
            scene,=(scene_folder or folder).glob('S1A*_'+date+'T*.zip')
            dem = dem_path
            if dem is None:
                dem, = folder.glob('Copernicus_DSM*.tif')
            sigma=Path(scratch)/(date+'.tif')
            subprocess.run([str(gpt),str(folder/(name+'-radar.xml')),f'-Pscene={scene}',f'-Pheight={dem}',f'-Poutput={sigma}','-q','2','-c','512M'],check=True)
            warped=gdal.Warp('',str(sigma),format='MEM',dstSRS=grid.GetProjection(),outputBounds=(x,y+h*dy,x+w*dx,y),width=w,height=h,resampleAlg='average',srcNodata=0,dstNodata=0)
            linear=warped.ReadAsArray()
            smooth=median_filter(linear,size=3)
            valid=inside & (linear>0) & (smooth>0)
            assert valid.sum()>.98*inside.sum()
            db=np.full((h,w),-9999,dtype=np.float32)
            db[valid]=10*np.log10(smooth[valid])
            write(output/f'{name}-{date}-radar-db.tif',db,gdal.GDT_Float32,-9999)
            images.append(db)
        before,after=images
        mask=np.where((before!=-9999)&(after!=-9999),(before>=-17)&(after<-17)&(after<before-3),255).astype('uint8')
        write(output/f'{name}-possible-new-water.tif',mask,gdal.GDT_Byte,255)

if __name__ == '__main__':
    for name, folder, prefix, dates in [
        ('agra',root/'pilot-data','agra-pilot-',('20230625','20230719')),
        ('kalpi',root/'regional','kalpi-',('20230617','20230711'))]:
        process_pair(name, folder, prefix, dates, folder)

    process_pair('agra', root/'pilot-data', 'agra-pilot-', ('20240701','20240713'),
                 root/'pilot-data/event-2024')
