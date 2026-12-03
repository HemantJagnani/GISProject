import { useEffect, useRef } from 'react';
import L from 'leaflet';
import type { BasemapKey, ModelOverlayKey, ProbeResult, ReachPayload } from '../types/flood';

interface FloodMapProps {
  reach: ReachPayload | null;
  currentEvent: string;
  currentModel: ModelOverlayKey;
  basemap: BasemapKey;
  opacity: number;
  layers: {
    sar: boolean;
    rivers: boolean;
    priority: boolean;
    roads: boolean;
    facilities: boolean;
  };
  stageEnabled: boolean;
  stageIndex: number;
  onProbe: (res: ProbeResult) => void;
}

const BASEMAP_URLS: Record<BasemapKey, { url: string; attr: string; className?: string }> = {
  sat: {
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
    attr: 'Esri World Imagery',
  },
  osm: {
    url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
    attr: 'OpenStreetMap',
  },
  dark: {
    url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
    attr: 'OpenStreetMap (Dark)',
    className: 'dark-basemap-tiles',
  },
};

export function FloodMap({
  reach,
  currentEvent,
  currentModel,
  basemap,
  opacity,
  layers,
  stageEnabled,
  stageIndex,
  onProbe,
}: FloodMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const tileRef = useRef<L.TileLayer | null>(null);
  const overlayRef = useRef<L.ImageOverlay | null>(null);
  const sarRef = useRef<L.ImageOverlay | null>(null);
  const stageRef = useRef<L.ImageOverlay | null>(null);
  const vectorsRef = useRef<{
    rivers?: L.GeoJSON;
    roads?: L.GeoJSON;
    subRoads?: L.GeoJSON;
    priority?: L.GeoJSON;
    facilities?: L.LayerGroup;
  }>({});
  const reachRef = useRef<ReachPayload | null>(null);
  const onProbeRef = useRef(onProbe);

  reachRef.current = reach;
  onProbeRef.current = onProbe;

  // Initialize Leaflet map once
  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = L.map(containerRef.current, { zoomControl: false }).setView([26.13, 79.75], 13);
    L.control.zoom({ position: 'topright' }).addTo(map);
    const tl = L.tileLayer(BASEMAP_URLS.sat.url, { attribution: BASEMAP_URLS.sat.attr }).addTo(map);
    tileRef.current = tl;
    mapRef.current = map;

    map.on('click', (e: L.LeafletMouseEvent) => {
      const activeReach = reachRef.current;
      if (!activeReach) return;
      const p = activeReach.probe;
      const [minLat, minLon, maxLat, maxLon] = p.bounds;
      const lat = e.latlng.lat;
      const lon = e.latlng.lng;
      if (lat < minLat || lat > maxLat || lon < minLon || lon > maxLon) {
        onProbeRef.current({ lat, lon, outside: true });
        return;
      }
      const row = Math.min(
        p.rows - 1,
        Math.max(0, Math.floor(((maxLat - lat) / (maxLat - minLat)) * p.rows))
      );
      const col = Math.min(
        p.cols - 1,
        Math.max(0, Math.floor(((lon - minLon) / (maxLon - minLon)) * p.cols))
      );

      const evRows = Object.entries(activeReach.events).map(([ek, evMeta]) => {
        const val = p.events[ek]?.[row]?.[col] ?? 0;
        const status =
          val === 1
            ? 'POSSIBLE NEW WATER (SAR)'
            : val === 255
            ? 'Missing Coverage'
            : 'Dry / Permanent Water (0)';
        return { label: evMeta.label, status };
      });

      onProbeRef.current({
        lat,
        lon,
        elevation: p.elevation[row][col],
        rel_height: p.rel_height[row][col],
        hand_river: p.hand_river[row][col],
        tpi_150: p.tpi_150[row][col],
        slope: p.slope[row][col],
        yamuna_dist: p.yamuna_dist[row][col],
        full_river_dist: p.full_river_dist[row][col],
        prob_morph: p.prob_morph[row][col],
        prob_hand: p.prob_hand[row][col],
        prob_base: p.prob_base[row][col],
        ahp_tier: p.ahp_tier ? p.ahp_tier[row][col] : null,
        depth_m: p.depth_m ? p.depth_m[row][col] : null,
        events: evRows,
      });
    });

    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // Switch basemap
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (tileRef.current) map.removeLayer(tileRef.current);
    const cfg = BASEMAP_URLS[basemap];
    const tl = L.tileLayer(cfg.url, {
      attribution: cfg.attr,
      className: cfg.className ?? '',
    }).addTo(map);
    tl.bringToBack();
    tileRef.current = tl;
  }, [basemap]);

  // Fit bounds & build vector layers on reach change
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !reach) return;

    Object.values(vectorsRef.current).forEach((lyr) => {
      if (lyr && map.hasLayer(lyr)) map.removeLayer(lyr);
    });
    vectorsRef.current = {};

    vectorsRef.current.rivers = L.geoJSON(reach.rivers, {
      style: (f) => {
        const role = f?.properties?.river_role;
        return {
          color: role === 'betwa' ? '#f59e0b' : role === 'yamuna' ? '#38bdf8' : '#a855f7',
          weight: role === 'yamuna' ? 3 : 2.5,
          opacity: 0.9,
        };
      },
    });
    vectorsRef.current.roads = L.geoJSON(reach.roads, {
      style: () => ({ color: '#94a3b8', weight: 1.4, opacity: 0.75 }),
    });
    vectorsRef.current.subRoads = L.geoJSON(reach.submerged_roads, {
      style: () => ({ color: '#f43f5e', weight: 4.0, opacity: 0.95 }),
    });
    vectorsRef.current.priority = L.geoJSON(reach.priority_5km2, {
      style: () => ({ color: '#f43f5e', weight: 1, fillOpacity: 0.28 }),
    });

    const escapeHtml = (s: string) =>
      s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

    const markers = reach.facilities.map((f) => {
      const isMed = /hospital|clinic|doctors|pharmacy/.test(f.category);
      const isEdu = /school|college|university/.test(f.category);
      const col = isMed ? '#ef4444' : isEdu ? '#f59e0b' : '#38bdf8';
      const marker = L.circleMarker([f.lat, f.lon], {
        radius: 5,
        color: '#0f172a',
        weight: 1.2,
        fillColor: col,
        fillOpacity: 0.95,
      });
      marker.bindPopup(
        `<b>${escapeHtml(f.name)}</b><br>Type: ${escapeHtml(f.category)}<br>SAR 2023: ${f.sar_hit ? 'YES' : 'No'} | Top-5km²: ${f.top5_hit ? 'YES' : 'No'}${f.ahp_tier ? ` | AHP Tier: ${f.ahp_tier}` : ''}`
      );
      return marker;
    });
    vectorsRef.current.facilities = L.layerGroup(markers);

    const b: L.LatLngBoundsExpression = [
      [reach.bounds[0], reach.bounds[1]],
      [reach.bounds[2], reach.bounds[3]],
    ];
    map.fitBounds(b);
  }, [reach]);

  // Toggle vector visibility
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !reach) return;
    const v = vectorsRef.current;
    const sync = (lyr: L.Layer | undefined, show: boolean) => {
      if (!lyr) return;
      if (show && !map.hasLayer(lyr)) lyr.addTo(map);
      if (!show && map.hasLayer(lyr)) map.removeLayer(lyr);
    };
    sync(v.rivers, layers.rivers);
    sync(v.roads, layers.roads);
    sync(v.subRoads, layers.roads);
    sync(v.priority, layers.priority);
    sync(v.facilities, layers.facilities);
  }, [reach, layers]);

  // Render model raster overlay & SAR overlay
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !reach) return;

    if (overlayRef.current) {
      map.removeLayer(overlayRef.current);
      overlayRef.current = null;
    }
    if (sarRef.current) {
      map.removeLayer(sarRef.current);
      sarRef.current = null;
    }

    const b: L.LatLngBoundsExpression = [
      [reach.bounds[0], reach.bounds[1]],
      [reach.bounds[2], reach.bounds[3]],
    ];
    const url = reach.overlays[currentModel] || reach.overlays.morph_ens;
    if (url) {
      overlayRef.current = L.imageOverlay(url, b, { opacity }).addTo(map);
    }

    const ev = reach.events[currentEvent];
    if (ev && layers.sar) {
      sarRef.current = L.imageOverlay(ev.sar_png, b, { opacity: 0.9 }).addTo(map);
    }
    if (stageRef.current) {
      stageRef.current.bringToFront();
    }
  }, [reach, currentModel, currentEvent, layers.sar]);

  // Update opacity without recreating overlay
  useEffect(() => {
    if (overlayRef.current) overlayRef.current.setOpacity(opacity);
  }, [opacity]);

  // Kalpi stage simulator overlay
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (stageRef.current) {
      map.removeLayer(stageRef.current);
      stageRef.current = null;
    }
    if (reach?.stage_sim && stageEnabled) {
      const fr = reach.stage_sim.frames[stageIndex];
      if (fr) {
        const b: L.LatLngBoundsExpression = [
          [reach.bounds[0], reach.bounds[1]],
          [reach.bounds[2], reach.bounds[3]],
        ];
        stageRef.current = L.imageOverlay(fr.mask_png, b, { opacity: 0.85 }).addTo(map);
      }
    }
  }, [reach, stageEnabled, stageIndex]);

  return <div ref={containerRef} className="map-container" />;
}
