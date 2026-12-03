import type { ProbeResult } from '../types/flood';

export function PixelProbeCard({ probeResult }: { probeResult: ProbeResult | null }) {
  return (
    <aside className="probe-card glass">
      <div className="card-title">Interactive Pixel Probe (Click Map)</div>
      {!probeResult ? (
        <div style={{ fontSize: 11.5, color: 'var(--muted)' }}>
          Click anywhere inside the active reach window to inspect elevation, HAND, TPI, river
          distances, Ensemble/RF scores, AHP, Depth, and SAR flood labels.
        </div>
      ) : probeResult.outside ? (
        <div style={{ fontSize: 11.5, color: 'var(--amber)' }}>
          Clicked ({probeResult.lat.toFixed(5)}, {probeResult.lon.toFixed(5)}) — outside active
          reach bounds.
        </div>
      ) : (
        <div>
          <div className="metric-row">
            <span className="metric-k">Coordinates</span>
            <span className="metric-v">
              {probeResult.lat.toFixed(5)}, {probeResult.lon.toFixed(5)}
            </span>
          </div>
          <div className="metric-row">
            <span className="metric-k">DEM Elevation</span>
            <span className="metric-v">{probeResult.elevation} m MSL</span>
          </div>
          <div className="metric-row">
            <span className="metric-k">Rel. Height (Yamuna)</span>
            <span className="metric-v">{probeResult.rel_height} m</span>
          </div>
          <div className="metric-row">
            <span className="metric-k">HAND (Nearest River)</span>
            <span className="metric-v">{probeResult.hand_river} m</span>
          </div>
          <div className="metric-row">
            <span className="metric-k">TPI (150 m Relief)</span>
            <span className="metric-v">{probeResult.tpi_150} m</span>
          </div>
          <div className="metric-row">
            <span className="metric-k">Terrain Slope</span>
            <span className="metric-v">{probeResult.slope}°</span>
          </div>
          <div className="metric-row">
            <span className="metric-k">Dist (Yamuna / Full)</span>
            <span className="metric-v">
              {probeResult.yamuna_dist} m / {probeResult.full_river_dist} m
            </span>
          </div>
          <div className="metric-row">
            <span className="metric-k" style={{ color: '#fde047' }}>
              Morphometry Ens Score
            </span>
            <span className="metric-v">{probeResult.prob_morph}</span>
          </div>
          <div className="metric-row">
            <span className="metric-k">HAND + Trib RF Score</span>
            <span className="metric-v">{probeResult.prob_hand}</span>
          </div>
          <div className="metric-row">
            <span className="metric-k">Yamuna-Only RF Score</span>
            <span className="metric-v">{probeResult.prob_base}</span>
          </div>
          {probeResult.ahp_tier !== null && probeResult.ahp_tier !== undefined && (
            <div className="metric-row">
              <span className="metric-k">AHP Tier (1–5)</span>
              <span className="metric-v">{probeResult.ahp_tier || '—'}</span>
            </div>
          )}
          {probeResult.depth_m !== null &&
            probeResult.depth_m !== undefined &&
            probeResult.depth_m >= 0 && (
              <div className="metric-row">
                <span className="metric-k">2D Hydraulic Depth</span>
                <span className="metric-v">{probeResult.depth_m} m</span>
              </div>
            )}
          {probeResult.events?.map((ev) => (
            <div className="metric-row" key={ev.label}>
              <span className="metric-k">{ev.label}</span>
              <span className="metric-v">{ev.status}</span>
            </div>
          ))}
        </div>
      )}
    </aside>
  );
}
