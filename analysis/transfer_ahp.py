"""Transfer Agra AHP weights and empirical factor scales to the Kalpi grid."""
import json
from pathlib import Path
import numpy as np
from osgeo import gdal
from train_advanced_ml_and_benchmark import read
root=Path(__file__).resolve().parents[1]
cfg=json.loads((root/'susceptibility/agra.json').read_text())
factors=cfg['factors']
matrix=np.ones((len(factors),len(factors)))
for i,row in enumerate(cfg['upper_triangle']):
    matrix[i,i+1:]=row
    matrix[i+1:,i]=1/np.array(row)
eig,vec=np.linalg.eig(matrix)
k=np.argmax(eig.real)
weights=np.abs(vec[:,k].real)
weights/=weights.sum()
source=[]
target=[]
for name,file,mode in factors:
    a=read(root/'pilot-data'/file)
    b=read(root/'regional'/file.replace('agra-pilot-','kalpi-'))
    if mode=='low': a,b=-a,-b
    elif mode=='absolute_high': a,b=abs(a),abs(b)
    source.append(a)
    target.append(b)
valid=np.isfinite(source).all(axis=0)
score=np.zeros_like(target[0])
for a,b,weight in zip(source,target,weights):
    ref=np.sort(a[valid])
    percentile=(np.searchsorted(ref,b,'left')+np.searchsorted(ref,b,'right')-1)/(2*(len(ref)-1))
    score+=weight*np.clip(percentile,0,1)
grid=gdal.Open(str(root/'regional/kalpi-elevation.tif'))
ds=gdal.GetDriverByName('GTiff').Create(str(root/'regional/kalpi-agra-ahp-score.tif'),grid.RasterXSize,grid.RasterYSize,1,gdal.GDT_Float32,options=['COMPRESS=DEFLATE'])
ds.SetProjection(grid.GetProjection())
ds.SetGeoTransform(grid.GetGeoTransform())
keep=np.isfinite(target).all(axis=0) & np.isfinite(read(root/'regional/kalpi-possible-new-water.tif'))
ds.GetRasterBand(1).SetNoDataValue(-9999)
ds.GetRasterBand(1).WriteArray(np.where(keep,score,-9999))
ds=None
