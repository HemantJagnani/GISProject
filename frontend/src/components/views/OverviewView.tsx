import { ArrowRight } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { EVALUATION_MODELS } from '../../data/catalog';
import { fmtHa, fmtInt, fmtKm2, fmtMeters, fmtNum, fmtSignedMeters } from '../../lib/formatters';
import { computeCrossReachAggregates, getEpisodeMeta, getReachMeta } from '../../lib/selectors';
import type { ReachKey, ResearchAtlasPayload, WorkspaceId } from '../../types/flood';
import { OverviewCorridorMap } from '../map/OverviewCorridorMap';
import { KvRow, StatusBadge } from '../ui/AtlasPrimitives';

interface OverviewViewProps {
  atlas: ResearchAtlasPayload;
  currentReach: ReachKey;
  currentEvent: string;
  onSelectReach: (r: ReachKey) => void;
  onSelectEpisode: (r: ReachKey, ev: string) => void;
  onNavigate: (ws: WorkspaceId) => void;
}

export function OverviewView({
  atlas,
  currentReach,
  currentEvent,
  onSelectReach,
  onSelectEpisode,
  onNavigate,
}: OverviewViewProps) {
  const reachMeta = getReachMeta(atlas, currentReach) ?? atlas.study_reaches[0];
  const reachEpisodes = atlas.episodes.filter((e) => e.reach === reachMeta.key);
  const activeEpisode = getEpisodeMeta(atlas, reachMeta.key, currentEvent) ?? reachEpisodes[0];

  const evals = atlas.hand_transfer.evaluations;
  const compareKeys = [
    'portable_morph_ensemble',
    'hand_full_river_rf',
    'baseline_yamuna_rf',
    'nearest_yamuna',
  ];
  const aggOos = computeCrossReachAggregates(evals, compareKeys, true);

  const findingChartData = compareKeys.map((k) => {
    const meta = EVALUATION_MODELS.find((m) => m.key === k);
    return {
      name:
        k === 'portable_morph_ensemble'
          ? 'Terrain Ensemble'
          : k === 'hand_full_river_rf'
          ? 'HAND + Tributary'
          : k === 'baseline_yamuna_rf'
          ? 'Mainstem RF'
          : 'Nearest Yamuna',
      hits: aggOos[k]?.totalHits5km2 ?? 0,
      auc: aggOos[k]?.meanAuc ?? 0,
      color: meta?.color ?? '#286c70',
    };
  });

  const ensHits = aggOos.portable_morph_ensemble?.totalHits5km2 ?? 0;
  const nyHits = aggOos.nearest_yamuna?.totalHits5km2 ?? 1;
  const relativeGainPct = Math.round(((ensHits - nyHits) / Math.max(1, nyHits)) * 100);

  const distinctYears = Array.from(new Set(atlas.episodes.map((e) => e.event_key))).sort();
  const cellSideMeters = Math.round(Math.sqrt(reachMeta.cell_area_km2 * 1_000_000));

  const validCoveragePct =
    activeEpisode && activeEpisode.valid_cells + activeEpisode.missing_cells > 0
      ? (100 * activeEpisode.valid_cells) /
        (activeEpisode.valid_cells + activeEpisode.missing_cells)
      : 100;

  return (
    <div className="page-container">
      {/* Editorial Introduction & Single Primary Entry Actions */}
      <header className="page-header">
        <div>
          <h1 className="page-title">Lower Yamuna Flood Intelligence Atlas</h1>
          <p className="page-lead">
            A multi-reach GIS benchmark comparing Sentinel-1 radar change detections, terrain susceptibility
            models, and settlement and road exposure across{' '}
            <span className="num">{atlas.study_reaches.length}</span> study reaches and{' '}
            <span className="num">{atlas.episodes.length}</span> archived flood episodes.
          </p>
        </div>

        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
          <button type="button" className="btn btn-primary" onClick={() => onNavigate('atlas')}>
            Open Flood Atlas
            <ArrowRight size={15} />
          </button>
          <button type="button" className="btn" onClick={() => onNavigate('findings')}>
            Research Findings
          </button>
          <button type="button" className="btn" onClick={() => onNavigate('response')}>
            Response Planning
          </button>
        </div>
      </header>

      {/* Primary Hero: Corridor Map + Active Episode Summary */}
      <section className="grid-overview-hero" aria-label="Study region and active episode overview">
        <div className="surface-panel" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <div className="panel-header" style={{ marginBottom: 0 }}>
            <div>
              <h2 className="section-heading">Geographical Scope</h2>
              <p className="panel-subtitle">
                Six river corridors along the Lower Yamuna ({distinctYears[0]}–{distinctYears[distinctYears.length - 1]}).
                Click any window to inspect it.
              </p>
            </div>
            <StatusBadge tone="info">{reachMeta.shortLabel} active</StatusBadge>
          </div>

          <div style={{ flex: 1, minHeight: 280 }}>
            <OverviewCorridorMap
              reaches={atlas.study_reaches}
              selectedReach={reachMeta.key}
              onSelectReach={onSelectReach}
            />
          </div>

          <div className="grid-3">
            <div className="surface-subtle">
              <div className="muted" style={{ fontSize: 13 }}>Study reaches</div>
              <div className="num" style={{ fontSize: 22, fontWeight: 700, marginTop: 2 }}>
                {atlas.study_reaches.length}
              </div>
            </div>
            <div className="surface-subtle">
              <div className="muted" style={{ fontSize: 13 }}>Historical episodes</div>
              <div className="num" style={{ fontSize: 22, fontWeight: 700, marginTop: 2 }}>
                {atlas.episodes.length}
              </div>
            </div>
            <div className="surface-subtle">
              <div className="muted" style={{ fontSize: 13 }}>Analysis cell size</div>
              <div className="num" style={{ fontSize: 22, fontWeight: 700, marginTop: 2 }}>
                {cellSideMeters} m
              </div>
            </div>
          </div>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          {/* Active Selection Summary (controlled strictly by top bar) */}
          <div className="surface-panel">
            <div className="panel-header" style={{ marginBottom: 8 }}>
              <div>
                <h2 className="section-heading">{reachMeta.title}</h2>
                <p className="panel-subtitle">
                  {activeEpisode ? activeEpisode.episode_label : 'Selected historical episode'}
                </p>
              </div>
              {activeEpisode?.is_training_event && (
                <StatusBadge tone="neutral">Model training episode</StatusBadge>
              )}
            </div>

            {activeEpisode ? (
              <dl className="kv-list">
                <KvRow
                  label="Observation dates"
                  value={
                    activeEpisode.before_date && activeEpisode.during_date
                      ? `${activeEpisode.before_date} → ${activeEpisode.during_date}`
                      : activeEpisode.episode_label
                  }
                />
                <KvRow
                  label="Possible new water (SAR)"
                  value={`${fmtHa(activeEpisode.possible_water_ha, 1)} (${fmtInt(activeEpisode.radar_positive_cells)} cells)`}
                />
                <KvRow
                  label="River-level change"
                  value={
                    activeEpisode.gauge
                      ? `${fmtSignedMeters(activeEpisode.gauge.rise_m, 2)} (${fmtNum(activeEpisode.gauge.before_level_m, 2)} → ${fmtNum(activeEpisode.gauge.during_level_m, 2)} m)`
                      : 'No gauge pairing'
                  }
                />
                <KvRow
                  label="Radar coverage completeness"
                  value={
                    activeEpisode.missing_cells > 0
                      ? `${fmtNum(validCoveragePct, 1)}% (${fmtInt(activeEpisode.missing_cells)} masked)`
                      : '100% observed'
                  }
                />
              </dl>
            ) : (
              <p className="muted" style={{ margin: 0 }}>Select an episode in the top bar.</p>
            )}

            <details className="atlas-disclosure" style={{ marginTop: 12 }}>
              <summary>Station &amp; terrain grid metadata</summary>
              <dl className="kv-list" style={{ marginTop: 8 }}>
                <KvRow label="Gauge station" value={reachMeta.station} />
                <KvRow
                  label="Elevation range"
                  value={`${fmtNum(reachMeta.dem_min_m, 0)}–${fmtNum(reachMeta.dem_max_m, 0)} m (${fmtMeters(reachMeta.near_river_median_m, 1)} channel median)`}
                />
                <KvRow
                  label="Mapped channels"
                  value={reachMeta.mapped_rivers.join(', ') || 'Yamuna'}
                />
                <KvRow
                  label="Grid size"
                  value={`${reachMeta.grid_shape[0]} × ${reachMeta.grid_shape[1]} (${fmtKm2(reachMeta.total_cells * reachMeta.cell_area_km2, 1)})`}
                />
              </dl>
            </details>
          </div>

          {/* Major Finding Highlight */}
          <div className="surface-panel" style={{ flex: 1 }}>
            <div className="panel-header" style={{ marginBottom: 6 }}>
              <div>
                <h2 className="panel-title">Terrain Models vs. River-Distance Baseline</h2>
                <p className="panel-subtitle">
                  Combined possible-water hits under 5 km² inspection budgets ({aggOos.portable_morph_ensemble?.count ?? 11} out-of-sample events)
                </p>
              </div>
              <StatusBadge tone="ok">+{relativeGainPct}% out-of-sample</StatusBadge>
            </div>

            <div style={{ width: '100%', height: 150 }}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={findingChartData} layout="vertical" margin={{ top: 4, right: 20, left: 10, bottom: 2 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e4e1d8" />
                  <XAxis type="number" fontSize={12} stroke="#53616e" />
                  <YAxis type="category" dataKey="name" fontSize={12.5} stroke="#182c3b" width={118} />
                  <Tooltip formatter={(val: number) => [`${fmtInt(val)} cells`, '5 km² detections']} />
                  <Bar dataKey="hits" fill="#286c70" radius={[0, 4, 4, 0]} isAnimationActive={false} />
                </BarChart>
              </ResponsiveContainer>
            </div>

            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 8, gap: 10, flexWrap: 'wrap' }}>
              <span className="muted" style={{ fontSize: 12.5 }}>
                Scores rank spatial inspection priority under area limits; not flood probability.
              </span>
              <button type="button" className="btn btn-sm" onClick={() => onNavigate('findings')}>
                Explore full findings
              </button>
            </div>
          </div>
        </div>
      </section>

      {/* Expandable Episode Coverage Index (keeps initial view calm while keeping all 12 rows accessible) */}
      <section className="surface-panel" aria-label="Archived episode directory">
        <details>
          <summary style={{ cursor: 'pointer', fontWeight: 600, fontSize: 16, color: 'var(--text-primary)' }}>
            All {atlas.episodes.length} Archived Reach-Event Observations (click to browse or jump to Flood Atlas)
          </summary>
          <div className="table-scroll" style={{ marginTop: 14 }}>
            <table className="atlas-table">
              <thead>
                <tr>
                  <th>Reach</th>
                  <th>Episode</th>
                  <th>SAR Pass Dates</th>
                  <th className="num">Gauge Rise</th>
                  <th className="num">Valid Area</th>
                  <th className="num">Possible New Water</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {atlas.episodes.map((ep) => {
                  const isActive = ep.reach === reachMeta.key && ep.event_key === activeEpisode?.event_key;
                  const rm = getReachMeta(atlas, ep.reach);
                  return (
                    <tr key={`${ep.reach}-${ep.event_key}`} className={isActive ? 'row-highlight' : undefined}>
                      <td><strong>{rm?.shortLabel ?? ep.reach}</strong></td>
                      <td>{ep.episode_label}</td>
                      <td>{ep.before_date} → {ep.during_date}</td>
                      <td className="num">{ep.gauge ? fmtSignedMeters(ep.gauge.rise_m, 2) : '—'}</td>
                      <td className="num">{fmtKm2(ep.observed_area_km2, 1)}</td>
                      <td className="num">
                        {fmtHa(ep.possible_water_ha, 1)} ({fmtInt(ep.radar_positive_cells)})
                      </td>
                      <td style={{ textAlign: 'right' }}>
                        <button
                          type="button"
                          className="btn btn-sm"
                          onClick={() => onSelectEpisode(ep.reach, ep.event_key)}
                        >
                          Open in Atlas
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </details>
      </section>
    </div>
  );
}
