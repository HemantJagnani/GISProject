import type L from 'leaflet';
import { getFacilityGroup } from './selectors';
import type { FacilityItem } from '../types/flood';

export interface FacilityCluster {
  lat: number;
  lon: number;
  items: FacilityItem[];
  counts: { medical: number; education: number; civic: number };
  bounds: [[number, number], [number, number]];
}

export interface ClusteredFacilities {
  singles: FacilityItem[];
  clusters: FacilityCluster[];
}

/**
 * Deterministic screen-pixel clustering keyed to current Leaflet zoom level.
 * Reveals individual symbols automatically at street scale (zoom >= 15) and groups
 * dense overlapping urban features cleanly at reach/regional scales.
 */
export function clusterFacilitiesForZoom(
  map: L.Map,
  facilities: FacilityItem[],
  zoom: number
): ClusteredFacilities {
  if (!facilities.length) {
    return { singles: [], clusters: [] };
  }

  const radiusPx = zoom >= 15 ? 0 : zoom === 14 ? 26 : zoom >= 12 ? 42 : 56;
  if (radiusPx === 0) {
    return { singles: facilities, clusters: [] };
  }

  const buckets = new Map<string, FacilityItem[]>();
  for (const item of facilities) {
    const pt = map.project([item.lat, item.lon], zoom);
    const gx = Math.floor(pt.x / radiusPx);
    const gy = Math.floor(pt.y / radiusPx);
    const key = `${gx}:${gy}`;
    const list = buckets.get(key);
    if (list) list.push(item);
    else buckets.set(key, [item]);
  }

  const singles: FacilityItem[] = [];
  const clusters: FacilityCluster[] = [];

  for (const items of buckets.values()) {
    if (items.length === 1) {
      singles.push(items[0]);
      continue;
    }
    let latSum = 0;
    let lonSum = 0;
    let minLat = Infinity;
    let maxLat = -Infinity;
    let minLon = Infinity;
    let maxLon = -Infinity;
    const counts = { medical: 0, education: 0, civic: 0 };

    for (const f of items) {
      latSum += f.lat;
      lonSum += f.lon;
      if (f.lat < minLat) minLat = f.lat;
      if (f.lat > maxLat) maxLat = f.lat;
      if (f.lon < minLon) minLon = f.lon;
      if (f.lon > maxLon) maxLon = f.lon;
      counts[getFacilityGroup(f.category)] += 1;
    }

    clusters.push({
      lat: latSum / items.length,
      lon: lonSum / items.length,
      items,
      counts,
      bounds: [
        [minLat, minLon],
        [maxLat, maxLon],
      ],
    });
  }

  return { singles, clusters };
}
