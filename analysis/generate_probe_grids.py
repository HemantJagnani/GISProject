"""
Generates compact, high-precision spatial lookup grids for client-side pixel probing
in the Web GIS application (Kalpi and Agra reaches).
"""
import json
from pathlib import Path
import numpy as np
from osgeo import gdal, osr

root = Path(__file__).resolve().parents[1]
regional = root / "regional"
pilot = root / "pilot-data"

def build_probe_grid(dem_path, prob_path, dist_path, slope_path, flood23_path, flood22_path, depth_path, out_json, target_dim=75):
    print(f"Building probe grid for {out_json.name}...")
    ds_dem = gdal.Open(str(dem_path))
    gt = ds_dem.GetGeoTransform()
    w, h = ds_dem.RasterXSize, ds_dem.RasterYSize
    proj = ds_dem.GetProjection()
    
    srs = osr.SpatialReference()
    srs.ImportFromWkt(proj)
    wgs84 = osr.SpatialReference()
    wgs84.ImportFromEPSG(4326)
    wgs84.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    tx = osr.CoordinateTransformation(srs, wgs84)
    
    ul = tx.TransformPoint(float(gt[0]), float(gt[3]))
    lr = tx.TransformPoint(float(gt[0] + w * gt[1]), float(gt[3] + h * gt[5]))
    min_lat, max_lat = min(ul[1], lr[1]), max(ul[1], lr[1])
    min_lon, max_lon = min(ul[0], lr[0]), max(ul[0], lr[0])
    
    # Read raster arrays
    dem_arr = ds_dem.GetRasterBand(1).ReadAsArray().astype(np.float32)
    nd_dem = ds_dem.GetRasterBand(1).GetNoDataValue()
    if nd_dem is not None:
        dem_arr[dem_arr == nd_dem] = np.nan
        
    ds_prob = gdal.Open(str(prob_path))
    prob_arr = ds_prob.GetRasterBand(1).ReadAsArray().astype(np.float32)
    
    ds_dist = gdal.Open(str(dist_path))
    dist_arr = ds_dist.GetRasterBand(1).ReadAsArray().astype(np.float32)
    
    ds_slope = gdal.Open(str(slope_path))
    slope_arr = ds_slope.GetRasterBand(1).ReadAsArray().astype(np.float32)
    
    # 2023 flood mask
    if flood23_path and Path(flood23_path).exists():
        ds_f23 = gdal.Open(str(flood23_path))
        f23_arr = ds_f23.GetRasterBand(1).ReadAsArray().astype(np.uint8)
    else:
        f23_arr = np.zeros_like(dem_arr, dtype=np.uint8)
        
    # 2022 flood mask
    if flood22_path and Path(flood22_path).exists():
        ds_f22 = gdal.Open(str(flood22_path))
        f22_arr = ds_f22.GetRasterBand(1).ReadAsArray().astype(np.uint8)
    else:
        f22_arr = np.zeros_like(dem_arr, dtype=np.uint8)
        
    # Depth raster
    if depth_path and Path(depth_path).exists():
        ds_depth = gdal.Open(str(depth_path))
        depth_arr = ds_depth.GetRasterBand(1).ReadAsArray().astype(np.float32)
        nd_depth = ds_depth.GetRasterBand(1).GetNoDataValue()
        if nd_depth is not None:
            depth_arr[depth_arr == nd_depth] = -9999.0
        depth_arr = np.nan_to_num(depth_arr, nan=0.0)
    else:
        depth_arr = np.zeros_like(dem_arr, dtype=np.float32)
        
    # Downsample
    step_y = max(1, h // target_dim)
    step_x = max(1, w // target_dim)
    
    sub_dem = dem_arr[::step_y, ::step_x]
    sub_prob = prob_arr[::step_y, ::step_x]
    sub_dist = dist_arr[::step_y, ::step_x]
    sub_slope = slope_arr[::step_y, ::step_x]
    sub_f23 = f23_arr[::step_y, ::step_x]
    sub_f22 = f22_arr[::step_y, ::step_x]
    sub_depth = depth_arr[::step_y, ::step_x]
    
    out_h, out_w = sub_dem.shape
    
    # Median river channel elevation
    river_mask = (dist_arr >= 0) & (dist_arr <= 100) & np.isfinite(dem_arr)
    river_med = float(np.median(dem_arr[river_mask]))
    
    sub_rel_h = np.where(np.isfinite(sub_dem), sub_dem - river_med, -9999.0)
    
    grid_payload = {
        "bounds": [round(min_lat, 5), round(min_lon, 5), round(max_lat, 5), round(max_lon, 5)],
        "rows": out_h,
        "cols": out_w,
        "river_median_elev": round(river_med, 1),
        "elevation": np.round(np.nan_to_num(sub_dem, nan=-9999.0), 1).tolist(),
        "rel_height": np.round(np.nan_to_num(sub_rel_h, nan=-9999.0), 1).tolist(),
        "dist": np.round(np.nan_to_num(sub_dist, nan=0.0)).astype(int).tolist(),
        "slope": np.round(np.nan_to_num(sub_slope, nan=0.0), 1).tolist(),
        "prob": np.round(np.clip(np.nan_to_num(sub_prob, nan=0.0), 0.0, 1.0), 3).tolist(),
        "depth": np.round(sub_depth, 1).tolist(),
        "water_23": sub_f23.tolist(),
        "water_22": sub_f22.tolist() if flood22_path is not None else None
    }
    
    with open(out_json, "w") as f:
        json.dump(grid_payload, f)
        
    print(f"Generated {out_json.name}: {out_h}x{out_w} grid, size: {out_json.stat().st_size/1024:.1f} KB")

def main():
    # 1. Kalpi
    build_probe_grid(
        regional / "kalpi-elevation.tif",
        regional / "kalpi-random-forest-prob.tif",
        regional / "kalpi-river-distance-metres.tif",
        regional / "kalpi-slope-degrees.tif",
        regional / "kalpi-possible-new-water.tif",
        regional / "event-2022" / "kalpi-possible-new-water.tif",
        regional / "kalpi-flood-depth-meters.tif",
        regional / "kalpi_probe_grid.json",
        target_dim=60
    )
    
    # 2. Agra
    build_probe_grid(
        pilot / "agra-pilot-elevation.tif",
        pilot / "agra-random-forest-prob.tif",
        pilot / "agra-pilot-river-distance-metres.tif",
        pilot / "agra-pilot-slope-degrees.tif",
        pilot / "agra-possible-new-water.tif",
        None,
        pilot / "agra-flood-depth-meters.tif",
        pilot / "agra_probe_grid.json",
        target_dim=60
    )

if __name__ == "__main__":
    main()
