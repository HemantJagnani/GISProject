"""
Physics-Based Hydraulic Flood Depth & Volumetric Storage Modeling:
1. Replaces flat horizontal pool assumption with a robust 2D Huber-regularized longitudinal hydraulic gradient surface.
2. Extracts boundary shoreline cells at the water-dry terrain interface.
3. Quantifies river longitudinal bed slope S0 (m/km) and downstream hydraulic drop.
4. Computes spatially continuous water depths d(x,y) = max(0, WSE(x,y) - DEM(x,y)).
5. Calculates total retained storage volume (Million m³ / MCM) and hazard depth hierarchy.
6. Exports high-resolution 32-bit float GeoTIFFs and structured JSON validation telemetry.
"""
import json
from pathlib import Path
import numpy as np
from osgeo import gdal
from scipy.ndimage import binary_dilation
from sklearn.linear_model import HuberRegressor

root = Path(__file__).resolve().parents[1]
regional = root / "regional"
pilot = root / "pilot-data"
exposure_dir = root / "exposure"
exposure_dir.mkdir(exist_ok=True)

def estimate_hydraulic_depth(dem_path, flood_mask_path, out_depth_path, reach_name):
    print(f"\n=======================================================")
    print(f"  HYDRAULIC GRADIENT DEPTH MODELING: {reach_name.upper()}")
    print(f"=======================================================")
    
    # 1. Load DEM and Flood Mask
    ds_dem = gdal.Open(str(dem_path))
    gt = ds_dem.GetGeoTransform()
    proj = ds_dem.GetProjection()
    cell_w = abs(gt[1])
    cell_h = abs(gt[5])
    pixel_area_m2 = cell_w * cell_h
    
    dem = ds_dem.GetRasterBand(1).ReadAsArray().astype(np.float32)
    nd = ds_dem.GetRasterBand(1).GetNoDataValue()
    if nd is not None:
        dem[dem == nd] = np.nan
        
    ds_flood = gdal.Open(str(flood_mask_path))
    flood_arr = ds_flood.GetRasterBand(1).ReadAsArray().astype(np.uint8)
    is_flooded = (flood_arr == 1) & np.isfinite(dem)
    
    total_flooded_cells = int(np.sum(is_flooded))
    if total_flooded_cells == 0:
        print(f"No flooded cells detected in {flood_mask_path.name}")
        return None
        
    # 2. Extract Boundary Shoreline Cells
    dilated = binary_dilation(is_flooded, structure=np.ones((3,3)))
    shoreline = dilated & (~is_flooded) & np.isfinite(dem)
    
    rows, cols = np.where(shoreline)
    z_shore = dem[rows, cols]
    
    # Compute UTM coordinates of shoreline points
    x_shore = gt[0] + cols * gt[1] + rows * gt[2]
    y_shore = gt[3] + cols * gt[4] + rows * gt[5]
    
    # Robust outlier trimming (5th to 95th percentile)
    p5, p95 = np.percentile(z_shore, [5, 95])
    valid_mask = (z_shore >= p5) & (z_shore <= p95)
    
    # Origin reference
    x0, y0 = float(gt[0]), float(gt[3])
    X = np.column_stack([x_shore[valid_mask] - x0, y_shore[valid_mask] - y0])
    y = z_shore[valid_mask]
    
    # 3. Fit 2D Hydraulic Gradient Surface WSE(x, y) = c0 + cx*(x-x0) + cy*(y-y0)
    huber = HuberRegressor().fit(X, y)
    slope_x, slope_y = huber.coef_
    total_slope = float(np.sqrt(slope_x**2 + slope_y**2))
    slope_m_per_km = total_slope * 1000.0
    
    # 4. Predict Local WSE for All Flooded Cells
    f_rows, f_cols = np.where(is_flooded)
    f_X = np.column_stack([
        gt[0] + f_cols * gt[1] + f_rows * gt[2] - x0,
        gt[3] + f_cols * gt[4] + f_rows * gt[5] - y0
    ])
    local_wse = huber.predict(f_X)
    
    wse_min = float(np.min(local_wse))
    wse_max = float(np.max(local_wse))
    wse_drop = wse_max - wse_min
    
    # Compute Spatially Varying Water Depth: d(x, y) = max(0, WSE(x, y) - DEM(x, y))
    depth_values = np.maximum(0.0, local_wse - dem[f_rows, f_cols])
    
    depth_grid = np.zeros_like(dem, dtype=np.float32)
    depth_grid[f_rows, f_cols] = depth_values
    
    # Save High-Resolution GeoTIFF
    drv = gdal.GetDriverByName('GTiff')
    out_ds = drv.Create(str(out_depth_path), ds_dem.RasterXSize, ds_dem.RasterYSize, 1, gdal.GDT_Float32, ['COMPRESS=DEFLATE'])
    out_ds.SetGeoTransform(gt)
    out_ds.SetProjection(proj)
    out_band = out_ds.GetRasterBand(1)
    out_band.SetNoDataValue(-9999.0)
    
    save_arr = np.where(is_flooded, depth_grid, -9999.0)
    out_band.WriteArray(save_arr)
    out_band.FlushCache()
    out_ds = None
    
    # 5. Volumetric & Statistical Metrics
    mean_depth = float(np.mean(depth_values))
    median_depth = float(np.median(depth_values))
    max_depth = float(np.max(depth_values))
    p90_depth = float(np.percentile(depth_values, 90))
    
    total_volume_m3 = float(np.sum(depth_values * pixel_area_m2))
    total_volume_mcm = total_volume_m3 / 1_000_000.0 # Million Cubic Meters
    
    shallow_cells = int(np.sum((depth_values > 0) & (depth_values <= 0.5)))
    moderate_cells = int(np.sum((depth_values > 0.5) & (depth_values <= 1.5)))
    deep_cells = int(np.sum(depth_values > 1.5))
    
    print(f"  • Inundated Grid Cell Count : {total_flooded_cells:,} cells ({total_flooded_cells*pixel_area_m2/10000:.2f} ha)")
    print(f"  • Longitudinal Bed Slope S0 : {slope_m_per_km:.3f} m/km ({total_slope:.6f} m/m)")
    print(f"  • Water Surface Profile     : {wse_min:.2f} m to {wse_max:.2f} m MSL (Hydraulic Drop = {wse_drop:.2f} m)")
    print(f"  • Mean Hydraulic Depth      : {mean_depth:.2f} m (Median = {median_depth:.2f} m, 90th percentile = {p90_depth:.2f} m)")
    print(f"  • Peak Channel Depth        : {max_depth:.2f} m")
    print(f"  • Total Retained Volume     : {total_volume_m3:,.0f} m³ ({total_volume_mcm:.3f} MCM)")
    print(f"  • Depth Breakdown:")
    print(f"    - Shallow (<0.5m)         : {shallow_cells/total_flooded_cells*100:.1f}% ({shallow_cells*pixel_area_m2/10000:.1f} ha)")
    print(f"    - Moderate (0.5m-1.5m)    : {moderate_cells/total_flooded_cells*100:.1f}% ({moderate_cells*pixel_area_m2/10000:.1f} ha)")
    print(f"    - Deep (>1.5m)            : {deep_cells/total_flooded_cells*100:.1f}% ({deep_cells*pixel_area_m2/10000:.1f} ha)")
    print(f"  Saved Refined GeoTIFF -> {out_depth_path.name}")
    
    return {
        'reach_name': reach_name,
        'model': '2D Huber-Regularized Longitudinal Hydraulic Gradient Surface',
        'shoreline_sample_size': int(len(y)),
        'bed_slope_m_per_km': round(slope_m_per_km, 3),
        'bed_slope_dimensionless': round(total_slope, 6),
        'wse_min_m': round(wse_min, 2),
        'wse_max_m': round(wse_max, 2),
        'hydraulic_drop_m': round(wse_drop, 2),
        'inundated_area_ha': round(float(total_flooded_cells * pixel_area_m2 / 10000.0), 2),
        'mean_depth_m': round(mean_depth, 2),
        'median_depth_m': round(median_depth, 2),
        'max_depth_m': round(max_depth, 2),
        'p90_depth_m': round(p90_depth, 2),
        'total_volume_m3': round(total_volume_m3, 0),
        'total_volume_mcm': round(total_volume_mcm, 3),
        'shallow_area_ha': round(float(shallow_cells * pixel_area_m2 / 10000.0), 2),
        'moderate_area_ha': round(float(moderate_cells * pixel_area_m2 / 10000.0), 2),
        'deep_area_ha': round(float(deep_cells * pixel_area_m2 / 10000.0), 2)
    }

def main():
    results = {}
    
    # 1. Kalpi
    results['kalpi'] = estimate_hydraulic_depth(
        regional / "kalpi-elevation.tif",
        regional / "kalpi-possible-new-water.tif",
        regional / "kalpi-flood-depth-meters.tif",
        "Kalpi Reach"
    )
    
    # 2. Agra
    results['agra'] = estimate_hydraulic_depth(
        pilot / "agra-pilot-elevation.tif",
        pilot / "agra-possible-new-water.tif",
        pilot / "agra-flood-depth-meters.tif",
        "Agra Pilot"
    )
    
    out_json = exposure_dir / "hydraulic_depth_results.json"
    with open(out_json, "w") as f:
        json.dump(results, f, indent=2)
    print(f"\nSaved structured hydraulic results -> {out_json.name}")

if __name__ == "__main__":
    main()
