import { BarChart3, Layers, Map as MapIcon } from 'lucide-react';
import type { BasemapKey, ReachEventData, ReachKey } from '../types/flood';

interface TopNavbarProps {
  reaches: { key: ReachKey; shortLabel: string }[];
  currentReach: ReachKey;
  onSelectReach: (r: ReachKey) => void;
  events: Record<string, ReachEventData>;
  currentEvent: string;
  onSelectEvent: (ev: string) => void;
  basemap: BasemapKey;
  onSelectBasemap: (bm: BasemapKey) => void;
  showAnalytics: boolean;
  onToggleAnalytics: () => void;
}

export function TopNavbar({
  reaches,
  currentReach,
  onSelectReach,
  events,
  currentEvent,
  onSelectEvent,
  basemap,
  onSelectBasemap,
  showAnalytics,
  onToggleAnalytics,
}: TopNavbarProps) {
  return (
    <header className="top-nav glass">
      <div className="brand">
        <span className="brand-badge">6-Reach Atlas</span>
        <span>Lower Yamuna Flood Intelligence</span>
      </div>

      <nav className="pill-group" aria-label="Study reaches">
        {reaches.map((r) => (
          <button
            key={r.key}
            className={`pill-btn ${currentReach === r.key ? 'active' : ''}`}
            onClick={() => onSelectReach(r.key)}
          >
            {r.shortLabel}
          </button>
        ))}
      </nav>

      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center' }}>
        <div className="pill-group" aria-label="Flood episodes">
          {Object.entries(events).map(([evKey, ev]) => (
            <button
              key={evKey}
              className={`pill-btn ${currentEvent === evKey ? 'active-ev' : ''}`}
              onClick={() => onSelectEvent(evKey)}
            >
              {ev.label}
            </button>
          ))}
        </div>

        <div className="pill-group" aria-label="Basemap">
          {(
            [
              ['sat', 'Satellite'],
              ['osm', 'Streets'],
              ['dark', 'Dark'],
            ] as const
          ).map(([bmKey, label]) => (
            <button
              key={bmKey}
              className={`pill-btn ${basemap === bmKey ? 'active-bm' : ''}`}
              onClick={() => onSelectBasemap(bmKey)}
            >
              <Layers size={12} />
              {label}
            </button>
          ))}
        </div>

        <button
          className={`pill-btn glass ${showAnalytics ? 'active-view' : ''}`}
          style={{ border: '1px solid rgba(56,189,248,0.4)', padding: '6px 12px' }}
          onClick={onToggleAnalytics}
        >
          {showAnalytics ? <MapIcon size={13} /> : <BarChart3 size={13} />}
          {showAnalytics ? 'Map Only' : 'Analytics & Curves'}
        </button>
      </div>
    </header>
  );
}
