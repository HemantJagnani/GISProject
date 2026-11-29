"""
Build a world-class, publication-grade interactive Web GIS application (interactive_flood_map.html).
Features:
- Edge-to-edge high-resolution satellite canvas (Esri World Imagery, CartoDB Dark Matter, OSM).
- Translucent glassmorphism floating UI controls (backdrop-filter blur, midnight slate theme).
- Interactive Pixel Probe (Click anywhere to query raster elevation, river distance, relative height, ML probability, SAR detection status, and depth).
- Real-time Opacity Slider for Random Forest susceptibility heatmap.
- Multi-temporal Event Switcher (Compare July 2023 fluvial peak vs August 2022 pluvial surge).
- Reach Switcher (Kalpi Lower Basin vs Agra Middle Basin with smooth animated flyTo).
- Real surveyed OpenStreetMap road corridors with high-hazard exposure highlights.
- Metric HUD, coordinate tracker, and dynamic SVG legends.
"""
import json
import base64
from pathlib import Path
import numpy as np
import geopandas as gpd
from osgeo import gdal, osr
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors

root = Path(__file__).resolve().parents[1]
regional = root / "regional"
pilot = root / "pilot-data"
event_2022_dir = regional / "event-2022"

def raster_to_png_overlay(tif_path, out_png, cmap_name='YlOrRd', vmin=0.0, vmax=1.0, alpha=0.75):
    ds = gdal.Open(str(tif_path))
    gt = ds.GetGeoTransform()
    w = ds.RasterXSize
    h = ds.RasterYSize
    
    proj = ds.GetProjection()
    if not proj or len(proj.strip()) == 0:
        ref_ds = gdal.Open(str(regional / "kalpi-elevation.tif"))
        proj = ref_ds.GetProjection()
    
    srs = osr.SpatialReference()
    srs.ImportFromWkt(proj)
    wgs84 = osr.SpatialReference()
    wgs84.ImportFromEPSG(4326)
    wgs84.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    
    try:
        tx = osr.CoordinateTransformation(srs, wgs84)
        ul = tx.TransformPoint(float(gt[0]), float(gt[3]), 0.0)
        lr = tx.TransformPoint(float(gt[0] + w * gt[1]), float(gt[3] + h * gt[5]), 0.0)
        bounds = [
            [round(float(min(ul[1], lr[1])), 6), round(float(min(ul[0], lr[0])), 6)],
            [round(float(max(ul[1], lr[1])), 6), round(float(max(ul[0], lr[0])), 6)]
        ]
    except Exception:
        bounds = [[26.09906, 79.69931], [26.16087, 79.80052]]
    
    band = ds.GetRasterBand(1)
    arr = band.ReadAsArray().astype(np.float32)
    nd = band.GetNoDataValue()
    if nd is not None:
        arr[arr == nd] = np.nan
        
    valid_mask = np.isfinite(arr) & (arr >= 0)
    norm = mcolors.Normalize(vmin=vmin, vmax=vmax, clip=True)
    cmap = plt.get_cmap(cmap_name)
    rgba = cmap(norm(arr))
    # Alpha proportional or fixed
    rgba[..., 3] = np.where(valid_mask, alpha, 0.0)
    
    plt.imsave(out_png, rgba)
    return bounds

def load_geojson_wgs84(path):
    p = Path(path)
    if not p.exists():
        return {"type": "FeatureCollection", "features": []}
    try:
        gdf = gpd.read_file(str(p))
        if len(gdf) == 0:
            return {"type": "FeatureCollection", "features": []}
        gdf_wgs = gdf.to_crs("EPSG:4326")
        return json.loads(gdf_wgs.to_json())
    except Exception as e:
        print(f"Error loading {path}: {e}")
        return {"type": "FeatureCollection", "features": []}

def main():
    results = json.loads((regional / "multi_event_benchmark_results.json").read_text())
    july = results["july_2023_event"]
    august = results["august_2022_event"]

    print("Preparing high-resolution colorized susceptibility overlays...")
    kalpi_rf_png = regional / "kalpi_rf_overlay.png"
    kalpi_bounds = raster_to_png_overlay(
        regional / "kalpi-random-forest-prob.tif",
        kalpi_rf_png,
        cmap_name='YlOrRd', vmin=0.0, vmax=1.0, alpha=0.75
    )
    with open(kalpi_rf_png, 'rb') as f:
        kalpi_png_b64 = base64.b64encode(f.read()).decode('utf-8')
        
    agra_rf_png = pilot / "agra_rf_overlay.png"
    agra_bounds = raster_to_png_overlay(
        pilot / "agra-random-forest-prob.tif",
        agra_rf_png,
        cmap_name='YlOrRd', vmin=0.0, vmax=1.0, alpha=0.75
    )
    with open(agra_rf_png, 'rb') as f:
        agra_png_b64 = base64.b64encode(f.read()).decode('utf-8')

    print("Loading vector layers...")
    kalpi_floods_23 = load_geojson_wgs84(regional / "kalpi_sar_flood_polygons.geojson")
    kalpi_floods_22 = load_geojson_wgs84(event_2022_dir / "kalpi_2022_sar_flood_polygons.geojson")
    kalpi_hazard = load_geojson_wgs84(regional / "kalpi_rf_high_risk_zones.geojson")
    kalpi_roads = load_geojson_wgs84(regional / "kalpi_roads.geojson")
    kalpi_exposed_roads = load_geojson_wgs84(regional / "kalpi_rf_exposed_roads.geojson")
    
    agra_floods = load_geojson_wgs84(pilot / "agra_sar_flood_polygons.geojson")
    agra_roads = load_geojson_wgs84(pilot / "agra_roads.geojson")
    agra_sub_roads = load_geojson_wgs84(pilot / "agra_sar_submerged_roads.geojson")

    # Load probe grids
    with open(regional / "kalpi_probe_grid.json", "r") as f:
        kalpi_probe_grid = json.load(f)
    with open(pilot / "agra_probe_grid.json", "r") as f:
        agra_probe_grid = json.load(f)

    # Encode JSONs for HTML
    k_probe_str = json.dumps(kalpi_probe_grid)
    a_probe_str = json.dumps(agra_probe_grid)
    
    k_f23_str = json.dumps(kalpi_floods_23)
    k_f22_str = json.dumps(kalpi_floods_22)
    k_haz_str = json.dumps(kalpi_hazard)
    k_rds_str = json.dumps(kalpi_roads)
    k_exp_str = json.dumps(kalpi_exposed_roads)
    
    a_f23_str = json.dumps(agra_floods)
    a_rds_str = json.dumps(agra_roads)
    a_sub_str = json.dumps(agra_sub_roads)

    html_code = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>Yamuna Basin Web GIS · Flood Susceptibility & Multi-Temporal SAR Validation</title>
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no" />
  
  <!-- Leaflet CSS & JS -->
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
  
  <!-- Google Fonts: Inter & JetBrains Mono -->
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&family=JetBrains+Mono:wght@400;500;600;700&display=swap" rel="stylesheet">

  <style>
    :root {{
      --bg-dark: #0a0f1d;
      --panel-bg: rgba(15, 23, 42, 0.88);
      --panel-border: rgba(255, 255, 255, 0.08);
      --panel-hover: rgba(30, 41, 59, 0.95);
      --accent-cyan: #06b6d4;
      --accent-blue: #38bdf8;
      --accent-amber: #f59e0b;
      --accent-red: #ef4444;
      --accent-green: #10b981;
      --text-main: #f8fafc;
      --text-muted: #94a3b8;
      --font-sans: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
      --font-mono: 'JetBrains Mono', monospace;
    }}

    * {{ box-sizing: border-box; margin: 0; padding: 0; font-family: var(--font-sans); }}
    html, body {{ width: 100%; height: 100%; overflow: hidden; background: var(--bg-dark); color: var(--text-main); }}

    #map {{ width: 100vw; height: 100vh; z-index: 1; }}

    /* Glassmorphism Panel Base */
    .glass-panel {{
      background: var(--panel-bg);
      backdrop-filter: blur(16px);
      -webkit-backdrop-filter: blur(16px);
      border: 1px solid var(--panel-border);
      border-radius: 12px;
      box-shadow: 0 12px 32px rgba(0, 0, 0, 0.55), 0 2px 6px rgba(0, 0, 0, 0.3);
      color: var(--text-main);
      z-index: 1000;
      transition: all 0.25s ease;
    }}

    /* Top Navigation Header */
    #top-nav {{
      position: absolute;
      top: 16px;
      left: 16px;
      right: 16px;
      height: 58px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 0 20px;
    }}

    .brand-section {{
      display: flex;
      align-items: center;
      gap: 12px;
    }}

    .brand-badge {{
      background: linear-gradient(135deg, #0284c7, #06b6d4);
      color: white;
      font-size: 11px;
      font-weight: 800;
      letter-spacing: 0.08em;
      padding: 4px 8px;
      border-radius: 6px;
      text-transform: uppercase;
      box-shadow: 0 0 12px rgba(6, 182, 212, 0.4);
    }}

    .brand-title {{
      font-size: 15px;
      font-weight: 700;
      letter-spacing: -0.01em;
      color: #ffffff;
      display: flex;
      align-items: center;
      gap: 8px;
    }}

    .brand-sub {{
      font-size: 11px;
      color: var(--text-muted);
      font-weight: 400;
    }}

    /* Switcher Pills */
    .pill-group {{
      display: flex;
      background: rgba(15, 23, 42, 0.8);
      border: 1px solid rgba(255, 255, 255, 0.08);
      padding: 3px;
      border-radius: 8px;
      gap: 4px;
    }}

    .pill-btn {{
      background: transparent;
      border: none;
      color: var(--text-muted);
      font-size: 11.5px;
      font-weight: 600;
      padding: 6px 14px;
      border-radius: 6px;
      cursor: pointer;
      transition: all 0.2s ease;
      display: flex;
      align-items: center;
      gap: 6px;
    }}

    .pill-btn:hover {{
      color: var(--text-main);
      background: rgba(255, 255, 255, 0.06);
    }}

    .pill-btn.active {{
      background: #0284c7;
      color: #ffffff;
      box-shadow: 0 0 12px rgba(2, 132, 199, 0.5);
    }}

    .pill-btn.active-event {{
      background: #4f46e5;
      color: #ffffff;
      box-shadow: 0 0 12px rgba(79, 70, 229, 0.5);
    }}

    /* Left Analytics Drawer */
    #left-drawer {{
      position: absolute;
      top: 86px;
      left: 16px;
      width: 360px;
      max-height: calc(100vh - 150px);
      overflow-y: auto;
      padding: 18px;
      display: flex;
      flex-direction: column;
      gap: 14px;
    }}

    #left-drawer::-webkit-scrollbar {{
      width: 5px;
    }}
    #left-drawer::-webkit-scrollbar-thumb {{
      background: rgba(255, 255, 255, 0.15);
      border-radius: 4px;
    }}

    .drawer-header {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      border-bottom: 1px solid rgba(255, 255, 255, 0.08);
      padding-bottom: 10px;
    }}

    .drawer-title {{
      font-size: 12px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: var(--accent-cyan);
    }}

    .card {{
      background: rgba(10, 15, 29, 0.7);
      border: 1px solid rgba(255, 255, 255, 0.06);
      border-radius: 8px;
      padding: 12px 14px;
    }}

    .card-title {{
      font-size: 11px;
      font-weight: 700;
      color: var(--text-muted);
      text-transform: uppercase;
      letter-spacing: 0.05em;
      margin-bottom: 8px;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }}

    .metric-row {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 6px;
      font-size: 12px;
    }}

    .metric-row:last-child {{
      margin-bottom: 0;
    }}

    .metric-label {{
      color: var(--text-muted);
    }}

    .metric-val {{
      font-family: var(--font-mono);
      font-weight: 600;
      color: var(--text-main);
    }}

    .badge {{
      font-size: 10px;
      font-weight: 700;
      padding: 2px 7px;
      border-radius: 4px;
      font-family: var(--font-mono);
    }}

    .badge-green {{ background: rgba(16, 185, 129, 0.18); color: #34d399; border: 1px solid rgba(16, 185, 129, 0.35); }}
    .badge-blue {{ background: rgba(56, 189, 248, 0.18); color: #38bdf8; border: 1px solid rgba(56, 189, 248, 0.35); }}
    .badge-amber {{ background: rgba(245, 158, 11, 0.18); color: #fbbf24; border: 1px solid rgba(245, 158, 11, 0.35); }}
    .badge-red {{ background: rgba(239, 68, 68, 0.18); color: #f87171; border: 1px solid rgba(239, 68, 68, 0.35); }}

    /* Right Floating Controls & Active Probe */
    #right-panel {{
      position: absolute;
      top: 86px;
      right: 16px;
      width: 320px;
      display: flex;
      flex-direction: column;
      gap: 12px;
      max-height: calc(100vh - 150px);
      overflow-y: auto;
      padding: 16px;
    }}

    .layer-item {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 8px;
      font-size: 12px;
    }}

    .layer-label {{
      display: flex;
      align-items: center;
      gap: 8px;
      cursor: pointer;
    }}

    .color-dot {{
      width: 10px;
      height: 10px;
      border-radius: 50%;
      display: inline-block;
    }}

    /* Custom Checkbox */
    input[type="checkbox"] {{
      accent-color: #0284c7;
      width: 14px;
      height: 14px;
      cursor: pointer;
    }}

    /* Opacity Slider */
    .slider-container {{
      margin-top: 6px;
      padding: 8px 10px;
      background: rgba(10, 15, 29, 0.6);
      border-radius: 6px;
      display: flex;
      flex-direction: column;
      gap: 4px;
    }}

    .slider-header {{
      display: flex;
      justify-content: space-between;
      font-size: 11px;
      color: var(--text-muted);
    }}

    input[type="range"] {{
      width: 100%;
      height: 4px;
      background: #334155;
      border-radius: 2px;
      outline: none;
      accent-color: #06b6d4;
      cursor: pointer;
    }}

    /* Pixel Probe Telemetry Card */
    #probe-card {{
      border-color: rgba(6, 182, 212, 0.35);
      background: rgba(8, 14, 28, 0.92);
    }}

    #probe-card.active-probe {{
      box-shadow: 0 0 16px rgba(6, 182, 212, 0.25);
    }}

    .probe-prompt {{
      font-size: 11.5px;
      color: var(--text-muted);
      text-align: center;
      padding: 10px 0;
      line-height: 1.4;
    }}

    /* Bottom HUD */
    #bottom-hud {{
      position: absolute;
      bottom: 16px;
      left: 16px;
      right: 16px;
      height: 38px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 0 16px;
      font-size: 11px;
      font-family: var(--font-mono);
      color: var(--text-muted);
    }}

    .hud-left, .hud-right {{
      display: flex;
      align-items: center;
      gap: 16px;
    }}

    .legend-bar {{
      width: 120px;
      height: 8px;
      border-radius: 3px;
      background: linear-gradient(to right, #ffffb2, #fecc5c, #fd8d3c, #f03b20, #bd0026);
      display: inline-block;
      margin: 0 6px;
    }}

    /* Pulse marker animation */
    @keyframes probePulse {{
      0% {{ transform: scale(0.6); opacity: 1; }}
      100% {{ transform: scale(2.2); opacity: 0; }}
    }}
    .probe-marker-pulse {{
      width: 24px;
      height: 24px;
      border: 2px solid #06b6d4;
      border-radius: 50%;
      background: rgba(6, 182, 212, 0.4);
      animation: probePulse 1.8s infinite ease-out;
    }}
    .probe-marker-dot {{
      width: 8px;
      height: 8px;
      background: #00f0ff;
      border-radius: 50%;
      position: absolute;
      top: 8px;
      left: 8px;
      box-shadow: 0 0 8px #00f0ff;
    }}
  </style>
</head>
<body>

  <!-- Fullscreen Map Canvas -->
  <div id="map"></div>

  <!-- Top Floating Header -->
  <div id="top-nav" class="glass-panel">
    <div class="brand-section">
      <span class="brand-badge">RESEARCH GIS</span>
      <div>
        <div class="brand-title">
          Yamuna Basin Flood Risk Intelligence
          <span style="font-size: 11px; font-weight: normal; color: #38bdf8;">· Multi-Temporal Sentinel-1 SAR</span>
        </div>
      </div>
    </div>

    <!-- Reach Switcher -->
    <div class="pill-group">
      <button class="pill-btn active" id="btn-reach-kalpi" onclick="switchReach('kalpi')">
        <span>📍</span> Kalpi Reach (Lower Basin)
      </button>
      <button class="pill-btn" id="btn-reach-agra" onclick="switchReach('agra')">
        <span>📍</span> Agra Pilot (Middle Basin)
      </button>
    </div>

    <!-- Event Comparator Pills -->
    <div class="pill-group">
      <button class="pill-btn active-event" id="ev-all" onclick="setEventFilter('all')">All Overlays</button>
      <button class="pill-btn" id="ev-2023" onclick="setEventFilter('2023')">July 2023 Fluvial</button>
      <button class="pill-btn" id="ev-2022" onclick="setEventFilter('2022')">August 2022 Pluvial</button>
      <button class="pill-btn" id="ev-roads" onclick="setEventFilter('roads')">Road Exposure</button>
    </div>
  </div>

  <!-- Left Analytics Drawer -->
  <div id="left-drawer" class="glass-panel">
    <div class="drawer-header">
      <div class="drawer-title" id="drawer-reach-title">Kalpi Reach Telemetry</div>
      <span class="badge badge-blue" id="drawer-regime-badge">LOWER YAMUNA</span>
    </div>

    <div class="card">
      <div class="card-title">Kalpi model evaluation</div>
      <p>July 2023 ranking score (ROC-AUC) {july['rf_roc_auc']:.4f}.
      Possible new water covered {july['candidate_hectares']:.2f} hectares.</p>
      <p>August 2022 ranking score (ROC-AUC) {august['rf_roc_auc']:.4f}.
      Possible new water covered {august['candidate_hectares']:.2f} hectares.</p>
    </div>
  </div>
  <!-- Right Floating Controls & Active Pixel Probe -->
  <div id="right-panel" class="glass-panel">
    <div class="card-title" style="margin-bottom: 4px;">
      <span>GIS Layers & Symbology</span>
    </div>

    <!-- Layer Checkboxes -->
    <div class="layer-item">
      <label class="layer-label">
        <input type="checkbox" id="chk-rf" checked onchange="toggleLayer('rf', this.checked)">
        <span class="color-dot" style="background: linear-gradient(135deg, #fecc5c, #e11d48);"></span>
        <span>RF Susceptibility Heatmap</span>
      </label>
    </div>

    <!-- Opacity Slider -->
    <div class="slider-container">
      <div class="slider-header">
        <span>Heatmap Opacity</span>
        <span id="opacity-label">75%</span>
      </div>
      <input type="range" id="slider-opacity" min="0" max="100" value="75" oninput="updateOpacity(this.value)">
    </div>

    <div class="layer-item" style="margin-top: 6px;">
      <label class="layer-label">
        <input type="checkbox" id="chk-f23" checked onchange="toggleLayer('f23', this.checked)">
        <span class="color-dot" style="background: #00f0ff; box-shadow: 0 0 6px #00f0ff;"></span>
        <span>July 2023 Fluvial SAR (69.6 ha)</span>
      </label>
    </div>

    <div class="layer-item">
      <label class="layer-label">
        <input type="checkbox" id="chk-f22" checked onchange="toggleLayer('f22', this.checked)">
        <span class="color-dot" style="background: #f59e0b; box-shadow: 0 0 6px #f59e0b;"></span>
        <span>August 2022 Pluvial SAR (79.3 ha)</span>
      </label>
    </div>

    <div class="layer-item">
      <label class="layer-label">
        <input type="checkbox" id="chk-haz" checked onchange="toggleLayer('haz', this.checked)">
        <span class="color-dot" style="background: #ef4444; border: 1px dashed white;"></span>
        <span>High Hazard Critical Zone</span>
      </label>
    </div>

    <div class="layer-item">
      <label class="layer-label">
        <input type="checkbox" id="chk-roads" checked onchange="toggleLayer('roads', this.checked)">
        <span class="color-dot" style="background: #cbd5e1;"></span>
        <span>Surveyed Road Corridors</span>
      </label>
    </div>

    <div class="layer-item">
      <label class="layer-label">
        <input type="checkbox" id="chk-sub" checked onchange="toggleLayer('sub', this.checked)">
        <span class="color-dot" style="background: #f43f5e; box-shadow: 0 0 8px #f43f5e;"></span>
        <span>Hazard-Exposed Roads (1.57 km)</span>
      </label>
    </div>

    <!-- Basemap Switcher -->
    <div class="card-title" style="margin-top: 10px; margin-bottom: 6px;">
      <span>Satellite Basemap</span>
    </div>
    <div class="pill-group" style="width: 100%;">
      <button class="pill-btn active" id="bm-sat" style="flex: 1; justify-content: center;" onclick="setBasemap('sat')">Esri Satellite</button>
      <button class="pill-btn" id="bm-dark" style="flex: 1; justify-content: center;" onclick="setBasemap('dark')">Dark Matter</button>
      <button class="pill-btn" id="bm-osm" style="flex: 1; justify-content: center;" onclick="setBasemap('osm')">OSM Standard</button>
    </div>

    <!-- Pixel Probe Telemetry Card -->
    <div class="card" id="probe-card" style="margin-top: 10px;">
      <div class="card-title">
        <span>🔍 Interactive Pixel Probe</span>
        <span class="badge badge-cyan" id="probe-status-badge">READY</span>
      </div>
      <div id="probe-body">
        <div class="probe-prompt">
          Click anywhere across the river reach to inspect ground elevation, river distance, ML flood susceptibility, and multi-temporal SAR detection.
        </div>
      </div>
    </div>
  </div>

  <!-- Bottom Telemetry HUD -->
  <div id="bottom-hud" class="glass-panel">
    <div class="hud-left">
      <div id="cursor-coords">Cursor: 26.1345° N, 79.7421° E</div>
      <div id="zoom-level">Zoom: 13</div>
    </div>
    <div class="hud-right">
      <div style="display: flex; align-items: center; gap: 4px;">
        <span>Low Risk</span>
        <span class="legend-bar"></span>
        <span>High Risk (1.0)</span>
      </div>
      <div>EPSG:32644 (UTM Zone 44N) · WGS84</div>
    </div>
  </div>

  <script>
    // --- Data Payloads ---
    const kalpiProbe = {k_probe_str};
    const agraProbe = {a_probe_str};
    
    const kalpiBounds = {kalpi_bounds};
    const agraBounds = {agra_bounds};
    
    const kalpiPng = 'data:image/png;base64,{kalpi_png_b64}';
    const agraPng = 'data:image/png;base64,{agra_png_b64}';

    const kalpiF23 = {k_f23_str};
    const kalpiF22 = {k_f22_str};
    const kalpiHaz = {k_haz_str};
    const kalpiRds = {k_rds_str};
    const kalpiExp = {k_exp_str};

    const agraF23 = {a_f23_str};
    const agraRds = {a_rds_str};
    const agraSub = {a_sub_str};

    // --- State Variables ---
    let currentReach = 'kalpi';
    let currentEventFilter = 'all';
    let currentOpacity = 0.75;
    let probeMarker = null;

    // --- Initialize Map ---
    const map = L.map('map', {{
      center: [26.134, 79.748],
      zoom: 13,
      zoomControl: false,
      attributionControl: false
    }});

    L.control.zoom({{ position: 'bottomright' }}).addTo(map);

    // --- Basemaps ---
    const bmEsri = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{{z}}/{{y}}/{{x}}', {{
      maxZoom: 19
    }}).addTo(map);

    const bmDark = L.tileLayer('https://{{s}}.basemaps.cartocdn.com/dark_all/{{z}}/{{x}}/{{y}}{{r}}.png', {{
      maxZoom: 19, subdomains: 'abcd'
    }});

    const bmOSM = L.tileLayer('https://{{s}}.tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png', {{
      maxZoom: 19
    }});

    function setBasemap(type) {{
      map.removeLayer(bmEsri);
      map.removeLayer(bmDark);
      map.removeLayer(bmOSM);
      document.getElementById('bm-sat').classList.remove('active');
      document.getElementById('bm-dark').classList.remove('active');
      document.getElementById('bm-osm').classList.remove('active');

      if (type === 'sat') {{
        bmEsri.addTo(map);
        document.getElementById('bm-sat').classList.add('active');
      }} else if (type === 'dark') {{
        bmDark.addTo(map);
        document.getElementById('bm-dark').classList.add('active');
      }} else {{
        bmOSM.addTo(map);
        document.getElementById('bm-osm').classList.add('active');
      }}
    }}

    // --- Raster Heatmap Overlays ---
    const kalpiOverlay = L.imageOverlay(kalpiPng, kalpiBounds, {{ opacity: currentOpacity }}).addTo(map);
    const agraOverlay = L.imageOverlay(agraPng, agraBounds, {{ opacity: currentOpacity }});

    function updateOpacity(val) {{
      currentOpacity = val / 100.0;
      document.getElementById('opacity-label').innerText = val + '%';
      kalpiOverlay.setOpacity(currentOpacity);
      agraOverlay.setOpacity(currentOpacity);
    }}

    // --- Vector GeoJSON Layers ---
    const f23Style = {{ color: '#00f0ff', weight: 2.2, fillColor: '#00c8ff', fillOpacity: 0.65 }};
    const f22Style = {{ color: '#f59e0b', weight: 2.2, fillColor: '#d97706', fillOpacity: 0.60 }};
    const hazStyle = {{ color: '#ef4444', weight: 1.8, fillColor: '#dc2626', fillOpacity: 0.40, dashArray: '5, 4' }};
    const rdsStyle = {{ color: '#94a3b8', weight: 2.0, opacity: 0.85 }};
    const subStyle = {{ color: '#f43f5e', weight: 4.5, opacity: 0.95, dashArray: '6, 4' }};

    function bindVectorPopup(feat, layer, title) {{
      let html = `<div style="font-size: 12px; line-height: 1.4;">
        <b style="color: #0284c7;">${{title}}</b><br/>`;
      if (feat.properties) {{
        for (let k in feat.properties) {{
          if (['geometry', 'osm_id'].indexOf(k) === -1) {{
            html += `<span style="color: #64748b;">${{k}}:</span> <b>${{feat.properties[k]}}</b><br/>`;
          }}
        }}
      }}
      html += `</div>`;
      layer.bindPopup(html);
    }}

    // Kalpi Vectors
    const lyrKalpiF23 = L.geoJSON(kalpiF23, {{
      style: f23Style,
      onEachFeature: (f, l) => bindVectorPopup(f, l, 'July 2023 SAR Fluvial Inundation')
    }}).addTo(map);

    const lyrKalpiF22 = L.geoJSON(kalpiF22, {{
      style: f22Style,
      onEachFeature: (f, l) => bindVectorPopup(f, l, 'August 2022 SAR Pluvial Inundation')
    }}).addTo(map);

    const lyrKalpiHaz = L.geoJSON(kalpiHaz, {{
      style: hazStyle,
      onEachFeature: (f, l) => bindVectorPopup(f, l, 'Random Forest High-Hazard Critical Zone')
    }}).addTo(map);

    const lyrKalpiRds = L.geoJSON(kalpiRds, {{
      style: rdsStyle,
      onEachFeature: (f, l) => bindVectorPopup(f, l, 'Surveyed Highway Corridor')
    }}).addTo(map);

    const lyrKalpiExp = L.geoJSON(kalpiExp, {{
      style: subStyle,
      onEachFeature: (f, l) => bindVectorPopup(f, l, 'Hazard-Exposed Highway Corridor (NH-27)')
    }}).addTo(map);

    // Agra Vectors
    const lyrAgraF23 = L.geoJSON(agraF23, {{
      style: f23Style,
      onEachFeature: (f, l) => bindVectorPopup(f, l, 'Agra July 2023 SAR Inundation')
    }});

    const lyrAgraRds = L.geoJSON(agraRds, {{
      style: rdsStyle,
      onEachFeature: (f, l) => bindVectorPopup(f, l, 'Agra River Corridor Road Network')
    }});

    const lyrAgraSub = L.geoJSON(agraSub, {{
      style: subStyle,
      onEachFeature: (f, l) => bindVectorPopup(f, l, 'Agra Submerged Arterial (Yamuna Kinara Marg)')
    }});

    // --- Reach Switcher ---
    function switchReach(reach) {{
      currentReach = reach;
      document.getElementById('btn-reach-kalpi').classList.toggle('active', reach === 'kalpi');
      document.getElementById('btn-reach-agra').classList.toggle('active', reach === 'agra');

      if (reach === 'kalpi') {{
        map.flyTo([26.134, 79.748], 13, {{ duration: 1.2 }});
        if (map.hasLayer(agraOverlay)) map.removeLayer(agraOverlay);
        if (map.hasLayer(lyrAgraF23)) map.removeLayer(lyrAgraF23);
        if (map.hasLayer(lyrAgraRds)) map.removeLayer(lyrAgraRds);
        if (map.hasLayer(lyrAgraSub)) map.removeLayer(lyrAgraSub);

        if (document.getElementById('chk-rf').checked) kalpiOverlay.addTo(map);
        if (document.getElementById('chk-f23').checked) lyrKalpiF23.addTo(map);
        if (document.getElementById('chk-f22').checked) lyrKalpiF22.addTo(map);
        if (document.getElementById('chk-haz').checked) lyrKalpiHaz.addTo(map);
        if (document.getElementById('chk-roads').checked) lyrKalpiRds.addTo(map);
        if (document.getElementById('chk-sub').checked) lyrKalpiExp.addTo(map);

        // Update Drawer
        document.getElementById('drawer-reach-title').innerText = 'Kalpi Reach Telemetry';
        document.getElementById('drawer-regime-badge').innerText = 'LOWER YAMUNA';
      }} else {{
        map.flyTo([27.185, 78.035], 12, {{ duration: 1.2 }});
        if (map.hasLayer(kalpiOverlay)) map.removeLayer(kalpiOverlay);
        if (map.hasLayer(lyrKalpiF23)) map.removeLayer(lyrKalpiF23);
        if (map.hasLayer(lyrKalpiF22)) map.removeLayer(lyrKalpiF22);
        if (map.hasLayer(lyrKalpiHaz)) map.removeLayer(lyrKalpiHaz);
        if (map.hasLayer(lyrKalpiRds)) map.removeLayer(lyrKalpiRds);
        if (map.hasLayer(lyrKalpiExp)) map.removeLayer(lyrKalpiExp);

        if (document.getElementById('chk-rf').checked) agraOverlay.addTo(map);
        if (document.getElementById('chk-f23').checked) lyrAgraF23.addTo(map);
        if (document.getElementById('chk-roads').checked) lyrAgraRds.addTo(map);
        if (document.getElementById('chk-sub').checked) lyrAgraSub.addTo(map);

        // Update Drawer
        document.getElementById('drawer-reach-title').innerText = 'Agra Reach Telemetry';
        document.getElementById('drawer-regime-badge').innerText = 'MIDDLE YAMUNA';
      }}
      resetProbePrompt();
    }}

    // --- Layer Toggles ---
    function toggleLayer(layerName, isChecked) {{
      if (layerName === 'rf') {{
        const lyr = currentReach === 'kalpi' ? kalpiOverlay : agraOverlay;
        isChecked ? lyr.addTo(map) : map.removeLayer(lyr);
      }} else if (layerName === 'f23') {{
        const lyr = currentReach === 'kalpi' ? lyrKalpiF23 : lyrAgraF23;
        isChecked ? lyr.addTo(map) : map.removeLayer(lyr);
      }} else if (layerName === 'f22') {{
        if (currentReach === 'kalpi') {{
          isChecked ? lyrKalpiF22.addTo(map) : map.removeLayer(lyrKalpiF22);
        }}
      }} else if (layerName === 'haz') {{
        if (currentReach === 'kalpi') {{
          isChecked ? lyrKalpiHaz.addTo(map) : map.removeLayer(lyrKalpiHaz);
        }}
      }} else if (layerName === 'roads') {{
        const lyr = currentReach === 'kalpi' ? lyrKalpiRds : lyrAgraRds;
        isChecked ? lyr.addTo(map) : map.removeLayer(lyr);
      }} else if (layerName === 'sub') {{
        const lyr = currentReach === 'kalpi' ? lyrKalpiExp : lyrAgraSub;
        isChecked ? lyr.addTo(map) : map.removeLayer(lyr);
      }}
    }}

    // --- Event Filter Pills ---
    function setEventFilter(mode) {{
      currentEventFilter = mode;
      ['ev-all', 'ev-2023', 'ev-2022', 'ev-roads'].forEach(id => {{
        document.getElementById(id).classList.toggle('active-event', id === 'ev-' + mode);
      }});

      if (mode === 'all') {{
        setLayerCheckbox('chk-rf', true);
        setLayerCheckbox('chk-f23', true);
        setLayerCheckbox('chk-f22', true);
        setLayerCheckbox('chk-haz', true);
        setLayerCheckbox('chk-roads', true);
        setLayerCheckbox('chk-sub', true);
      }} else if (mode === '2023') {{
        setLayerCheckbox('chk-rf', false);
        setLayerCheckbox('chk-f23', true);
        setLayerCheckbox('chk-f22', false);
        setLayerCheckbox('chk-haz', false);
        setLayerCheckbox('chk-roads', true);
        setLayerCheckbox('chk-sub', false);
      }} else if (mode === '2022') {{
        setLayerCheckbox('chk-rf', false);
        setLayerCheckbox('chk-f23', false);
        setLayerCheckbox('chk-f22', true);
        setLayerCheckbox('chk-haz', false);
        setLayerCheckbox('chk-roads', true);
        setLayerCheckbox('chk-sub', false);
      }} else if (mode === 'roads') {{
        setLayerCheckbox('chk-rf', true);
        setLayerCheckbox('chk-f23', false);
        setLayerCheckbox('chk-f22', false);
        setLayerCheckbox('chk-haz', true);
        setLayerCheckbox('chk-roads', true);
        setLayerCheckbox('chk-sub', true);
      }}
    }}

    function setLayerCheckbox(chkId, state) {{
      const el = document.getElementById(chkId);
      if (el) {{
        el.checked = state;
        const layerKey = chkId.replace('chk-', '');
        toggleLayer(layerKey, state);
      }}
    }}

    // --- Interactive Pixel Probe Engine ---
    function resetProbePrompt() {{
      if (probeMarker) {{
        map.removeLayer(probeMarker);
        probeMarker = null;
      }}
      document.getElementById('probe-card').classList.remove('active-probe');
      document.getElementById('probe-status-badge').innerText = 'READY';
      document.getElementById('probe-status-badge').className = 'badge badge-cyan';
      document.getElementById('probe-body').innerHTML = `
        <div class="probe-prompt">
          Click anywhere across the river reach to inspect ground elevation, river distance, ML flood susceptibility, and multi-temporal SAR detection.
        </div>`;
    }}

    map.on('mousemove', function(e) {{
      document.getElementById('cursor-coords').innerText = 
        `Cursor: ${{e.latlng.lat.toFixed(4)}}° N, ${{e.latlng.lng.toFixed(4)}}° E`;
    }});

    map.on('zoomend', function() {{
      document.getElementById('zoom-level').innerText = `Zoom: ${{map.getZoom()}}`;
    }});

    // Custom Pulse Icon for Probe Marker
    const probeIcon = L.divIcon({{
      className: '',
      html: '<div class="probe-marker-pulse"><div class="probe-marker-dot"></div></div>',
      iconSize: [24, 24],
      iconAnchor: [12, 12]
    }});

    map.on('click', function(e) {{
      const lat = e.latlng.lat;
      const lon = e.latlng.lng;
      const grid = currentReach === 'kalpi' ? kalpiProbe : agraProbe;
      const b = grid.bounds; // [min_lat, min_lon, max_lat, max_lon]

      if (lat < b[0] || lat > b[2] || lon < b[1] || lon > b[3]) {{
        return; // Outside current study bounding box
      }}

      // Drop pulse marker
      if (probeMarker) map.removeLayer(probeMarker);
      probeMarker = L.marker([lat, lon], {{ icon: probeIcon }}).addTo(map);

      // Compute row and col indices
      const rowNorm = (b[2] - lat) / (b[2] - b[0]);
      const colNorm = (lon - b[1]) / (b[3] - b[1]);
      const r = Math.min(grid.rows - 1, Math.max(0, Math.floor(rowNorm * grid.rows)));
      const c = Math.min(grid.cols - 1, Math.max(0, Math.floor(colNorm * grid.cols)));

      const elev = grid.elevation[r][c];
      const relH = grid.rel_height[r][c];
      const dist = grid.dist[r][c];
      const slope = grid.slope[r][c];
      const prob = grid.prob[r][c];
      const depth = grid.depth[r][c];
      const w23 = grid.water_23[r][c];
      const w22 = grid.water_22 ? grid.water_22[r][c] : 0;

      let hazardBadge = 'badge-green';
      let hazardTier = 'Very Low Risk';
      if (prob >= 0.80) {{ hazardTier = 'Very High Risk'; hazardBadge = 'badge-red'; }}
      else if (prob >= 0.60) {{ hazardTier = 'High Risk'; hazardBadge = 'badge-red'; }}
      else if (prob >= 0.40) {{ hazardTier = 'Moderate Risk'; hazardBadge = 'badge-amber'; }}
      else if (prob >= 0.20) {{ hazardTier = 'Low Risk'; hazardBadge = 'badge-blue'; }}

      document.getElementById('probe-card').classList.add('active-probe');
      document.getElementById('probe-status-badge').innerText = 'PROBED';
      document.getElementById('probe-status-badge').className = 'badge ' + hazardBadge;

      document.getElementById('probe-body').innerHTML = `
        <div style="margin-top: 4px; display: flex; flex-direction: column; gap: 5px;">
          <div class="metric-row">
            <span class="metric-label">Coordinates</span>
            <span class="metric-val" style="font-size: 11px;">${{lat.toFixed(4)}}°N, ${{lon.toFixed(4)}}°E</span>
          </div>
          <div class="metric-row">
            <span class="metric-label">DEM Elevation</span>
            <span class="metric-val">${{elev > -9000 ? elev.toFixed(1) + ' m MSL' : 'NoData'}}</span>
          </div>
          <div class="metric-row">
            <span class="metric-label">River-Relative Height (z_rel)</span>
            <span class="metric-val" style="color: #38bdf8;">${{relH > -9000 ? (relH >= 0 ? '+' : '') + relH.toFixed(1) + ' m' : 'N/A'}}</span>
          </div>
          <div class="metric-row">
            <span class="metric-label">Distance to mapped Yamuna centreline</span>
            <span class="metric-val">${{dist}} m</span>
          </div>
          <div class="metric-row">
            <span class="metric-label">Terrain Slope</span>
            <span class="metric-val">${{slope.toFixed(1)}}°</span>
          </div>
          <div class="metric-row">
            <span class="metric-label">RF Flood Susceptibility</span>
            <span class="badge ${{hazardBadge}}">${{prob.toFixed(3)}} (${{hazardTier}})</span>
          </div>
          <div class="metric-row">
            <span class="metric-label">July 2023 Sentinel-1</span>
            <span class="metric-val" style="color: ${{w23 ? '#00f0ff' : '#94a3b8'}};">
              ${{w23 === 1 ? 'Possible new water' : w23 === 0 ? 'No new water detected' : 'No observation'}}
            </span>
          </div>
          ${{grid.water_22 ? `
          <div class="metric-row">
            <span class="metric-label">August 2022 Sentinel-1</span>
            <span class="metric-val" style="color: ${{w22 ? '#fbbf24' : '#94a3b8'}};">
              ${{w22 === 1 ? 'Possible new water' : w22 === 0 ? 'No new water detected' : 'No observation'}}
            </span>
          </div>` : ''}}
          <div class="metric-row">
            <span class="metric-label">Estimated Water Depth</span>
            <span class="metric-val" style="color: #38bdf8;">${{depth >= 0 ? depth.toFixed(1) + ' m' : 'No estimate'}}</span>
          </div>
        </div>
      `;
    }});
  </script>
</body>
</html>"""

    out_file = root / "interactive_flood_map.html"
    with open(out_file, "w", encoding="utf-8") as f:
        f.write(html_code)
    print(f"\nGenerated publication-grade Web GIS -> {out_file.name} ({out_file.stat().st_size/1024:.1f} KB)")

if __name__ == "__main__":
    main()
