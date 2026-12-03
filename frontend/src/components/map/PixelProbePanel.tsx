import { Crosshair, X } from 'lucide-react';
import { fmtCoord, fmtMeters, fmtNum, fmtScore } from '../../lib/formatters';
import type { ProbeResult } from '../../types/flood';
import { KvRow, StatusBadge } from '../ui/AtlasPrimitives';

interface PixelProbePanelProps {
  open: boolean;
  onToggleOpen: (open: boolean) => void;
  probeResult: ProbeResult | null;
  onClear?: () => void;
  showModelScores?: boolean;
}

export function PixelProbePanel({
  open,
  onToggleOpen,
  probeResult,
  onClear,
  showModelScores = true,
}: PixelProbePanelProps) {
  if (!open) {
    return (
      <div className="map-probe-toggle">
        <button
          type="button"
          className="btn btn-sm map-float-card"
          onClick={() => onToggleOpen(true)}
          title="Inspect elevation, HAND, and radar history at any map point"
        >
          <Crosshair size={14} aria-hidden="true" />
          Inspect pixel
        </button>
      </div>
    );
  }

  return (
    <aside className="map-float-card map-probe-dock" aria-label="Pixel inspection panel">
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          marginBottom: 8,
          paddingBottom: 6,
          borderBottom: '1px solid var(--border-hairline)',
        }}
      >
        <div>
          <div style={{ fontWeight: 600, fontSize: 13, color: 'var(--text-primary)' }}>
            Pixel Inspector
          </div>
          <div style={{ fontSize: 11.5, color: 'var(--text-muted)' }}>
            Sampled ~300–500 m terrain grid
          </div>
        </div>
        <button
          type="button"
          className="btn btn-sm"
          style={{ padding: '3px 7px' }}
          onClick={() => {
            onClear?.();
            onToggleOpen(false);
          }}
          aria-label="Close pixel inspector"
        >
          <X size={13} />
        </button>
      </div>

      {!probeResult ? (
        <p style={{ margin: 0, color: 'var(--text-secondary)', fontSize: 13, lineHeight: 1.45 }}>
          Click anywhere inside the study boundary to read elevation, drainage height, river distance, and archived radar observations.
        </p>
      ) : probeResult.outside ? (
        <p style={{ margin: 0, color: 'var(--status-warn-text)', fontSize: 13 }}>
          {fmtCoord(probeResult.lat, probeResult.lon)} lies outside the study boundary.
        </p>
      ) : (
        <>
          <dl className="kv-list">
            <KvRow label="Coordinates" value={fmtCoord(probeResult.lat, probeResult.lon)} />
            <KvRow label="DSM Elevation" value={fmtMeters(probeResult.elevation, 1, 'm MSL')} />
            <KvRow label="HAND (nearest river)" value={fmtMeters(probeResult.hand_river, 1)} />
            <KvRow
              label="River distance (Yamuna / Net)"
              value={`${fmtNum(probeResult.yamuna_dist, 0)} m / ${fmtNum(probeResult.full_river_dist, 0)} m`}
            />

            {showModelScores && (
              <KvRow label="Ensemble priority score" value={fmtScore(probeResult.prob_morph, 3)} />
            )}

            {probeResult.ahp_tier != null && probeResult.ahp_tier > 0 && (
              <KvRow label="AHP tier" value={`${probeResult.ahp_tier} / 5`} />
            )}

            {probeResult.depth_m != null && probeResult.depth_m >= 0 && (
              <KvRow label="Modeled 2D depth" value={fmtMeters(probeResult.depth_m, 2)} />
            )}

            {probeResult.events?.map((ev) => (
              <KvRow
                key={ev.label}
                label={`SAR · ${ev.label}`}
                value={
                  <StatusBadge tone={ev.code === 1 ? 'info' : ev.code === 255 ? 'warn' : 'neutral'}>
                    {ev.status}
                  </StatusBadge>
                }
              />
            ))}
          </dl>

          <details className="atlas-disclosure" style={{ marginTop: 8 }}>
            <summary style={{ fontSize: 12 }}>Additional terrain &amp; model metrics</summary>
            <dl className="kv-list" style={{ marginTop: 6 }}>
              <KvRow label="Height vs. Yamuna median" value={fmtMeters(probeResult.rel_height, 1)} />
              <KvRow label="Local relief (150 m TPI)" value={fmtMeters(probeResult.tpi_150, 2)} />
              <KvRow
                label="Slope"
                value={probeResult.slope != null ? `${fmtNum(probeResult.slope, 1)}°` : '—'}
              />
              {showModelScores && (
                <>
                  <KvRow label="HAND + Tributary RF" value={fmtScore(probeResult.prob_hand, 3)} />
                  <KvRow label="Mainstem-only RF" value={fmtScore(probeResult.prob_base, 3)} />
                </>
              )}
            </dl>
          </details>
        </>
      )}
    </aside>
  );
}
