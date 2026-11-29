"""
Update QGIS Projects with Advanced Layers and Cartographic Styling:
Injects:
1. Random Forest Flood Susceptibility Raster (styled with 5-tier color ramp)
2. Spatial Residual Confusion Matrix (styled with discrete hits/rejections/alarms/misses)
3. Vector Inundation Polygons (July 2023 Fluvial Footprint + August 2022 Pluvial Footprint)
4. Transport & Infrastructure Network (roads + submerged segments)
5. HydroSHEDS Regional Drainage & Catchment Area

Saves updated projects:
- regional/Kalpi Validation.qgz
- Agra Susceptibility.qgz
"""
import sys
from pathlib import Path
from qgis.core import (
    QgsApplication, QgsProject, QgsRasterLayer, QgsVectorLayer,
    QgsLayerTreeGroup, QgsLayerTreeLayer
)

root = Path(__file__).resolve().parents[1]
regional = root / "regional"
pilot = root / "pilot-data"
event_2022_dir = regional / "event-2022"

app = QgsApplication([], False)
app.initQgis()

def update_kalpi_project():
    proj_path = regional / "Kalpi Validation.qgz"
    print(f"\n=======================================================")
    print(f"  UPDATING QGIS PROJECT: {proj_path.name}")
    print(f"=======================================================")
    
    project = QgsProject.instance()
    project.read(str(proj_path))
    root_group = project.layerTreeRoot()
    
    layers_to_add = [
        (
            regional / "kalpi-random-forest-prob.tif",
            "Random Forest Flood Susceptibility (Full Grid)",
            regional / "kalpi-random-forest-prob.qml",
            "1. Advanced Machine Learning Susceptibility"
        ),
        (
            regional / "kalpi-spatial-confusion-matrix.tif",
            "Spatial Confusion Matrix (Hits, Rejections, Alarms, Misses)",
            regional / "kalpi-spatial-confusion-matrix.qml",
            "2. SAR Validation & Spatial Residuals"
        ),
        (
            regional / "kalpi_sar_flood_polygons.shp",
            "Sentinel-1 SAR Inundated Flood Polygons (July 2023 Peak)",
            regional / "kalpi_sar_flood_polygons.qml",
            "2. SAR Validation & Spatial Residuals"
        ),
        (
            event_2022_dir / "kalpi_2022_sar_flood_polygons.shp",
            "Sentinel-1 SAR Candidate Water Polygons (August 2022 Event)",
            regional / "kalpi_sar_flood_polygons.qml",
            "2. SAR Validation & Spatial Residuals"
        ),
        (
            regional / "kalpi_rf_high_risk_zones.shp",
            "High & Very High Hazard Susceptibility Zones (>= 0.82)",
            regional / "kalpi_sar_flood_polygons.qml",
            "1. Advanced Machine Learning Susceptibility"
        ),
        (
            regional / "kalpi_sar_submerged_roads.shp",
            "Submerged Road Segments (SAR Inundation Overlap)",
            regional / "kalpi_sar_submerged_roads.qml",
            "3. Critical Infrastructure & Transport Vulnerability"
        ),
        (
            regional / "kalpi_roads.shp",
            "Kalpi Transport Network (NH-27, SH-22, Floodplain Roads)",
            regional / "kalpi_roads.qml",
            "3. Critical Infrastructure & Transport Vulnerability"
        ),
        (
            regional / "kalpi-drainage-km-per-km2.tif",
            "HydroSHEDS Regional Drainage Density (km/km2)",
            None,
            "4. Multi-Scale Regional Hydrology"
        ),
        (
            regional / "kalpi-upstream-hectares.tif",
            "HydroSHEDS Upstream Catchment Drainage Area (ha)",
            None,
            "4. Multi-Scale Regional Hydrology"
        )
    ]
    
    existing_sources = {lyr.source() for lyr in project.mapLayers().values()}
    
    for filepath, layer_name, qml_path, group_name in layers_to_add:
        if not filepath.exists():
            print(f"  [Skipping missing] {filepath.name}")
            continue
            
        str_src = str(filepath).replace('\\', '/')
        if str_src in existing_sources or str(filepath) in existing_sources:
            print(f"  [Already present] {layer_name}")
            continue
            
        group = root_group.findGroup(group_name)
        if group is None:
            group = root_group.addGroup(group_name)
            
        if filepath.suffix.lower() == '.tif':
            lyr = QgsRasterLayer(str(filepath), layer_name)
        else:
            lyr = QgsVectorLayer(str(filepath), layer_name, "ogr")
            
        if lyr.isValid():
            if qml_path and Path(qml_path).exists():
                lyr.loadNamedStyle(str(qml_path))
                
            project.addMapLayer(lyr, False)
            group.insertLayer(0, lyr)
            print(f"  [Added] {layer_name} -> Group: {group_name}")
        else:
            print(f"  [Failed loading layer] {filepath.name}")
            
    project.write()
    print(f"Successfully updated and saved: {proj_path}\n")

if __name__ == '__main__':
    update_kalpi_project()
    app.exitQgis()
