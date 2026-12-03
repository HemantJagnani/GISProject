import type { ModelOverlayKey, ReachPayload } from '../types/flood';

interface SidebarControlsProps {
  reach: ReachPayload;
  currentModel: ModelOverlayKey;
  onSelectModel: (m: ModelOverlayKey) => void;
  opacity: number;
  onChangeOpacity: (v: number) => void;
  layers: {
    sar: boolean;
    rivers: boolean;
    priority: boolean;
    roads: boolean;
    facilities: boolean;
  };
  onToggleLayer: (key: keyof SidebarControlsProps['layers']) => void;
  stageEnabled: boolean;
  onToggleStage: (enabled: boolean) => void;
  stageIndex: number;
  onChangeStageIndex: (idx: number) => void;
  onJumpStage: (targetStageM: number) => void;
}

const MODEL_BUTTONS: { key: ModelOverlayKey; label: string }[] = [
  { key: 'morph_ens', label: 'Morph Ens (LGB+XGB+RF)' },
  { key: 'hand_rf', label: 'HAND + Trib RF' },
  { key: 'base_rf', label: 'Yamuna-Only RF' },
  { key: 'diff', label: '5 km² Diff (Ens vs Yam)' },
  { key: 'ahp', label: 'AHP 5-Tier' },
  { key: 'depth', label: '2D Flood Depth (m)' },
];

export function SidebarControls({
  reach,
  currentModel,
  onSelectModel,
  opacity,
  onChangeOpacity,
  layers,
  onToggleLayer,
  stageEnabled,
  onToggleStage,
  stageIndex,
  onChangeStageIndex,
  onJumpStage,
}: SidebarControlsProps) {
  const sim = reach.stage_sim;
  const activeFrame = sim?.frames[stageIndex];

  return (
    <div className="card">
      <div className="card-title">Model &amp; Layer Controls</div>
      <div className="model-grid">
        {MODEL_BUTTONS.map((btn) => (
          <button
            key={btn.key}
            className={`pill-btn ${currentModel === btn.key ? 'active' : ''}`}
            disabled={!reach.overlays[btn.key]}
            title={!reach.overlays[btn.key] ? `${btn.label} not generated for ${reach.title}` : btn.label}
            onClick={() => onSelectModel(btn.key)}
          >
            {btn.label}
          </button>
        ))}
      </div>

      <label className="toggle-row">
        <span>Overlay Opacity ({Math.round(opacity * 100)}%)</span>
        <input
          type="range"
          min={0}
          max={1}
          step={0.05}
          value={opacity}
          onChange={(e) => onChangeOpacity(parseFloat(e.target.value))}
        />
      </label>

      <label className="toggle-row">
        <span>Sentinel-1 SAR Possible New Water</span>
        <input type="checkbox" checked={layers.sar} onChange={() => onToggleLayer('sar')} />
      </label>
      <label className="toggle-row">
        <span>Full River Network &amp; Betwa Tributary</span>
        <input type="checkbox" checked={layers.rivers} onChange={() => onToggleLayer('rivers')} />
      </label>
      <label className="toggle-row">
        <span>Top 5 km² Priority Inspection</span>
        <input type="checkbox" checked={layers.priority} onChange={() => onToggleLayer('priority')} />
      </label>
      <label className="toggle-row">
        <span>OSM Road Network &amp; Submerged</span>
        <input type="checkbox" checked={layers.roads} onChange={() => onToggleLayer('roads')} />
      </label>
      <label className="toggle-row">
        <span>Critical Facilities ({reach.facilities.length})</span>
        <input type="checkbox" checked={layers.facilities} onChange={() => onToggleLayer('facilities')} />
      </label>

      {sim && activeFrame && (
        <div
          style={{
            marginTop: 10,
            paddingTop: 10,
            borderTop: '1px solid rgba(255,255,255,0.08)',
          }}
        >
          <div className="card-title" style={{ marginBottom: 4 }}>
            <span>Kalpi CWC Stage Simulator (8-Conn.)</span>
            <span style={{ color: '#fff', fontFamily: 'ui-monospace, monospace' }}>
              {activeFrame.stage_m.toFixed(1)} m MSL
            </span>
          </div>

          <label className="toggle-row">
            <span>Show Simulated Water Extent</span>
            <input
              type="checkbox"
              checked={stageEnabled}
              onChange={(e) => onToggleStage(e.target.checked)}
            />
          </label>

          <input
            type="range"
            min={0}
            max={sim.frames.length - 1}
            step={1}
            value={stageIndex}
            style={{ width: '100%', margin: '4px 0' }}
            onChange={(e) => {
              onChangeStageIndex(parseInt(e.target.value, 10));
              if (!stageEnabled) onToggleStage(true);
            }}
          />

          <div className="preset-row">
            {[
              [96.0, '96m Obs'],
              [107.0, '107m Warn'],
              [108.0, '108m Danger'],
              [110.2, '110.2m HFL'],
            ].map(([val, lbl]) => (
              <button
                key={String(val)}
                className="preset-btn"
                onClick={() => onJumpStage(Number(val))}
              >
                {lbl}
              </button>
            ))}
          </div>

          <div style={{ marginTop: 6 }}>
            <div className="metric-row">
              <span className="metric-k">CWC Regime</span>
              <span className="metric-v">
                <span
                  className={`status-pill ${
                    activeFrame.stage_m >= 108.0
                      ? 'status-danger'
                      : activeFrame.stage_m >= 107.0
                      ? 'status-warn'
                      : ''
                  }`}
                >
                  {activeFrame.cwc_status}
                </span>
              </span>
            </div>
            <div className="metric-row">
              <span className="metric-k">Inundated Area / Vol</span>
              <span className="metric-v">
                {activeFrame.inundated_area_ha} ha / {activeFrame.storage_volume_mcm} MCM
              </span>
            </div>
            <div className="metric-row">
              <span className="metric-k">Depth (Mean / Max)</span>
              <span className="metric-v">
                {activeFrame.mean_depth_m} m / {activeFrame.max_depth_m} m
              </span>
            </div>
            <div className="metric-row">
              <span className="metric-k">Submerged Roads</span>
              <span className="metric-v">
                {activeFrame.submerged_road_km} km ({activeFrame.submerged_road_pct}%)
              </span>
            </div>
            <div className="metric-row">
              <span className="metric-k">Tari Bulanda → Tehsil</span>
              <span className="metric-v">
                {activeFrame.evac_reachable === true ? (
                  <span style={{ color: '#6ee7b7' }}>Reachable</span>
                ) : activeFrame.evac_reachable === false ? (
                  <span style={{ color: '#fda4af' }}>
                    Severed ({activeFrame.evac_failed_edges} edges)
                  </span>
                ) : (
                  '—'
                )}
              </span>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
