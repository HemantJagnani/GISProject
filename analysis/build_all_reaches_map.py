"""Build the 6-Reach Lower Yamuna Interactive Web GIS Dashboard (interactive_flood_map.html).

Extends the original Agra/Kalpi viewer to all 6 study reaches:
  Agra, Bateshwar, Etawah, Auraiya, Kalpi, and Hamirpur (Yamuna-Betwa confluence).

Features:
- Pure-Python raster PNG overlay generation (no GDAL needed) for both Baseline RF and HAND+Tributary RF
- 6-reach selector, multi-event SAR overlay switcher (2022, 2023, 2024), opacity slider
- Full River Network & Betwa Tributary toggle, OSM Road Exposure toggle, Top 5 km2 Priority toggle
- Live CWC Telemetry & Benchmark HUD
- Click-anywhere Pixel Probe across all 6 reaches (compatible with analysis/check_web_map.py)
"""
from __future__ import annotations

import base64
import io
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.colors as mcolors
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image
from sklearn.ensemble import RandomForestClassifier

from analysis.geo_io import read_geotiff
from analysis.hand_and_tributaries import _load_reach_terrain

ROOT = Path(__file__).resolve().parents[1]

REACH_META = {
    "agra": {
        "title": "Agra (Training Reach)",
        "station": "001-LYDAGRA",
        "events": {
            "2023": {"label": "July 2023 (+5.48m)", "mask": ROOT / "pilot-data/agra-possible-new-water.tif"},
            "2024": {"label": "July 2024 (+0.17m)", "mask": ROOT / "pilot-data/event-2024/agra-possible-new-water.tif"},
        },
        "default_event": "2023",
    },
    "bateshwar": {
        "title": "Bateshwar (Reach 2)",
        "station": "033-LYDAGRA",
        "events": {
            "2023": {"label": "July 2023 (+6.00m)", "mask": ROOT / "reaches/bateshwar/bateshwar-possible-new-water.tif"},
            "2024": {"label": "July 2024 (+0.55m)", "mask": ROOT / "reaches/bateshwar/event-2024/bateshwar-possible-new-water.tif"},
            "2022": {"label": "August 2022 (+0.21m)", "mask": ROOT / "reaches/bateshwar/event-2022/bateshwar-possible-new-water.tif"},
        },
        "default_event": "2023",
    },
    "etawah": {
        "title": "Etawah (Reach 3)",
        "station": "002-LYDAGRA",
        "events": {
            "2023": {"label": "July 2023 (+5.49m)", "mask": ROOT / "reaches/etawah/etawah-possible-new-water.tif"},
        },
        "default_event": "2023",
    },
    "auraiya": {
        "title": "Auraiya (Reach 4)",
        "station": "005-LYDAGRA",
        "events": {
            "2023": {"label": "July 2023 (+1.55m)", "mask": ROOT / "reaches/auraiya/auraiya-possible-new-water.tif"},
            "2022": {"label": "August 2022 (+4.55m)", "mask": ROOT / "reaches/auraiya/event-2022/auraiya-possible-new-water.tif"},
        },
        "default_event": "2023",
    },
    "kalpi": {
        "title": "Kalpi (Primary Holdout)",
        "station": "006-LYDAGR",
        "events": {
            "2023": {"label": "July 2023 (+1.62m)", "mask": ROOT / "regional/kalpi-possible-new-water.tif"},
            "2022": {"label": "August 2022 (+5.25m)", "mask": ROOT / "regional/event-2022/kalpi-possible-new-water.tif"},
        },
        "default_event": "2023",
    },
    "hamirpur": {
        "title": "Hamirpur (Betwa Confluence)",
        "station": "016-LYDAGRA",
        "events": {
            "2022": {"label": "August 2022 (+6.63m)", "mask": ROOT / "reaches/hamirpur/hamirpur-possible-new-water.tif"},
            "2023": {"label": "July 2023 (+1.68m)", "mask": ROOT / "reaches/hamirpur/event-2023/hamirpur-possible-new-water.tif"},
        },
        "default_event": "2022",
    },
}


def array_to_b64_png(arr: np.ndarray, cmap_name: str = "YlOrRd", vmin: float = 0.0, vmax: float = 1.0, alpha: float = 0.78) -> str:
    valid = np.isfinite(arr)
    norm = mcolors.Normalize(vmin=vmin, vmax=vmax, clip=True)
    cmap = plt.get_cmap(cmap_name)
    rgba = (cmap(norm(np.where(valid, arr, 0.0))) * 255).astype(np.uint8)
    rgba[..., 3] = np.where(valid, int(alpha * 255), 0).astype(np.uint8)
    img = Image.fromarray(rgba, mode="RGBA")
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def mask_to_b64_png(mask: np.ndarray, rgba_color: tuple[int, int, int, int] = (56, 189, 248, 215)) -> str:
    rgba = np.zeros((*mask.shape, 4), dtype=np.uint8)
    hit = mask == 1
    rgba[hit] = rgba_color
    img = Image.fromarray(rgba, mode="RGBA")
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def extract_river_geojson(reach: str) -> dict:
    """Return GeoJSON FeatureCollection separating Yamuna mainstem from tributaries (Betwa, Chambal, Sengur)."""
    features = []
    if reach in {"bateshwar", "etawah", "auraiya", "hamirpur"}:
        src = json.loads((ROOT / "reaches" / reach / "river-source.json").read_text(encoding="utf-8"))
        for el in src.get("elements", []):
            tags = el.get("tags", {})
            if tags.get("waterway") == "river" and len(el.get("geometry", [])) >= 2:
                nm = tags.get("name:en") or tags.get("name") or "River"
                is_yamuna = any(tags.get(k, "").strip().casefold() in {"yamuna", "yamuna river", "यमुना", "यमुना नदी"} for k in ("name", "name:en", "name:hi", "official_name"))
                is_betwa = any(tags.get(k, "").strip().casefold() in {"betwa", "betwa river", "बेतवा", "बेतवा नदी"} for k in ("name", "name:en", "name:hi", "official_name"))
                features.append({
                    "type": "Feature",
                    "properties": {"name": nm, "river_role": "yamuna" if is_yamuna else ("betwa" if is_betwa else "tributary")},
                    "geometry": {"type": "LineString", "coordinates": [[round(p["lon"], 5), round(p["lat"], 5)] for p in el["geometry"]]},
                })
    elif reach == "agra":
        gj = json.loads((ROOT / "pilot-data/agra-yamuna-river.geojson").read_text(encoding="utf-8"))
        for f in gj.get("features", []):
            features.append({"type": "Feature", "properties": {"name": "Yamuna", "river_role": "yamuna"}, "geometry": f["geometry"]})
    elif reach == "kalpi":
        gj = json.loads((ROOT / "regional/kalpi-yamuna-distance-reference.geojson").read_text(encoding="utf-8"))
        for f in gj.get("features", []):
            features.append({"type": "Feature", "properties": {"name": "Yamuna", "river_role": "yamuna"}, "geometry": f["geometry"]})
    return {"type": "FeatureCollection", "features": features}


def main() -> Path:
    settings = json.loads((ROOT / "analysis/model-settings.json").read_text())
    rf_params = settings["random_forest"]
    seed = settings["seed"]

    reaches = list(REACH_META.keys())
    terrains = {r: _load_reach_terrain(r) for r in reaches}

    # Train Baseline (3-feat Yamuna) and HAND+Full-River (4-feat) on Agra July 2023
    ta = terrains["agra"]
    ya = read_geotiff(ROOT / "pilot-data/agra-possible-new-water.tif", as_float=False)["array"]
    va = np.isfinite(ta["rel_h_yamuna"]) & np.isfinite(ta["yamuna_dist"]) & np.isfinite(ta["slope"]) & np.isfinite(ta["hand_river"]) & np.isfinite(ta["hand_d8"]) & np.isfinite(ta["dist_full_rivers"]) & np.isin(ya, [0, 1])
    y_tr = (ya[va] == 1).astype(int)

    rf_base = RandomForestClassifier(**rf_params, class_weight="balanced", random_state=seed, n_jobs=-1)
    rf_base.fit(np.column_stack([ta["rel_h_yamuna"][va], np.log1p(np.maximum(ta["yamuna_dist"][va], 0)), np.log1p(np.maximum(ta["slope"][va], 0))]), y_tr)

    rf_hand = RandomForestClassifier(**rf_params, class_weight="balanced", random_state=seed, n_jobs=-1)
    rf_hand.fit(np.column_stack([ta["hand_river"][va], ta["hand_d8"][va], np.log1p(np.maximum(ta["dist_full_rivers"][va], 0)), np.log1p(np.maximum(ta["slope"][va], 0))]), y_tr)

    live_cwc = json.loads((ROOT / "exposure/live_cwc_alert_status.json").read_text()) if (ROOT / "exposure/live_cwc_alert_status.json").exists() else {"stations": {}}
    hand_bench = json.loads((ROOT / "regional/hand_transfer_benchmark.json").read_text()) if (ROOT / "regional/hand_transfer_benchmark.json").exists() else {"evaluations": []}

    reach_payloads = {}
    for reach, meta in REACH_META.items():
        tr = terrains[reach]
        h, w = tr["shape"]
        v = np.isfinite(tr["rel_h_yamuna"]) & np.isfinite(tr["yamuna_dist"]) & np.isfinite(tr["slope"]) & np.isfinite(tr["hand_river"]) & np.isfinite(tr["hand_d8"]) & np.isfinite(tr["dist_full_rivers"])

        p_base = np.full((h, w), np.nan, dtype=np.float32)
        p_hand = np.full((h, w), np.nan, dtype=np.float32)
        p_base[v] = rf_base.predict_proba(np.column_stack([tr["rel_h_yamuna"][v], np.log1p(np.maximum(tr["yamuna_dist"][v], 0)), np.log1p(np.maximum(tr["slope"][v], 0))]))[:, 1]
        p_hand[v] = rf_hand.predict_proba(np.column_stack([tr["hand_river"][v], tr["hand_d8"][v], np.log1p(np.maximum(tr["dist_full_rivers"][v], 0)), np.log1p(np.maximum(tr["slope"][v], 0))]))[:, 1]

        # Build event SAR overlays & probe arrays
        event_layers = {}
        probe_events = {}
        step_y = max(1, h // 60)
        step_x = max(1, w // 60)

        for ev_key, ev_cfg in meta["events"].items():
            mask = read_geotiff(ev_cfg["mask"], as_float=False)["array"]
            pos_count = int((mask == 1).sum())
            bmatch = next(
                (x for x in hand_bench.get("evaluations", []) if x["reach"] == reach and ev_key in x["episode"]),
                None,
            )
            event_layers[ev_key] = {
                "label": ev_cfg["label"],
                "sar_png": mask_to_b64_png(mask),
                "pos_cells": pos_count,
                "pos_ha": round(pos_count * 0.09, 2),
                "metrics": bmatch["models"] if bmatch else None,
            }
            probe_events[ev_key] = mask[::step_y, ::step_x].tolist()

        # Probe grid
        sub_dem = tr["dem"][::step_y, ::step_x]
        sub_rel = tr["rel_h_yamuna"][::step_y, ::step_x]
        sub_hand = tr["hand_river"][::step_y, ::step_x]
        sub_yd = tr["yamuna_dist"][::step_y, ::step_x]
        sub_fd = tr["dist_full_rivers"][::step_y, ::step_x]
        sub_sl = tr["slope"][::step_y, ::step_x]
        sub_pb = p_base[::step_y, ::step_x]
        sub_ph = p_hand[::step_y, ::step_x]

        # Optional roads & priority 5 km2 GeoJSON
        roads_gj = {"type": "FeatureCollection", "features": []}
        if reach == "kalpi" and (ROOT / "regional/kalpi_roads.geojson").exists():
            roads_gj = json.loads((ROOT / "regional/kalpi_roads.geojson").read_text())
        elif reach == "agra" and (ROOT / "pilot-data/agra_roads.geojson").exists():
            roads_gj = json.loads((ROOT / "pilot-data/agra_roads.geojson").read_text())

        prio_path = ROOT / "exposure" / f"priority_5km2_{reach}.geojson"
        prio_gj = json.loads(prio_path.read_text()) if prio_path.exists() else {"type": "FeatureCollection", "features": []}

        cwc_st = live_cwc.get("stations", {}).get(reach, {})
        reach_payloads[reach] = {
            "title": meta["title"],
            "station": meta["station"],
            "bounds": tr["bounds_wgs84"],
            "default_event": meta["default_event"],
            "overlays": {
                "hand_rf": array_to_b64_png(p_hand, "YlOrRd", 0.0, 1.0, 0.78),
                "base_rf": array_to_b64_png(p_base, "YlOrRd", 0.0, 1.0, 0.78),
            },
            "events": event_layers,
            "rivers": extract_river_geojson(reach),
            "roads": roads_gj,
            "priority_5km2": prio_gj,
            "cwc_live": cwc_st.get("telemetry", {}),
            "cwc_alert": cwc_st.get("alert_status", "UNKNOWN"),
            "probe": {
                "bounds": tr["bounds_wgs84"],
                "rows": int(sub_dem.shape[0]),
                "cols": int(sub_dem.shape[1]),
                "elevation": np.round(np.nan_to_num(sub_dem, nan=-9999.0), 1).tolist(),
                "rel_height": np.round(np.nan_to_num(sub_rel, nan=-9999.0), 1).tolist(),
                "hand_river": np.round(np.nan_to_num(sub_hand, nan=-9999.0), 1).tolist(),
                "yamuna_dist": np.round(np.nan_to_num(sub_yd, nan=0.0)).astype(int).tolist(),
                "full_river_dist": np.round(np.nan_to_num(sub_fd, nan=0.0)).astype(int).tolist(),
                "slope": np.round(np.nan_to_num(sub_sl, nan=0.0), 1).tolist(),
                "prob_base": np.round(np.clip(np.nan_to_num(sub_pb, nan=0.0), 0, 1), 3).tolist(),
                "prob_hand": np.round(np.clip(np.nan_to_num(sub_ph, nan=0.0), 0, 1), 3).tolist(),
                "events": probe_events,
            },
        }

    data_json = json.dumps(reach_payloads)
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>Lower Yamuna 6-Reach Flood Atlas · HAND, SAR, CWC Telemetry & Exposure</title>
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
  <style>
    :root {{ --bg:#0a0f1d; --panel:rgba(15,23,42,0.92); --border:rgba(255,255,255,0.1); --cyan:#06b6d4; --text:#f8fafc; --muted:#94a3b8; }}
    * {{ box-sizing:border-box; margin:0; padding:0; font-family:Inter,system-ui,sans-serif; }}
    html,body,#map {{ width:100%; height:100%; background:var(--bg); color:var(--text); overflow:hidden; }}
    .glass {{ background:var(--panel); backdrop-filter:blur(14px); border:1px solid var(--border); border-radius:12px; box-shadow:0 12px 32px rgba(0,0,0,0.55); z-index:1000; }}
    #top-nav {{ position:absolute; top:12px; left:12px; right:12px; padding:10px 16px; display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:10px; }}
    .brand {{ display:flex; align-items:center; gap:10px; font-weight:700; font-size:14px; }}
    .badge {{ background:linear-gradient(135deg,#0284c7,#06b6d4); padding:3px 8px; border-radius:6px; font-size:11px; text-transform:uppercase; }}
    .pills {{ display:flex; flex-wrap:wrap; gap:4px; background:rgba(10,15,29,0.85); padding:3px; border-radius:8px; border:1px solid var(--border); }}
    .pill {{ background:transparent; border:none; color:var(--muted); padding:6px 11px; border-radius:6px; font-size:12px; font-weight:600; cursor:pointer; }}
    .pill:hover {{ color:#fff; background:rgba(255,255,255,0.08); }}
    .pill.active {{ background:#0284c7; color:#fff; }}
    .pill.active-ev {{ background:#4f46e5; color:#fff; }}
    #left-drawer {{ position:absolute; top:76px; left:12px; width:355px; max-height:calc(100vh - 96px); overflow-y:auto; padding:14px; display:flex; flex-direction:column; gap:12px; }}
    .card {{ background:rgba(10,15,29,0.72); border:1px solid rgba(255,255,255,0.07); border-radius:8px; padding:11px; }}
    .card-title {{ font-size:11px; font-weight:700; text-transform:uppercase; letter-spacing:0.06em; color:var(--cyan); margin-bottom:8px; }}
    .row {{ display:flex; justify-content:space-between; font-size:12px; padding:3px 0; border-bottom:1px solid rgba(255,255,255,0.04); }}
    .row:last-child {{ border-bottom:none; }}
    .k {{ color:var(--muted); }}
    .v {{ font-family:ui-monospace,monospace; font-weight:600; }}
    .toggle {{ display:flex; align-items:center; justify-content:space-between; font-size:12px; padding:4px 0; cursor:pointer; }}
    #probe-card {{ position:absolute; bottom:14px; right:14px; width:330px; max-height:60vh; overflow-y:auto; padding:14px; }}
    .status-pill {{ display:inline-block; padding:2px 7px; border-radius:99px; font-size:10px; font-weight:700; background:#065f46; color:#6ee7b7; }}
  </style>
</head>
<body>
  <div id="map"></div>

  <div id="top-nav" class="glass">
    <div class="brand">
      <span class="badge">6-Reach Atlas</span>
      <span>Lower Yamuna Flood Intelligence</span>
    </div>
    <div class="pills" id="reach-pills">
      <button class="pill" id="btn-reach-agra" onclick="switchReach('agra')">Agra</button>
      <button class="pill" id="btn-reach-bateshwar" onclick="switchReach('bateshwar')">Bateshwar</button>
      <button class="pill" id="btn-reach-etawah" onclick="switchReach('etawah')">Etawah</button>
      <button class="pill" id="btn-reach-auraiya" onclick="switchReach('auraiya')">Auraiya</button>
      <button class="pill active" id="btn-reach-kalpi" onclick="switchReach('kalpi')">Kalpi</button>
      <button class="pill" id="btn-reach-hamirpur" onclick="switchReach('hamirpur')">Hamirpur (Betwa)</button>
    </div>
    <div class="pills" id="event-pills"></div>
  </div>

  <div id="left-drawer" class="glass">
    <div class="card">
      <div class="card-title" id="reach-heading">Kalpi (Primary Holdout)</div>
      <div id="cwc-box"></div>
    </div>

    <div class="card">
      <div class="card-title">Model & Layer Controls</div>
      <div class="pills" style="margin-bottom:8px;">
        <button class="pill active" id="btn-mod-hand" onclick="switchModel('hand_rf')">HAND + Tributary RF</button>
        <button class="pill" id="btn-mod-base" onclick="switchModel('base_rf')">Yamuna-Only RF</button>
      </div>
      <label class="toggle"><span>RF Susceptibility Opacity</span><input type="range" id="rng-opacity" min="0" max="1" step="0.05" value="0.78" oninput="updateOpacity(this.value)"></label>
      <label class="toggle"><span>Sentinel-1 SAR Possible New Water</span><input type="checkbox" id="chk-sar" checked onchange="toggleLayers()"></label>
      <label class="toggle"><span>Full River Network & Betwa Tributary</span><input type="checkbox" id="chk-rivers" checked onchange="toggleLayers()"></label>
      <label class="toggle"><span>Top 5 km² Priority Inspection</span><input type="checkbox" id="chk-priority" onchange="toggleLayers()"></label>
      <label class="toggle"><span>OSM Road Network</span><input type="checkbox" id="chk-roads" checked onchange="toggleLayers()"></label>
    </div>

    <div class="card">
      <div class="card-title">Equal-Area 5 km² Benchmark</div>
      <div id="metrics-box"></div>
    </div>
  </div>

  <div id="probe-card" class="glass">
    <div class="card-title">Interactive Pixel Probe (Click Map)</div>
    <div id="probe-body" style="font-size:12px;color:var(--muted);">Click anywhere inside the active reach window to inspect elevation, HAND, river distances, RF scores, and SAR flood labels.</div>
  </div>

<script>
const REACHES = {data_json};

const map = L.map('map', {{ zoomControl: false }}).setView([26.13, 79.75], 13);
L.control.zoom({{ position: 'topright' }}).addTo(map);
L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{{z}}/{{y}}/{{x}}', {{
  attribution: 'Esri World Imagery'
}}).addTo(map);

let currentReach = 'kalpi';
let currentEvent = '2023';
let currentModel = 'hand_rf';
let activeLayers = {{ rf: null, sar: null, rivers: null, roads: null, priority: null }};

function clearLayer(key) {{
  if (activeLayers[key]) {{
    map.removeLayer(activeLayers[key]);
    activeLayers[key] = null;
  }}
}}

function switchModel(mod) {{
  currentModel = mod;
  document.getElementById('btn-mod-hand').classList.toggle('active', mod === 'hand_rf');
  document.getElementById('btn-mod-base').classList.toggle('active', mod === 'base_rf');
  renderOverlays();
}}

function updateOpacity(val) {{
  if (activeLayers.rf) activeLayers.rf.setOpacity(parseFloat(val));
}}

function toggleLayers() {{
  const showSar = document.getElementById('chk-sar').checked;
  const showRiv = document.getElementById('chk-rivers').checked;
  const showRds = document.getElementById('chk-roads').checked;
  const showPri = document.getElementById('chk-priority').checked;

  if (activeLayers.sar) {{ if (showSar) activeLayers.sar.addTo(map); else map.removeLayer(activeLayers.sar); }}
  if (activeLayers.rivers) {{ if (showRiv) activeLayers.rivers.addTo(map); else map.removeLayer(activeLayers.rivers); }}
  if (activeLayers.roads) {{ if (showRds) activeLayers.roads.addTo(map); else map.removeLayer(activeLayers.roads); }}
  if (activeLayers.priority) {{ if (showPri) activeLayers.priority.addTo(map); else map.removeLayer(activeLayers.priority); }}
}}

function switchEvent(evKey) {{
  currentEvent = evKey;
  document.querySelectorAll('#event-pills .pill').forEach(b => b.classList.toggle('active-ev', b.dataset.ev === evKey));
  renderOverlays();
  renderMetrics();
}}

function renderOverlays() {{
  const r = REACHES[currentReach];
  const b = [[r.bounds[0], r.bounds[1]], [r.bounds[2], r.bounds[3]]];
  clearLayer('rf');
  clearLayer('sar');
  const op = parseFloat(document.getElementById('rng-opacity').value);
  activeLayers.rf = L.imageOverlay('data:image/png;base64,' + r.overlays[currentModel], b, {{ opacity: op }}).addTo(map);
  const ev = r.events[currentEvent];
  if (ev) {{
    activeLayers.sar = L.imageOverlay('data:image/png;base64,' + ev.sar_png, b, {{ opacity: 0.9 }});
    if (document.getElementById('chk-sar').checked) activeLayers.sar.addTo(map);
  }}
}}

function renderMetrics() {{
  const r = REACHES[currentReach];
  const ev = r.events[currentEvent];
  if (!ev) return;
  let html = `<div class="row"><span class="k">SAR Positives</span><span class="v">${{ev.pos_cells.toLocaleString()}} (${{ev.pos_ha}} ha)</span></div>`;
  if (ev.metrics) {{
    const m = ev.metrics;
    html += `<div class="row"><span class="k">HAND + Trib RF (5 km²)</span><span class="v">${{m.hand_full_river_rf.hits_5km2}} hits (AUC ${{m.hand_full_river_rf.roc_auc}})</span></div>`;
    html += `<div class="row"><span class="k">Yamuna-Only RF (5 km²)</span><span class="v">${{m.baseline_yamuna_rf.hits_5km2}} hits (AUC ${{m.baseline_yamuna_rf.roc_auc}})</span></div>`;
    html += `<div class="row"><span class="k">Nearest Yamuna (5 km²)</span><span class="v">${{m.nearest_yamuna.hits_5km2}} hits (AUC ${{m.nearest_yamuna.roc_auc}})</span></div>`;
    html += `<div class="row"><span class="k">Nearest Full River</span><span class="v">${{m.nearest_full_rivers.hits_5km2}} hits (AUC ${{m.nearest_full_rivers.roc_auc}})</span></div>`;
  }}
  document.getElementById('metrics-box').innerHTML = html;
}}

function switchReach(reachKey) {{
  currentReach = reachKey;
  document.querySelectorAll('#reach-pills .pill').forEach(b => b.classList.remove('active'));
  document.getElementById('btn-reach-' + reachKey).classList.add('active');

  const r = REACHES[reachKey];
  currentEvent = r.default_event;
  document.getElementById('reach-heading').textContent = `${{r.title}} · ${{r.station}}`;

  // Event pills
  const epBox = document.getElementById('event-pills');
  epBox.innerHTML = Object.entries(r.events).map(([k, v]) =>
    `<button class="pill ${{k===currentEvent?'active-ev':''}}" data-ev="${{k}}" onclick="switchEvent('${{k}}')">${{v.label}}</button>`
  ).join('');

  // CWC telemetry box
  const t = r.cwc_live || {{}};
  document.getElementById('cwc-box').innerHTML = `
    <div class="row"><span class="k">Live CWC Stage</span><span class="v">${{t.latest_level_m ?? '—'}} m <span class="status-pill">${{r.cwc_alert}}</span></span></div>
    <div class="row"><span class="k">24h / 12d Change</span><span class="v">${{t.rise_24h_m ?? '—'}} m / ${{t.rise_12d_m ?? '—'}} m</span></div>
    <div class="row"><span class="k">Latest Obs (IST)</span><span class="v">${{(t.latest_timestamp_ist || '').slice(0,16)}}</span></div>
  `;

  // Vector layers
  clearLayer('rivers'); clearLayer('roads'); clearLayer('priority');
  activeLayers.rivers = L.geoJSON(r.rivers, {{
    style: f => ({{
      color: f.properties.river_role === 'betwa' ? '#f59e0b' : (f.properties.river_role === 'yamuna' ? '#38bdf8' : '#a855f7'),
      weight: f.properties.river_role === 'yamuna' ? 3 : 2.5,
      opacity: 0.9
    }})
  }});
  activeLayers.roads = L.geoJSON(r.roads, {{ style: () => ({{ color: '#94a3b8', weight: 1.4, opacity: 0.75 }}) }});
  activeLayers.priority = L.geoJSON(r.priority_5km2, {{ style: () => ({{ color: '#f43f5e', weight: 1, fillOpacity: 0.28 }}) }});

  renderOverlays();
  toggleLayers();
  renderMetrics();

  map.fitBounds([[r.bounds[0], r.bounds[1]], [r.bounds[2], r.bounds[3]]]);
}}

map.on('click', function(e) {{
  const p = REACHES[currentReach].probe;
  const [minLat, minLon, maxLat, maxLon] = p.bounds;
  const lat = e.latlng.lat, lon = e.latlng.lng;
  if (lat < minLat || lat > maxLat || lon < minLon || lon > maxLon) {{
    document.getElementById('probe-body').innerHTML = 'Outside active reach bounds.';
    return;
  }}
  const row = Math.min(p.rows - 1, Math.max(0, Math.floor((maxLat - lat) / (maxLat - minLat) * p.rows)));
  const col = Math.min(p.cols - 1, Math.max(0, Math.floor((lon - minLon) / (maxLon - minLon) * p.cols)));

  const evRows = Object.entries(REACHES[currentReach].events).map(([ek, evMeta]) => {{
    const val = (p.events[ek] && p.events[ek][row]) ? p.events[ek][row][col] : 0;
    const lbl = val === 1 ? 'POSSIBLE NEW WATER (SAR)' : (val === 255 ? 'Missing Coverage' : 'Dry / Permanent Water (0)');
    return `<div class="row"><span class="k">${{evMeta.label}}</span><span class="v">${{lbl}}</span></div>`;
  }}).join('');

  document.getElementById('probe-body').innerHTML = `
    <div class="row"><span class="k">Coordinates</span><span class="v">${{lat.toFixed(5)}}, ${{lon.toFixed(5)}}</span></div>
    <div class="row"><span class="k">DEM Elevation</span><span class="v">${{p.elevation[row][col]}} m MSL</span></div>
    <div class="row"><span class="k">Rel. Height (Yamuna)</span><span class="v">${{p.rel_height[row][col]}} m</span></div>
    <div class="row"><span class="k">HAND (Nearest River)</span><span class="v">${{p.hand_river[row][col]}} m</span></div>
    <div class="row"><span class="k">Terrain Slope</span><span class="v">${{p.slope[row][col]}}°</span></div>
    <div class="row"><span class="k">Dist (Yamuna / Full)</span><span class="v">${{p.yamuna_dist[row][col]}} m / ${{p.full_river_dist[row][col]}} m</span></div>
    <div class="row"><span class="k">HAND + Trib RF Score</span><span class="v">${{p.prob_hand[row][col]}}</span></div>
    <div class="row"><span class="k">Yamuna-Only RF Score</span><span class="v">${{p.prob_base[row][col]}}</span></div>
    ${{evRows}}
  `;
}});

switchReach('kalpi');
</script>
</body>
</html>
"""
    out_html = ROOT / "interactive_flood_map.html"
    out_html.write_text(html, encoding="utf-8")
    print(f"Built 6-reach interactive_flood_map.html ({out_html.stat().st_size / 1024:.1f} KB)")
    return out_html


if __name__ == "__main__":
    main()
