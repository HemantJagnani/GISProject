import type { ModelOverlayKey } from '../types/flood';

export function LegendCard({ currentModel }: { currentModel: ModelOverlayKey }) {
  return (
    <div className="card">
      <div className="card-title">Active Map Legend</div>

      {currentModel === 'ahp' ? (
        <>
          <div
            style={{
              display: 'flex',
              height: 10,
              borderRadius: 4,
              overflow: 'hidden',
              margin: '4px 0',
            }}
          >
            <div style={{ flex: 1, background: '#22c55e' }} />
            <div style={{ flex: 1, background: '#84cc16' }} />
            <div style={{ flex: 1, background: '#facc15' }} />
            <div style={{ flex: 1, background: '#f97316' }} />
            <div style={{ flex: 1, background: '#ef4444' }} />
          </div>
          <div className="legend-labels">
            <span>Tier 1 Very Low</span>
            <span>Tier 3 Mod</span>
            <span>Tier 5 Very High</span>
          </div>
        </>
      ) : currentModel === 'depth' ? (
        <>
          <div
            className="legend-bar"
            style={{ background: 'linear-gradient(90deg,#eff6ff,#60a5fa,#1d4ed8,#1e3a8a)' }}
          />
          <div className="legend-labels">
            <span>0.0 m</span>
            <span>1.7 m</span>
            <span>3.5+ m</span>
          </div>
        </>
      ) : currentModel === 'diff' ? (
        <div className="legend-items" style={{ marginTop: 2 }}>
          <span>
            <span className="legend-dot" style={{ background: '#10b981' }} />
            Both Top-5km²
          </span>
          <span>
            <span className="legend-dot" style={{ background: '#f59e0b' }} />
            Morph Ens Only
          </span>
          <span>
            <span className="legend-dot" style={{ background: '#a855f7' }} />
            Yamuna-RF Only
          </span>
        </div>
      ) : (
        <>
          <div
            className="legend-bar"
            style={{
              background: 'linear-gradient(90deg,#ffffb2,#fecc5c,#fd8d3c,#f03b20,#bd0026)',
            }}
          />
          <div className="legend-labels">
            <span>0.0 Low Score</span>
            <span>0.5</span>
            <span>1.0 High Risk</span>
          </div>
        </>
      )}

      <div className="legend-items">
        <span>
          <span className="legend-dot" style={{ background: '#38bdf8' }} />
          SAR Water / Yamuna
        </span>
        <span>
          <span className="legend-dot" style={{ background: '#f59e0b' }} />
          Betwa Trib
        </span>
        <span>
          <span className="legend-dot" style={{ background: '#ef4444' }} />
          Hospital/Clinic
        </span>
        <span>
          <span className="legend-dot" style={{ background: '#f43f5e' }} />
          Top-5km² Box
        </span>
      </div>
    </div>
  );
}
