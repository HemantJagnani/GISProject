"""Build a five-factor AHP pilot and compare it with the radar and held-out ML scores."""
import argparse
import json
from pathlib import Path
import numpy as np
from scipy.stats import rankdata
from osgeo import gdal

gdal.UseExceptions()
parser = argparse.ArgumentParser()
parser.add_argument('config', type=Path)
parser.add_argument('inputs', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
cfg = json.loads(args.config.read_text())
args.output.mkdir(exist_ok=True, parents=True)
grid = gdal.Open(str(args.inputs / cfg['factors'][0][1]))

def read(name):
    ds = gdal.Open(str(args.inputs / name))
    assert ds.GetSpatialRef().IsSame(grid.GetSpatialRef())
    assert np.allclose(ds.GetGeoTransform(),grid.GetGeoTransform(),atol=1e-6,rtol=0)
    band = ds.GetRasterBand(1)
    a = band.ReadAsArray().astype(float)
    assert a.shape == (grid.RasterYSize,grid.RasterXSize)
    a[a == band.GetNoDataValue()] = np.nan
    return a

raw = [read(filename) for _,filename,_ in cfg['factors']]
valid = np.logical_and.reduce([np.isfinite(a) for a in raw])
columns = []
for a, (_,_,direction) in zip(raw,cfg['factors']):
    values = a[valid]
    if direction == 'low':
        values = -values
    elif direction == 'absolute_high':
        values = abs(values)
    else:
        assert direction == 'high'
    columns.append((rankdata(values)-1)/(len(values)-1))
X = np.column_stack(columns)
n = len(columns)
assert n == 5  # Saaty's random consistency index below is for five factors.
matrix = np.ones((n,n))
for i,row in enumerate(cfg['upper_triangle']):
    assert len(row) == n-i-1
    matrix[i,i+1:] = row
    matrix[i+1:,i] = 1 / np.array(row)
assert np.allclose(matrix*matrix.T,1)
eig, vectors = np.linalg.eig(matrix)
idx = np.argmax(eig.real)
w = abs(vectors[:,idx].real)
w /= w.sum()
cr = (eig[idx].real-n)/(n-1)/1.12
assert cr < .10 and np.isclose(w.sum(),1)
score = X @ w
def tiers(s):
    return np.digitize(s,[.2,.4,.6,.8])+1
tier = tiers(score)
high = tier >= 4
stable_high = high.copy()
stable_tier = np.ones(len(tier),bool)
for i in range(n):
    for multiplier in (.8,1.2):
        weights = w.copy()
        weights[i] *= multiplier
        trial = tiers(X @ (weights/weights.sum()))
        stable_high &= trial >= 4
        stable_tier &= trial == tier

def write(name, data, categorical=True):
    missing = 0 if categorical else -9999
    array = np.full(valid.shape,missing,dtype=np.uint8 if categorical else np.float32)
    array[valid] = data
    dst = gdal.GetDriverByName('GTiff').Create(str(args.output / name),grid.RasterXSize,grid.RasterYSize,1,
        gdal.GDT_Byte if categorical else gdal.GDT_Float32,options=['COMPRESS=DEFLATE'])
    dst.SetGeoTransform(grid.GetGeoTransform())
    dst.SetProjection(grid.GetProjection())
    dst.GetRasterBand(1).SetNoDataValue(missing)
    dst.GetRasterBand(1).WriteArray(array)
    dst = None
    check = gdal.Open(str(args.output / name))
    assert np.array_equal(check.ReadAsArray(),array)
write('ahp-score.tif',score,False)
write('ahp-five-levels.tif',tier)
write('ahp-stability.tif',np.where(stable_high,3,np.where(stable_tier,1,2)))
joint = np.ones(len(score), dtype=bool)
comparison = {}
iou = None
if 'ml' in cfg:
    ml = read(cfg['ml'])[valid]
    comparison['ML'] = ml
    joint = np.isfinite(ml)
    a = score[joint] >= np.quantile(score[joint], .8)
    m = ml[joint] >= np.quantile(ml[joint], .8)
    agreement = np.zeros(len(score), np.uint8)
    agreement[joint] = 1 + a.astype(int) + 2*m.astype(int)
    write('priority-comparison.tif', agreement)
    iou = float((a&m).sum()/(a|m).sum())
if 'labels' in cfg:
    labels = read(cfg['labels'])[valid]
    pos, neg = labels == 1, labels == 0
else:
    before,after = [read(cfg[k])[valid] for k in ('june','july')]
    pos = (before > -16) & (after < -18) & (after < before-3)
    neg = (before > -15) & (after > -15)
sel = (pos|neg) & joint
def auc(y,s):
    p = y.sum()
    return float((rankdata(s)[y].sum()-p*(p+1)/2)/(p*(len(y)-p)))
result = dict(weights=dict(zip([f[0] for f in cfg['factors']],w.tolist())),matrix=matrix.tolist(),consistency_ratio=cr,
    valid_cells=int(valid.sum()),cells_by_tier=np.bincount(tier,minlength=6)[1:].tolist(),
    high_stays_high=float(stable_high.sum()/high.sum()),same_tier_all_trials=float(stable_tier.mean()),
    top_fifth_intersection_over_union=iou,
    radar_positive=int(pos[sel].sum()),radar_negative=int(neg[sel].sum()),
    pooled_radar_auc={k:auc(pos[sel],s[sel]) for k,s in {'AHP':score, **comparison, 'Distance':-raw[0][valid]}.items()})
assert np.isclose(auc(np.array([False,True]),[0,1]),1)
(args.output/'results.json').write_text(json.dumps(result,indent=2))
print(json.dumps(result))
