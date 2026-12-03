import L from 'leaflet';

/**
 * Restrained SVG Cartographic Symbol System
 * Differentiates geographical entities cleanly by shape and color across all basemaps,
 * keeping identical symbols between Leaflet markers and MapLegend.tsx.
 */

export const SYMBOL_SVGS = {
  settlement: `
    <svg viewBox="0 0 14 14" width="12" height="12" aria-hidden="true">
      <circle cx="7" cy="7" r="4.5" fill="#f4f3ee" stroke="#182c3b" stroke-width="1.8" />
    </svg>`,

  settlementSelected: `
    <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
      <circle cx="12" cy="12" r="9.5" fill="rgba(255,255,255,0.86)" stroke="#164447" stroke-width="1.8" />
      <circle cx="12" cy="12" r="4" fill="#286c70" stroke="#ffffff" stroke-width="1.2" />
    </svg>`,

  roadCheckpoint: `
    <svg viewBox="0 0 18 18" width="16" height="16" aria-hidden="true">
      <polygon points="9,2 16,9 9,16 2,9" fill="#ffffff" stroke="#182c3b" stroke-width="1.8" />
      <circle cx="9" cy="9" r="2.2" fill="#182c3b" />
    </svg>`,

  medical: `
    <svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true">
      <rect x="1.5" y="1.5" width="17" height="17" rx="3" fill="#ffffff" stroke="#991b1b" stroke-width="1.5" />
      <path d="M8.5 5h3v3.5H15v3h-3.5V15h-3v-3.5H5v-3h3.5V5z" fill="#b91c1c" />
    </svg>`,

  education: `
    <svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true">
      <rect x="1.5" y="1.5" width="17" height="17" rx="3" fill="#ffffff" stroke="#92400e" stroke-width="1.5" />
      <path d="M10 6.2L4.5 9.2 10 12.1 15.5 9.2 10 6.2zm-3.6 4.4v2.6c0 .8 1.6 1.5 3.6 1.5s3.6-.7 3.6-1.5v-2.6L10 12.6l-3.6-2z" fill="#b45309" />
    </svg>`,

  civic: `
    <svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true">
      <rect x="1.5" y="1.5" width="17" height="17" rx="3" fill="#ffffff" stroke="#1e3a8a" stroke-width="1.5" />
      <path d="M10 4.5l4.8 1.9v3.7c0 3-2 5.4-4.8 6.3-2.8-.9-4.8-3.3-4.8-6.3V6.4L10 4.5z" fill="#1d4ed8" />
    </svg>`,

  shelterUnverified: `
    <svg viewBox="0 0 22 22" width="20" height="20" aria-hidden="true">
      <polygon points="11,3 19.5,10 19.5,19 2.5,19 2.5,10" fill="rgba(255,255,255,0.88)" stroke="#92400e" stroke-width="1.6" stroke-dasharray="2.5 2" />
      <rect x="8.5" y="12.5" width="5" height="6.5" fill="none" stroke="#92400e" stroke-width="1.3" />
    </svg>`,

  embankment: `
    <svg viewBox="0 0 20 18" width="18" height="16" aria-hidden="true">
      <polygon points="2,14 6,5 14,5 18,14" fill="#fef3c7" stroke="#7a4b0b" stroke-width="1.7" />
      <line x1="1" y1="14" x2="19" y2="14" stroke="#7a4b0b" stroke-width="1.6" />
    </svg>`,

  drainage: `
    <svg viewBox="0 0 20 18" width="18" height="16" aria-hidden="true">
      <rect x="2" y="4" width="16" height="10" rx="2" fill="#ffffff" stroke="#164447" stroke-width="1.6" />
      <path d="M5.5 14a4.5 4.5 0 0 1 9 0" fill="#e6f0f0" stroke="#286c70" stroke-width="1.7" />
    </svg>`,
} as const;

export type MapSymbolKind = keyof typeof SYMBOL_SVGS;

export function createSymbolIcon(kind: MapSymbolKind, title?: string): L.DivIcon {
  const size = kind === 'settlement' ? 12 : kind === 'settlementSelected' ? 22 : kind === 'shelterUnverified' ? 20 : 18;
  const anchor = size / 2;
  const safeTitle = title
    ? title.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')
    : '';
  return L.divIcon({
    className: 'atlas-map-symbol',
    html: `<span title="${safeTitle}" style="display:flex;align-items:center;justify-content:center;width:${size}px;height:${size}px;">${SYMBOL_SVGS[kind]}</span>`,
    iconSize: [size, size],
    iconAnchor: [anchor, anchor],
    popupAnchor: [0, -anchor - 2],
  });
}

export function createClusterIcon(count: number): L.DivIcon {
  const size = count >= 30 ? 30 : count >= 10 ? 26 : 24;
  return L.divIcon({
    className: 'atlas-cluster-symbol',
    html: `<span style="display:flex;align-items:center;justify-content:center;width:${size}px;height:${size}px;border-radius:50%;background:#182c3b;color:#f4f3ee;border:2px solid #ffffff;box-shadow:0 1px 4px rgba(24,44,59,0.35);font-family:'Source Sans 3',sans-serif;font-weight:700;font-size:${count >= 100 ? 11 : 12}px;font-variant-numeric:tabular-nums;">${count}</span>`,
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
  });
}
