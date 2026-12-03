import { useState } from 'react';
import { Menu, X } from 'lucide-react';
import { WORKSPACES } from '../../data/catalog';
import type { ReachEventData, ReachKey, StudyReachMeta, WorkspaceId } from '../../types/flood';

interface AtlasHeaderProps {
  activeWorkspace: WorkspaceId;
  onSelectWorkspace: (ws: WorkspaceId) => void;
  reaches: { key: ReachKey; shortLabel: string; station: string }[];
  studyReaches?: StudyReachMeta[];
  currentReach: ReachKey;
  onSelectReach: (r: ReachKey) => void;
  events: Record<string, ReachEventData>;
  currentEvent: string;
  onSelectEvent: (ev: string) => void;
  showContextBar: boolean;
  showEventSelector: boolean;
  episodeNotice?: string | null;
  onDismissNotice?: () => void;
}

export function AtlasHeader({
  activeWorkspace,
  onSelectWorkspace,
  reaches,
  studyReaches,
  currentReach,
  onSelectReach,
  events,
  currentEvent,
  onSelectEvent,
  showContextBar,
  showEventSelector,
  episodeNotice,
  onDismissNotice,
}: AtlasHeaderProps) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const activeReachMeta = studyReaches?.find((r) => r.key === currentReach);
  const eventEntries = Object.entries(events);

  return (
    <header className="atlas-header">
      <div className="atlas-header-top">
        <button
          type="button"
          className="atlas-brand"
          onClick={() => {
            onSelectWorkspace('overview');
            setMobileMenuOpen(false);
          }}
        >
          <span className="atlas-brand-title">Lower Yamuna Flood Atlas</span>
        </button>

        <nav className="atlas-nav-desktop" aria-label="Primary sections">
          {WORKSPACES.map((ws) => (
            <button
              key={ws.id}
              type="button"
              className="nav-tab"
              aria-current={activeWorkspace === ws.id ? 'page' : undefined}
              onClick={() => onSelectWorkspace(ws.id)}
              title={ws.description}
            >
              {ws.label}
            </button>
          ))}
        </nav>

        <button
          type="button"
          className="mobile-menu-btn"
          aria-expanded={mobileMenuOpen}
          aria-label="Toggle workspace navigation"
          onClick={() => setMobileMenuOpen((v) => !v)}
        >
          {mobileMenuOpen ? <X size={16} /> : <Menu size={16} />}
          <span>{WORKSPACES.find((w) => w.id === activeWorkspace)?.shortLabel}</span>
        </button>
      </div>

      <nav
        className={`mobile-nav-drawer ${mobileMenuOpen ? 'open' : ''}`}
        aria-label="Mobile sections"
      >
        {WORKSPACES.map((ws) => (
          <button
            key={ws.id}
            type="button"
            className="mobile-nav-btn"
            aria-current={activeWorkspace === ws.id ? 'page' : undefined}
            onClick={() => {
              onSelectWorkspace(ws.id);
              setMobileMenuOpen(false);
            }}
          >
            {ws.label}
          </button>
        ))}
      </nav>

      {showContextBar && (
        <div className="context-subbar" role="region" aria-label="Active study reach and historical episode">
          <div className="context-control-group">
            <label htmlFor="global-reach-select" className="context-label">
              Study reach
            </label>
            <select
              id="global-reach-select"
              className="atlas-select atlas-select-reach"
              value={currentReach}
              onChange={(e) => onSelectReach(e.target.value as ReachKey)}
            >
              {reaches.map((r) => (
                <option key={r.key} value={r.key}>
                  {r.shortLabel}
                </option>
              ))}
            </select>
          </div>

          {showEventSelector && (
            <div className="context-control-group">
              <label htmlFor="global-episode-select" className="context-label">
                Historical episode
              </label>
              <select
                id="global-episode-select"
                className="atlas-select atlas-select-episode"
                value={currentEvent}
                disabled={eventEntries.length === 0}
                onChange={(e) => onSelectEvent(e.target.value)}
              >
                {eventEntries.length === 0 ? (
                  <option value="">Loading episodes…</option>
                ) : (
                  eventEntries.map(([evKey, ev]) => (
                    <option key={evKey} value={evKey}>
                      {ev.label}
                    </option>
                  ))
                )}
              </select>
            </div>
          )}

          {activeReachMeta && (
            <span className="context-station-tag">
              {activeReachMeta.role}
            </span>
          )}

          {episodeNotice && (
            <div className="context-notice" role="status">
              <span>{episodeNotice}</span>
              {onDismissNotice && (
                <button
                  type="button"
                  onClick={onDismissNotice}
                  aria-label="Dismiss episode change notice"
                  style={{
                    border: 'none',
                    background: 'transparent',
                    cursor: 'pointer',
                    padding: 2,
                    display: 'inline-flex',
                    color: 'inherit',
                  }}
                >
                  <X size={13} />
                </button>
              )}
            </div>
          )}
        </div>
      )}
    </header>
  );
}
