"""
Compute quantitative land-cover exposure and flood risk statistics
for both Agra (development reach) and Kalpi (transfer holdout reach).
"""
import json
from pathlib import Path
import numpy as np
from osgeo import gdal

gdal.UseExceptions()

root = Path(__file__).resolve().parents[1]
regional = root / "regional"
pilot = root / "pilot-data"
susceptibility = root / "susceptibility"
output_dir = root / "exposure"
output_dir.mkdir(exist_ok=True)

# ESA WorldCover 2021 class dictionary
LC_NAMES = {
    10: "Tree Cover",
    20: "Shrubland",
    30: "Grassland",
    40: "Cropland",
    50: "Built-up",
    60: "Bare / Sparse Vegetation",
    80: "Permanent Water",
    90: "Herbaceous Wetland"
}

def analyze_reach(name, lc_path, ahp_path, ml_path, flood_path, pixel_size_m=30.0):
    ds_lc = gdal.Open(str(lc_path))
    ds_ahp = gdal.Open(str(ahp_path))
    ds_ml = gdal.Open(str(ml_path))
    ds_fl = gdal.Open(str(flood_path))

    lc = ds_lc.GetRasterBand(1).ReadAsArray()
    ahp = ds_ahp.GetRasterBand(1).ReadAsArray()
    ml = ds_ml.GetRasterBand(1).ReadAsArray()
    fl = ds_fl.GetRasterBand(1).ReadAsArray()

    # Mask valid cells
    valid = (lc > 0) & np.isfinite(ahp) & np.isfinite(ml) & (ml >= 0) & (ahp >= 0) & np.isin(fl,[0,1])
    
    cell_ha = abs(ds_lc.GetGeoTransform()[1] * ds_lc.GetGeoTransform()[5]) / 10000.0  # 30x30m cell = 0.09 hectares

    # Divide AHP and ML into 5 susceptibility tiers using quintiles of valid cells
    tiers = ["Very Low", "Low", "Moderate", "High", "Very High"]
    
    ahp_valid = ahp[valid]
    ahp_cuts = [.2,.4,.6,.8]
    ahp_tier = np.digitize(ahp, ahp_cuts) # 0 to 4

    results = {
        "reach": name,
        "total_valid_cells": int(valid.sum()),
        "total_area_ha": float(valid.sum() * cell_ha),
        "flood_detected_cells": int(((fl == 1) & valid).sum()),
        "flood_detected_ha": float(((fl == 1) & valid).sum() * cell_ha),
        "landcover_summary": {},
        "ahp_exposure_ha": {},
        "flood_by_landcover_ha": {}
    }

    # Land cover distribution
    for code, label in LC_NAMES.items():
        count = int(((lc == code) & valid).sum())
        if count > 0:
            ha = float(count * cell_ha)
            results["landcover_summary"][label] = {
                "code": code,
                "cells": count,
                "area_ha": ha,
                "percentage": float((ha / results["total_area_ha"]) * 100)
            }

            # Flood overlap per landcover
            flood_count = int(((lc == code) & (fl == 1) & valid).sum())
            results["flood_by_landcover_ha"][label] = float(flood_count * cell_ha)

    # Exposure per tier
    for t_idx, t_name in enumerate(tiers):
        results["ahp_exposure_ha"][t_name] = {}
        t_mask = (ahp_tier == t_idx) & valid
        results["ahp_exposure_ha"][t_name]["total_ha"] = float(t_mask.sum() * cell_ha)
        
        # Breakdown by major classes (Cropland, Built-up, Tree cover)
        for code in [40, 50, 10]:
            label = LC_NAMES[code]
            c_ha = float(((lc == code) & t_mask).sum() * cell_ha)
            results["ahp_exposure_ha"][t_name][label] = c_ha

    return results

# Analyze Kalpi
kalpi_res = analyze_reach(
    "Kalpi (Lower Yamuna Holdout)",
    regional / "kalpi-landcover-2021.tif",
    regional / "kalpi-agra-ahp-score.tif",
    regional / "kalpi-random-forest-prob.tif",
    regional / "kalpi-possible-new-water.tif"
)

# Analyze Agra
agra_res = analyze_reach(
    "Agra (Middle Yamuna Development)",
    regional / "agra-landcover-2021.tif",
    susceptibility / "agra" / "ahp-score.tif",
    pilot / "agra-random-forest-prob.tif",
    pilot / "agra-possible-new-water.tif"
)

# Save output
output_file = output_dir / "exposure_analysis_results.json"
output_file.write_text(json.dumps({"agra": agra_res, "kalpi": kalpi_res}, indent=2))
print("Exposure analysis completed successfully!")
print("--- KALPI (Lower Yamuna Holdout) ---")
print(f"Total Evaluated Area: {kalpi_res['total_area_ha']:.1f} ha")
print(f"Radar Inundation Extent: {kalpi_res['flood_detected_ha']:.1f} ha")
for lc, ha in kalpi_res['flood_by_landcover_ha'].items():
    if ha > 0:
        print(f"  • {lc}: {ha:.1f} ha")

print("\n--- AGRA (Middle Yamuna Development) ---")
print(f"Total Evaluated Area: {agra_res['total_area_ha']:.1f} ha")
print(f"Radar Inundation Extent: {agra_res['flood_detected_ha']:.1f} ha")
for lc, ha in agra_res['flood_by_landcover_ha'].items():
    if ha > 0:
        print(f"  • {lc}: {ha:.1f} ha")

