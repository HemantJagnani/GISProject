import { useEffect, useMemo, useRef, useState } from 'react';
import L from 'leaflet';
import { Layers, LocateFixed } from 'lucide-react';
import { BASEMAPS } from '../../data/catalog';
import { wgs84ToUtm44n } from '../../lib/crs';
import { createClusterIcon, createSymbolIcon } from '../../lib/mapSymbols';
import { clusterFacilitiesForZoom } from '../../lib/markerCluster';
import { getFacilityGroup } from '../../lib/selectors';
import type {
  AccessStage,
  BasemapKey,
  CandidateAccess,
  ExerciseRouting,
  InspectionSite,
  ModelOverlayKey,
  ProbeResult,
  ReachPayload,
  SiteAnalysisGeometry,
} from '../../types/flood';
import { MapLegend } from './MapLegend';
import { PixelProbePanel } from './PixelProbePanel';

export type FacilityFilter = 'all' | 'medical' | 'education' | 'civic';

export interface LocalAssetMarker {
  id: string;
  name: string;
  kind: 'Shelter' | 'Embankment' | 'Drainage crossing';
  center: [number, number];
  source: string;
  checkedOn: string;
  status: string;
}

interface FloodMapProps {
  reach: ReachPayload | null;
  currentEvent: string;
  currentModel: ModelOverlayKey;
  basemap: BasemapKey;
  onSelectBasemap: (bm: BasemapKey) => void;
  opacity: number;
  layers: {
    sar: boolean;
    rivers: boolean;
    priority: boolean;
    roads: boolean;
    facilities: boolean;
  };
  facilityFilter?: FacilityFilter;
  showModel: boolean;
  stageEnabled?: boolean;
  stageIndex?: number;
  allowProbe?: boolean;
  showModelScoresInProbe?: boolean;
  inspectionSite?: InspectionSite;
  inspectionRadiusM?: number;
  siteGeometry?: SiteAnalysisGeometry | null;
  allSites?: InspectionSite[];
  onSelectSite?: (siteId: string) => void;
  routeDestination?: { label: string; center: [number, number] } | null;
  localAssets?: LocalAssetMarker[];
  accessRouting?: ExerciseRouting;
  accessStage?: AccessStage | null;
  candidateAccess?: CandidateAccess | null;
  assetFocus?: { name: string; center: [number, number] } | null;
}

export function FloodMap({
  reach,
  currentEvent,
  currentModel,
  basemap,
  onSelectBasemap,
  opacity,
  layers,
  facilityFilter = 'all',
  showModel,
  stageEnabled = false,
  stageIndex = 0,
  allowProbe = true,
  showModelScoresInProbe = true,
  inspectionSite,
  inspectionRadiusM,
  siteGeometry = null,
  allSites = [],
  onSelectSite,
  routeDestination = null,
  localAssets = [],
  accessRouting,
  accessStage = null,
  candidateAccess = null,
  assetFocus = null,
}: FloodMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const tileRef = useRef<L.TileLayer | null>(null);
  const overlayRef = useRef<L.ImageOverlay | null>(null);
  const sarRef = useRef<L.ImageOverlay | null>(null);
  const stageRef = useRef<L.ImageOverlay | null>(null);
  const probePinRef = useRef<L.CircleMarker | null>(null);
  const lastFittedReachRef = useRef<string | null>(null);
  const wasSubFocusedRef = useRef(false);

  const [inspectorOpen, setInspectorOpen] = useState(false);
  const [probeResult, setProbeResult] = useState<ProbeResult | null>(null);
  const [mapZoom, setMapZoom] = useState(12);
  const [hasClusteredFacilities, setHasClusteredFacilities] = useState(false);

  const vectorsRef = useRef<{
    rivers?: L.GeoJSON;
    roads?: L.GeoJSON;
    subRoads?: L.GeoJSON;
    priority?: L.GeoJSON;
    utmOutline?: L.Polygon;
    facilities?: L.LayerGroup;
  }>({});

  const reachRef = useRef<ReachPayload | null>(null);
  const inspectorOpenRef = useRef(inspectorOpen);
  const onSelectSiteRef = useRef(onSelectSite);
  reachRef.current = reach;
  inspectorOpenRef.current = inspectorOpen;
  onSelectSiteRef.current = onSelectSite;

  useEffect(() => {
    setProbeResult(null);
  }, [reach?.key]);

  // Initialize Leaflet map + scale bar
  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = L.map(containerRef.current, { zoomControl: false }).setView([26.13, 79.75], 12);
    L.control.zoom({ position: 'topright' }).addTo(map);
    L.control.scale({ position: 'bottomleft', imperial: false, maxWidth: 120 }).addTo(map);

    const cfg = BASEMAPS[0];
    const tl = L.tileLayer(cfg.url, { attribution: cfg.attribution }).addTo(map);
    tileRef.current = tl;
    mapRef.current = map;
    setMapZoom(map.getZoom());

    const handleZoom = () => setMapZoom(map.getZoom());
    map.on('zoomend', handleZoom);

    const resize = new ResizeObserver(() => {
      map.invalidateSize({ pan: false });
    });
    resize.observe(containerRef.current);

    map.on('click', (e: L.LeafletMouseEvent) => {
      if (!inspectorOpenRef.current) return;
      const activeReach = reachRef.current;
      if (!activeReach) return;
      const p = activeReach.probe;
      const lat = e.latlng.lat;
      const lon = e.latlng.lng;

      let row = -1;
      let col = -1;

      if (p.geotransform && p.step_y && p.step_x && p.full_rows && p.full_cols) {
        // Exact inverse projection WGS84 -> EPSG:32644 pixel index matching GeoTIFF cell centers
        const [x0, dx, , y0, , dy] = p.geotransform;
        const [east, north] = wgs84ToUtm44n(lon, lat);
        const fullCol = Math.floor((east - x0) / dx);
        const fullRow = Math.floor((north - y0) / dy);
        if (fullRow < 0 || fullRow >= p.full_rows || fullCol < 0 || fullCol >= p.full_cols) {
          setProbeResult({ lat, lon, outside: true });
          return;
        }
        row = Math.min(p.rows - 1, Math.max(0, Math.floor(fullRow / p.step_y)));
        col = Math.min(p.cols - 1, Math.max(0, Math.floor(fullCol / p.step_x)));
      } else {
        const [minLat, minLon, maxLat, maxLon] = p.bounds;
        if (lat < minLat || lat > maxLat || lon < minLon || lon > maxLon) {
          setProbeResult({ lat, lon, outside: true });
          return;
        }
        row = Math.min(p.rows - 1, Math.max(0, Math.floor(((maxLat - lat) / (maxLat - minLat)) * p.rows)));
        col = Math.min(p.cols - 1, Math.max(0, Math.floor(((lon - minLon) / (maxLon - minLon)) * p.cols)));
      }

      const evRows = Object.entries(activeReach.events).map(([ek, evMeta]) => {
        const val = p.events[ek]?.[row]?.[col] ?? 255;
        const status =
          val === 1
            ? 'Possible new water'
            : val === 255
            ? 'Missing coverage'
            : 'No change / perm.';
        return { label: evMeta.label, status, code: val };
      });

      setProbeResult({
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
      map.off('zoomend', handleZoom);
      resize.disconnect();
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // Switch basemap
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (tileRef.current) map.removeLayer(tileRef.current);
    const cfg = BASEMAPS.find((b) => b.key === basemap) ?? BASEMAPS[0];
    const tl = L.tileLayer(cfg.url, {
      attribution: cfg.attribution,
      className: cfg.className ?? '',
    }).addTo(map);
    tl.bringToBack();
    tileRef.current = tl;
  }, [basemap]);

  // Build static vector layers (rivers, restrained roads, priority, utm_outline) & fit reach once per reach
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !reach) return;

    (['rivers', 'roads', 'subRoads', 'priority', 'utmOutline'] as const).forEach((k) => {
      const lyr = vectorsRef.current[k];
      if (lyr && map.hasLayer(lyr)) map.removeLayer(lyr);
    });

    vectorsRef.current.rivers = L.geoJSON(reach.rivers, {
      interactive: false,
      style: (f) => {
        const role = f?.properties?.river_role;
        return {
          color: role === 'betwa' ? '#b45309' : role === 'yamuna' ? '#0284c7' : '#6d28d9',
          weight: role === 'yamuna' ? 2.2 : 2.0,
          opacity: 0.78,
        };
      },
    });
    vectorsRef.current.roads = L.geoJSON(reach.roads, {
      interactive: false,
      style: () => ({ color: '#475569', weight: 1.15, opacity: 0.62 }),
    });
    vectorsRef.current.subRoads = L.geoJSON(reach.submerged_roads, {
      interactive: false,
      style: () => ({ color: '#dc2626', weight: 3.4, opacity: 0.92 }),
    });
    vectorsRef.current.priority = L.geoJSON(reach.priority_5km2, {
      interactive: false,
      style: () => ({ color: '#be123c', weight: 1, fillOpacity: 0.24 }),
    });

    if (reach.utm_outline && reach.utm_outline.length >= 4) {
      vectorsRef.current.utmOutline = L.polygon(reach.utm_outline, {
        interactive: false,
        color: '#334155',
        weight: 1,
        dashArray: '4 6',
        opacity: 0.48,
        fill: false,
      });
    } else {
      vectorsRef.current.utmOutline = undefined;
    }

    if (lastFittedReachRef.current !== reach.key) {
      lastFittedReachRef.current = reach.key;
      map.stop();
      map.invalidateSize({ pan: false });
      const b: L.LatLngBoundsExpression = [
        [reach.bounds[0], reach.bounds[1]],
        [reach.bounds[2], reach.bounds[3]],
      ];
      map.fitBounds(b, { padding: [18, 18], animate: false });
    }
  }, [reach]);

  // Toggle static vector layers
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
    sync(v.subRoads, layers.roads && currentEvent === '2023');
    sync(v.priority, layers.priority);
    sync(v.utmOutline, showModel || layers.sar || stageEnabled);
  }, [reach, layers, currentEvent, showModel, stageEnabled]);

  // Zoom-aware Facility Clustering & SVG Symbol Markers
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (vectorsRef.current.facilities) {
      map.removeLayer(vectorsRef.current.facilities);
      vectorsRef.current.facilities = undefined;
    }
    if (!reach || !layers.facilities || !reach.facilities.length) {
      setHasClusteredFacilities(false);
      return;
    }

    const visibleFacilities =
      facilityFilter === 'all'
        ? reach.facilities
        : reach.facilities.filter((f) => getFacilityGroup(f.category) === facilityFilter);

    const { singles, clusters } = clusterFacilitiesForZoom(map, visibleFacilities, mapZoom);
    setHasClusteredFacilities(clusters.length > 0);

    const escapeHtml = (s: string) =>
      s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

    const groupLayers: L.Layer[] = [];

    for (const c of clusters) {
      const m = L.marker([c.lat, c.lon], { icon: createClusterIcon(c.items.length) });
      const summary = [
        c.counts.medical ? `${c.counts.medical} medical` : '',
        c.counts.education ? `${c.counts.education} education` : '',
        c.counts.civic ? `${c.counts.civic} civic` : '',
      ]
        .filter(Boolean)
        .join(', ');
      m.bindTooltip(`${c.items.length} facilities (${summary}) — click to expand`, { direction: 'top' });
      m.on('click', () => {
        map.flyToBounds(c.bounds, { padding: [36, 36], maxZoom: 16 });
      });
      groupLayers.push(m);
    }

    for (const f of singles) {
      const grp = getFacilityGroup(f.category);
      const m = L.marker([f.lat, f.lon], { icon: createSymbolIcon(grp, f.name) });
      m.bindPopup(
        `<div style="font-family:Source Sans 3,sans-serif;font-size:13px;line-height:1.45;">
          <strong>${escapeHtml(f.name)}</strong><br/>
          Category: ${escapeHtml(f.category)}<br/>
          SAR Jul 2023 overlap: ${f.sar_hit ? 'Yes' : 'No'}<br/>
          Top 5 km² Ensemble: ${f.top5_hit ? 'Yes' : 'No'}
          ${f.ahp_tier ? `<br/>AHP Tier: ${f.ahp_tier} / 5` : ''}
        </div>`
      );
      groupLayers.push(m);
    }

    vectorsRef.current.facilities = L.layerGroup(groupLayers).addTo(map);
  }, [reach, layers.facilities, facilityFilter, mapZoom]);

  // Neighboring Queue Settlements at zoom >= 12 (unobtrusive selectable cartographic symbols)
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !allSites.length || mapZoom < 12) return;
    const markers = allSites
      .filter((s) => s.id !== inspectionSite?.id)
      .map((s) => {
        const iconKind = s.kind === 'Access checkpoint' ? 'roadCheckpoint' : 'settlement';
        const m = L.marker(s.center, { icon: createSymbolIcon(iconKind, s.name) });
        m.bindTooltip(`${s.name} (${s.radar_cells} detections)`, { direction: 'top' });
        if (onSelectSiteRef.current) {
          m.on('click', () => onSelectSiteRef.current?.(s.id));
        }
        return m;
      });
    const grp = L.layerGroup(markers).addTo(map);
    return () => {
      grp.remove();
    };
  }, [allSites, inspectionSite?.id, mapZoom]);

  // Exact UTM-44N 500 m Inspection Boundary + Observed vs Unobserved Sectors
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !inspectionSite || !inspectionRadiusM) return;

    const layersList: L.Layer[] = [];

    let boundaryBoundsLayer: L.Layer;
    if (siteGeometry?.search_circle) {
      const boundary = L.geoJSON(siteGeometry.search_circle, {
        style: {
          color: '#182c3b',
          weight: 1.8,
          dashArray: '5 4',
          fillColor: '#286c70',
          fillOpacity: 0.04,
        },
      });
      boundary.bindTooltip(
        `${inspectionRadiusM} m inspection radius (~${(siteGeometry.circle_utm_area_m2 / 10000).toFixed(2)} ha · ${siteGeometry.observed_pct}% radar observed)`,
        { sticky: true }
      );
      layersList.push(boundary);
      boundaryBoundsLayer = boundary;

      if (siteGeometry.is_partial_coverage && siteGeometry.unobserved_region) {
        const unobsLayer = L.geoJSON(siteGeometry.unobserved_region, {
          style: {
            color: '#53616e',
            weight: 1.2,
            dashArray: '2 4',
            fillColor: '#697682',
            fillOpacity: 0.30,
          },
        });
        unobsLayer.bindTooltip(
          `Unobserved / outside radar swath (${(100 - siteGeometry.observed_pct).toFixed(1)}% of search circle — NOT confirmed dry)`,
          { sticky: true }
        );
        layersList.push(unobsLayer);
      }
    } else {
      const fallbackCircle = L.circle(inspectionSite.center, {
        radius: inspectionRadiusM,
        color: '#182c3b',
        weight: 1.8,
        dashArray: '5 4',
        fillColor: '#286c70',
        fillOpacity: 0.04,
      });
      fallbackCircle.bindTooltip(`${inspectionRadiusM} m inspection radius`, { sticky: true });
      layersList.push(fallbackCircle);
      boundaryBoundsLayer = fallbackCircle;
    }

    const access = L.geoJSON(inspectionSite.access_roads, {
      interactive: false,
      style: { color: '#b45309', weight: 2.8, opacity: 0.85 },
    });
    const overlap = L.geoJSON(inspectionSite.road_water_overlap, {
      interactive: false,
      style: { color: '#dc2626', weight: 4.5 },
    });

    const centerMarker = L.marker(inspectionSite.center, {
      icon: createSymbolIcon(
        inspectionSite.kind === 'Access checkpoint' ? 'roadCheckpoint' : 'settlementSelected',
        inspectionSite.name
      ),
      zIndexOffset: 500,
    });
    const labelSpan = document.createElement('span');
    labelSpan.textContent = inspectionSite.name;
    centerMarker.bindTooltip(labelSpan, { permanent: true, direction: 'top', offset: [0, -10] });

    layersList.push(access, overlap, centerMarker);

    const highlight = L.layerGroup(layersList).addTo(map);
    const bounds = (boundaryBoundsLayer as L.FeatureGroup | L.Circle).getBounds();
    if (bounds.isValid()) {
      map.stop();
      map.fitBounds(bounds.pad(0.28), { maxZoom: 15, animate: false });
    }
    return () => {
      highlight.remove();
    };
  }, [inspectionSite, inspectionRadiusM, siteGeometry]);

  // Imported Local Assets / Shelters / Protection Works (visually distinguished as unverified)
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !localAssets.length) return;
    const escapeHtml = (s: string) =>
      s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
    const markers = localAssets.map((a) => {
      const sym =
        a.kind === 'Embankment'
          ? 'embankment'
          : a.kind === 'Drainage crossing'
          ? 'drainage'
          : 'shelterUnverified';
      const m = L.marker(a.center, { icon: createSymbolIcon(sym, a.name), zIndexOffset: 300 });
      m.bindPopup(
        `<div style="font-family:Source Sans 3,sans-serif;font-size:13px;line-height:1.45;">
          <strong>${escapeHtml(a.name)}</strong><br/>
          <em>Unverified local JSON import (${escapeHtml(a.kind)})</em><br/>
          Source: ${escapeHtml(a.source)}<br/>
          Checked: ${escapeHtml(a.checkedOn)} · ${escapeHtml(a.status)}
        </div>`
      );
      m.bindTooltip(`${a.name} (${a.kind} · unverified)`, { direction: 'top' });
      return m;
    });
    const grp = L.layerGroup(markers).addTo(map);
    return () => {
      grp.remove();
    };
  }, [localAssets]);

  // Kalpi Tehsil stage-severance scenario route
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !accessRouting) return;
    const gaps = L.geoJSON(accessRouting.network_gaps, {
      interactive: false,
      style: { color: '#d97706', weight: 2.8, dashArray: '6 6' },
    });
    const reference = L.geoJSON(accessRouting.baseline_route, {
      interactive: false,
      style: { color: '#475569', weight: 2.8, opacity: 0.72 },
    });
    const blocked = L.geoJSON(accessRouting.baseline_route, {
      filter: (feature) =>
        accessStage !== null && feature.properties.blocked_from_m <= accessStage.gauge_stage_m,
      interactive: false,
      style: { color: '#dc2626', weight: 4.5 },
    });
    const available = L.geoJSON(accessStage ? accessStage.route : accessRouting.baseline_route, {
      interactive: false,
      style: { color: '#0d9488', weight: 4.0 },
    });
    const layer = L.featureGroup([reference, blocked, available, gaps]).addTo(map);
    const bounds = layer.getBounds();
    if (bounds.isValid()) {
      map.stop();
      map.fitBounds(bounds.pad(0.14), { maxZoom: 15, animate: false });
    }
    return () => {
      layer.remove();
    };
  }, [accessRouting, accessStage]);

  // Candidate point-to-point access comparison + destination checkpoint symbol
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !candidateAccess) return;
    const parts: L.Layer[] = [
      L.polyline(candidateAccess.baseline?.lines ?? [], { color: '#475569', weight: 4.5, opacity: 0.72 }),
      L.polyline(candidateAccess.avoidingRadar?.lines ?? [], { color: '#0d9488', weight: 3.8 }),
      L.polyline(candidateAccess.gaps, { color: '#d97706', weight: 3.2, dashArray: '6 6' }),
    ];
    if (routeDestination) {
      const destMarker = L.marker(routeDestination.center, {
        icon: createSymbolIcon('roadCheckpoint', routeDestination.label),
        zIndexOffset: 450,
      }).bindTooltip(`Destination: ${routeDestination.label}`, { direction: 'top' });
      parts.push(destMarker);
    }
    const layer = L.featureGroup(parts).addTo(map);
    const bounds = layer.getBounds();
    if (bounds.isValid()) {
      map.stop();
      map.fitBounds(bounds.pad(0.16), { maxZoom: 15, animate: false });
    }
    return () => {
      layer.remove();
    };
  }, [candidateAccess, routeDestination]);

  // Center map on focused imported local asset
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !assetFocus) return;
    map.setView(assetFocus.center, 15);
  }, [assetFocus]);

  // Raster overlay & Sentinel-1 SAR change layer
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    if (overlayRef.current) {
      map.removeLayer(overlayRef.current);
      overlayRef.current = null;
    }
    if (sarRef.current) {
      map.removeLayer(sarRef.current);
      sarRef.current = null;
    }
    if (!reach) return;

    const b: L.LatLngBoundsExpression = [
      [reach.bounds[0], reach.bounds[1]],
      [reach.bounds[2], reach.bounds[3]],
    ];
    const url = reach.overlays[currentModel] || reach.overlays.morph_ens;
    if (url && showModel) {
      overlayRef.current = L.imageOverlay(url, b, { opacity }).addTo(map);
    }

    const ev = reach.events[currentEvent];
    if (ev && layers.sar) {
      sarRef.current = L.imageOverlay(ev.sar_png, b, { opacity: 0.9 }).addTo(map);
    }
    if (stageRef.current) {
      stageRef.current.bringToFront();
    }
  }, [reach, currentModel, currentEvent, layers.sar, showModel]);

  useEffect(() => {
    if (overlayRef.current) overlayRef.current.setOpacity(opacity);
  }, [opacity]);

  // Hypothetical stage simulation overlay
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
        stageRef.current = L.imageOverlay(fr.mask_png, b, {
          opacity: 0.8,
          className: 'stage-sim-overlay',
        }).addTo(map);
      }
    }
  }, [reach, stageEnabled, stageIndex]);

  // Probe pin marker
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (probePinRef.current) {
      map.removeLayer(probePinRef.current);
      probePinRef.current = null;
    }
    if (inspectorOpen && probeResult && !probeResult.outside) {
      probePinRef.current = L.circleMarker([probeResult.lat, probeResult.lon], {
        radius: 6,
        color: '#182c3b',
        weight: 2.5,
        fillColor: '#ffffff',
        fillOpacity: 1,
      }).addTo(map);
    }
  }, [inspectorOpen, probeResult]);

  // Restore full reach bounds when leaving settlement / scenario focus
  const hasSubFocus = Boolean(inspectionSite || accessRouting || candidateAccess || assetFocus);
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !reach) return;
    if (wasSubFocusedRef.current && !hasSubFocus) {
      map.stop();
      map.fitBounds(
        [
          [reach.bounds[0], reach.bounds[1]],
          [reach.bounds[2], reach.bounds[3]],
        ],
        { padding: [18, 18], animate: false }
      );
    }
    wasSubFocusedRef.current = hasSubFocus;
  }, [reach, hasSubFocus]);

  function handleFitReach() {
    const map = mapRef.current;
    if (!map || !reach) return;
    map.invalidateSize({ pan: false });
    map.fitBounds(
      [
        [reach.bounds[0], reach.bounds[1]],
        [reach.bounds[2], reach.bounds[3]],
      ],
      { padding: [18, 18] }
    );
  }

  const hasBetwaOrTrib = useMemo(
    () =>
      Boolean(
        reach?.rivers.features.some(
          (f) => f.properties?.river_role && f.properties.river_role !== 'yamuna'
        )
      ),
    [reach]
  );

  const activeStageMeters =
    stageEnabled && reach?.stage_sim ? reach.stage_sim.frames[stageIndex]?.stage_m ?? null : null;

  return (
    <div className="workbench-map-area">
      <div
        ref={containerRef}
        className="leaflet-host"
        style={{ cursor: allowProbe && inspectorOpen ? 'crosshair' : 'grab' }}
      />

      <div className="map-toolbar-top">
        <div className="seg-group map-float-card" role="group" aria-label="Basemap">
          {BASEMAPS.map((bm) => (
            <button
              key={bm.key}
              type="button"
              className="seg-btn"
              aria-pressed={basemap === bm.key}
              onClick={() => onSelectBasemap(bm.key)}
            >
              <Layers size={13} aria-hidden="true" />
              {bm.label}
            </button>
          ))}
        </div>

        {reach && (
          <button
            type="button"
            className="btn btn-sm map-float-card"
            onClick={handleFitReach}
            title={`Fit ${reach.title} extent`}
          >
            <LocateFixed size={14} aria-hidden="true" />
            Fit reach
          </button>
        )}
      </div>

      {/* Compass North Indicator */}
      <div className="map-north-arrow" title="True North">
        <svg viewBox="0 0 20 22" width="16" height="18" aria-hidden="true">
          <path d="M10 2l4.5 11-4.5-2.5L5.5 13 10 2z" fill="#182c3b" />
        </svg>
        <span style={{ fontSize: 10, fontWeight: 700, lineHeight: 1 }}>N</span>
      </div>

      <MapLegend
        activeModel={currentModel}
        showModel={showModel}
        showSar={layers.sar}
        showStageScenario={stageEnabled && Boolean(reach?.stage_sim)}
        stageMeters={activeStageMeters}
        showRivers={layers.rivers}
        hasBetwaOrTrib={hasBetwaOrTrib}
        showPriority={layers.priority}
        showRoads={layers.roads}
        hasSubmergedRoads={Boolean(reach?.submerged_roads.features.length && currentEvent === '2023')}
        showFacilities={layers.facilities && Boolean(reach?.facilities.length)}
        hasClusteredFacilities={hasClusteredFacilities}
        showCandidateRoute={Boolean(candidateAccess)}
        showScenarioRoute={Boolean(accessRouting)}
        showSettlementCircle={Boolean(inspectionSite && !accessRouting && !assetFocus)}
        hasPartialCoverage={Boolean(
          inspectionSite && inspectionSite.observed_cells < inspectionSite.survey_cells
        )}
        showNeighborSettlements={Boolean(allSites.length > 1 && mapZoom >= 12)}
        hasLocalAssets={localAssets.length > 0}
      />

      {allowProbe && (
        <PixelProbePanel
          open={inspectorOpen}
          onToggleOpen={(next) => {
            setInspectorOpen(next);
            if (!next) setProbeResult(null);
          }}
          probeResult={probeResult}
          onClear={() => setProbeResult(null)}
          showModelScores={showModelScoresInProbe}
        />
      )}
    </div>
  );
}
