"""Evaluate the pre-registered August 2022 pair with no training or tuning."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile
import numpy as np
from osgeo import gdal
from sklearn.metrics import roc_auc_score, average_precision_score
from prepare_radar import process_pair, root

parser = argparse.ArgumentParser()
parser.add_argument("--reuse-radar", action="store_true", help="Use the existing August 2022 water mask")
args = parser.parse_args()

folder = root / 'regional'
out = folder / 'event-2022'
plan = json.loads((folder/'kalpi-2022-event-test.json').read_text())
grid = gdal.Open(str(folder/'kalpi-random-forest-prob.tif'))
score = grid.ReadAsArray()
digest = hashlib.sha256(score.tobytes()).hexdigest()
assert digest == plan['score_array_sha256'], 'Frozen score map changed'
dates = []
for url in plan['scene_urls']:
    scene = folder / url.rsplit('/',1)[1]
    if not args.reuse_radar:
        with ZipFile(scene) as archive:
            if archive.testzip() is not None:
                raise ValueError(f"Corrupt radar archive: {scene}")
    dates.append(scene.name.split('_')[4][:8])
if not args.reuse_radar:
    process_pair('kalpi', folder, 'kalpi-', dates, out)
ds = gdal.Open(str(out/'kalpi-possible-new-water.tif'))
assert ds.GetGeoTransform()==grid.GetGeoTransform() and ds.GetSpatialRef().IsSame(grid.GetSpatialRef())
mask = ds.ReadAsArray()
keep = np.isin(mask,[0,1]) & np.isfinite(score) & (score != grid.GetRasterBand(1).GetNoDataValue())
y = mask[keep].astype(bool)
s = score[keep]
pred = s >= np.float32(plan['threshold'])
tp,fp,tn,fn = [int(a.sum()) for a in (pred & y,pred & ~y,~pred & ~y,~pred & y)]
assert tp+fp+tn+fn==keep.sum()
dist = gdal.Open(str(folder/'kalpi-river-distance-metres.tif')).ReadAsArray()[keep]
result = dict(dates=dates,score_array_sha256=digest,threshold=plan['threshold'],cells=len(y),
    tp=tp,fp=fp,tn=tn,fn=fn,precision=tp/(tp+fp),recall=tp/(tp+fn),
    auc=roc_auc_score(y,s),average_precision=average_precision_score(y,s),
    distance_auc=roc_auc_score(y,-dist),distance_average_precision=average_precision_score(y,-dist),
    candidate_hectares=float((mask==1).sum()*abs(ds.GetGeoTransform()[1]*ds.GetGeoTransform()[5])/10000))
(out/'evaluation.json').write_text(json.dumps(result,indent=2))
print(result)
