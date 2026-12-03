import { useEffect, useRef } from 'react';
import L from 'leaflet';
import { LocateFixed } from 'lucide-react';
import { createSymbolIcon } from '../../lib/mapSymbols';
import type { ReachKey, StudyReachMeta } from '../../types/flood';

interface OverviewCorridorMapProps {
  reaches: StudyReachMeta[];
  selectedReach: ReachKey;
  onSelectReach: (reach: ReachKey) => void;
}

export function OverviewCorridorMap({
  reaches,
  selectedReach,
  onSelectReach,
}: OverviewCorridorMapProps) {
  const hostRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerRef = useRef<L.FeatureGroup | null>(null);
  const onSelectRef = useRef(onSelectReach);
  onSelectRef.current = onSelectReach;

  useEffect(() => {
    if (!hostRef.current || mapRef.current) return;
    const map = L.map(hostRef.current, { zoomControl: false, scrollWheelZoom: false }).setView([26.55, 79.1], 8);
    L.control.zoom({ position: 'topright' }).addTo(map);
    L.control.scale({ position: 'bottomleft', imperial: false, maxWidth: 110 }).addTo(map);
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: 'OpenStreetMap contributors',
    }).addTo(map);
    mapRef.current = map;

    const resize = new ResizeObserver(() => map.invalidateSize({ pan: false }));
    resize.observe(hostRef.current);

    return () => {
      resize.disconnect();
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !reaches.length) return;

    if (layerRef.current) {
      map.removeLayer(layerRef.current);
      layerRef.current = null;
    }

    const group = L.featureGroup();
    const labelMarkers: { marker: L.Marker; r: StudyReachMeta; idx: number; isSelected: boolean }[] = [];

    reaches.forEach((r, idx) => {
      if (r.rivers) {
        L.geoJSON(r.rivers, {
          interactive: false,
          style: (f) => {
            const role = f?.properties?.river_role;
            return {
              color: role === 'betwa' ? '#b45309' : role === 'yamuna' ? '#0284c7' : '#6d28d9',
              weight: role === 'yamuna' ? 2.2 : 1.8,
              opacity: 0.8,
            };
          },
        }).addTo(group);
      }

      if (r.bounds) {
        const [minLat, minLon, maxLat, maxLon] = r.bounds;
        const isSelected = r.key === selectedReach;
        const rect = L.rectangle(
          [
            [minLat, minLon],
            [maxLat, maxLon],
          ],
          {
            color: isSelected ? '#286c70' : '#334155',
            weight: isSelected ? 2.4 : 1.4,
            fillColor: isSelected ? '#286c70' : '#64748b',
            fillOpacity: isSelected ? 0.22 : 0.08,
          }
        );
        rect.bindTooltip(
          `${idx + 1}. ${r.shortLabel} (${r.station}) · ${r.event_keys.length} episode${r.event_keys.length === 1 ? '' : 's'}`,
          { sticky: true }
        );
        rect.on('click', () => onSelectRef.current(r.key));
        rect.addTo(group);

        const cLat = (minLat + maxLat) / 2;
        const cLon = (minLon + maxLon) / 2;
        const marker = L.marker([cLat, cLon], {
          icon: createSymbolIcon(isSelected ? 'settlementSelected' : 'settlement', r.shortLabel),
        });
        marker.on('click', () => onSelectRef.current(r.key));
        marker.addTo(group);
        labelMarkers.push({ marker, r, idx, isSelected });
      }
    });

    function syncLabelCollisions() {
      if (!map) return;
      const dirs: L.Direction[] = ['left', 'bottom', 'top', 'bottom', 'right', 'bottom'];
      const placedBoxes: { x1: number; y1: number; x2: number; y2: number }[] = [];

      // Always prioritize selected reach label first, then upstream/downstream order
      const ordered = [...labelMarkers].sort((a, b) => Number(b.isSelected) - Number(a.isSelected) || a.idx - b.idx);
      for (const item of ordered) {
        item.marker.unbindTooltip();
        const pt = map.latLngToContainerPoint(item.marker.getLatLng());
        const estW = 108;
        const estH = 24;
        const dir = dirs[item.idx % dirs.length];
        const dx = dir === 'left' ? -estW : dir === 'right' ? 12 : -estW / 2;
        const dy = dir === 'top' ? -30 : dir === 'bottom' ? 12 : -estH / 2;
        const box = { x1: pt.x + dx, y1: pt.y + dy, x2: pt.x + dx + estW, y2: pt.y + dy + estH };

        const overlaps = placedBoxes.some(
          (b) => box.x1 < b.x2 && box.x2 > b.x1 && box.y1 < b.y2 && box.y2 > b.y1
        );

        if (!overlaps || item.isSelected) {
          placedBoxes.push(box);
          item.marker.bindTooltip(`${item.idx + 1}. ${item.r.shortLabel}`, {
            permanent: true,
            direction: dir,
            offset:
              dir === 'top'
                ? [0, -8]
                : dir === 'bottom'
                ? [0, 8]
                : dir === 'left'
                ? [-8, 0]
                : [8, 0],
          });
        } else {
          item.marker.bindTooltip(`${item.idx + 1}. ${item.r.shortLabel} (${item.r.station})`, {
            permanent: false,
            direction: 'top',
          });
        }
      }
    }

    group.addTo(map);
    layerRef.current = group;

    const bounds = group.getBounds();
    if (bounds.isValid()) {
      map.fitBounds(bounds.pad(0.12));
    }
    syncLabelCollisions();

    map.on('zoomend', syncLabelCollisions);
    return () => {
      map.off('zoomend', syncLabelCollisions);
    };
  }, [reaches, selectedReach]);

  function fitCorridor() {
    const map = mapRef.current;
    const grp = layerRef.current;
    if (map && grp && grp.getBounds().isValid()) {
      map.fitBounds(grp.getBounds().pad(0.12));
    }
  }

  return (
    <div style={{ position: 'relative', height: '100%', minHeight: 280, borderRadius: 'var(--radius-md)', overflow: 'hidden', border: '1px solid var(--border-hairline)' }}>
      <div ref={hostRef} style={{ width: '100%', height: '100%', minHeight: 280 }} />
      <div style={{ position: 'absolute', top: 10, left: 10, zIndex: 900 }}>
        <button type="button" className="btn btn-sm map-float-card" onClick={fitCorridor}>
          <LocateFixed size={13} />
          Fit 6-reach corridor
        </button>
      </div>

      {/* Compass North Indicator */}
      <div className="map-north-arrow" title="True North">
        <svg viewBox="0 0 20 22" width="16" height="18" aria-hidden="true">
          <path d="M10 2l4.5 11-4.5-2.5L5.5 13 10 2z" fill="#182c3b" />
        </svg>
        <span style={{ fontSize: 10, fontWeight: 700, lineHeight: 1 }}>N</span>
      </div>

      <div
        className="map-float-card"
        style={{ position: 'absolute', bottom: 34, left: 10, zIndex: 900, padding: '6px 10px', fontSize: 11.5 }}
      >
        <div className="legend-swatches" style={{ marginTop: 0 }}>
          <span className="legend-swatch-item">
            <span className="legend-swatch" style={{ background: '#286c70' }} />
            Selected corridor
          </span>
          <span className="legend-swatch-item">
            <span className="legend-swatch" style={{ background: '#0284c7' }} />
            Yamuna
          </span>
          <span className="legend-swatch-item">
            <span className="legend-swatch" style={{ background: '#b45309' }} />
            Betwa / tributaries
          </span>
        </div>
      </div>
    </div>
  );
}
