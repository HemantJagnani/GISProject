from osgeo import gdal
import numpy as np

water_2022 = gdal.Open('regional/event-2022/kalpi-possible-new-water.tif').ReadAsArray()
water_2023 = gdal.Open('regional/kalpi-possible-new-water.tif').ReadAsArray()
dist = gdal.Open('regional/kalpi-river-distance-metres.tif').ReadAsArray().astype(float)
scores = gdal.Open('regional/kalpi-random-forest-prob.tif').ReadAsArray().astype(float)

both = (water_2022 == 1) & (water_2023 == 1)
w22_only = (water_2022 == 1) & (water_2023 != 1)
w23_only = (water_2023 == 1) & (water_2022 != 1)

print(f"Overlap cells (flooded in both 2022 & 2023): {both.sum()} ({both.sum()*0.09:.2f} ha)")
print(f"2022 only flooded cells: {w22_only.sum()} ({w22_only.sum()*0.09:.2f} ha)")
print(f"2023 only flooded cells: {w23_only.sum()} ({w23_only.sum()*0.09:.2f} ha)")

print(f"Mean River Distance: Both={np.nanmean(dist[both]):.1f}m, 2022-only={np.nanmean(dist[w22_only]):.1f}m, 2023-only={np.nanmean(dist[w23_only]):.1f}m")
print(f"Mean ML Score: Both={np.nanmean(scores[both]):.3f}, 2022-only={np.nanmean(scores[w22_only]):.3f}, 2023-only={np.nanmean(scores[w23_only]):.3f}")

thresh = 0.8236
print(f"Cells >= threshold (0.8236):")
print(f"  Both: {(scores[both] >= thresh).sum()} / {both.sum()} ({(scores[both] >= thresh).mean()*100:.1f}%)")
print(f"  2022-only: {(scores[w22_only] >= thresh).sum()} / {w22_only.sum()} ({(scores[w22_only] >= thresh).mean()*100:.1f}%)")
print(f"  2023-only: {(scores[w23_only] >= thresh).sum()} / {w23_only.sum()} ({(scores[w23_only] >= thresh).mean()*100:.1f}%)")
