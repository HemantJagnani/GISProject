import { useMemo, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  AHP_FACTOR_LABELS,
  EVALUATION_MODELS,
  PORTABLE_FEATURE_LABELS,
  STAGE_HYBRID_MODEL_LABELS,
} from '../../data/catalog';
import { fmtInt, fmtNum, fmtPct, fmtSignedMeters } from '../../lib/formatters';
import { computeCrossReachAggregates } from '../../lib/selectors';
import type { ReachKey, ReachPayload, ResearchAtlasPayload } from '../../types/flood';
import { KvRow, ScopeBanner, StatusBadge } from '../ui/AtlasPrimitives';

type AdvancedTab = 'roc_pr' | 'features_ablation' | 'ahp' | 'gauge_dsm';

interface ResearchFindingsViewProps {
  atlas: ResearchAtlasPayload;
  reach: ReachPayload | null;
  currentReach: ReachKey;
  currentEvent: string;
}

const CHART_TOOLTIP = {
  backgroundColor: '#ffffff',
  border: '1px solid #c2beb1',
  borderRadius: '6px',
  fontSize: '13px',
  color: '#182c3b',
};

export function ResearchFindingsView({
  atlas,
  reach,
  currentReach,
  currentEvent,
}: ResearchFindingsViewProps) {
  const [budgetScope, setBudgetScope] = useState<'episode' | 'aggregate'>('episode');
  const [budgetMetric, setBudgetMetric] = useState<'hits' | 'recall'>('hits');
  const [advTab, setAdvTab] = useState<AdvancedTab>('roc_pr');
  const [xaiFeature, setXaiFeature] = useState<string>(
    Object.keys(atlas.agra_kalpi_benchmark.xai_response_curves)[0] ?? 'elevation_rel_m'
  );

  const evals = atlas.hand_transfer.evaluations;
  const activeEpMeta = atlas.episodes.find(
    (e) => e.reach === currentReach && e.event_key === currentEvent
  );
  const activeEvData = reach?.events[currentEvent];
  const curves = activeEvData?.curves ?? {};
  const metrics = activeEvData?.metrics ?? {};

  const modelKeys = EVALUATION_MODELS.map((m) => m.key);
  const aggOos = useMemo(
    () => computeCrossReachAggregates(evals, modelKeys, true),
    [evals, modelKeys]
  );

  // Q1 Series: either active episode curve (1–20 km²) or 11-event OOS total hits
  const episodeBudgetSeries = useMemo(() => {
    const budgets = [1, 2, 5, 10, 20];
    return budgets.map((km2, i) => {
      const row: Record<string, string | number> = { area: `${km2} km²` };
      EVALUATION_MODELS.forEach((m) => {
        const pt = curves[m.key]?.area_budget?.[i];
        if (pt) {
          row[m.key] = budgetMetric === 'recall' ? Number((pt.recall * 100).toFixed(2)) : pt.hits;
        }
      });
      return row;
    });
  }, [curves, budgetMetric]);

  const aggregate5kmSeries = useMemo(() => {
    return EVALUATION_MODELS.map((m) => {
      const st = aggOos[m.key];
      const recallPct = st && st.totalPositives > 0 ? (100 * st.totalHits5km2) / st.totalPositives : 0;
      return {
        label: m.label,
        value: budgetMetric === 'recall' ? Number(recallPct.toFixed(1)) : st?.totalHits5km2 ?? 0,
      };
    });
  }, [aggOos, budgetMetric]);

  // Q2 Cross-reach 12-event bars + Stage Hybrid totals
  const crossReachBars = useMemo(
    () =>
      evals.map((e) => ({
        label: `${e.reach.slice(0, 3).toUpperCase()} ${e.episode.slice(-4)}`,
        ens_hits5: e.models.portable_morph_ensemble?.hits_5km2 ?? 0,
        hand_hits5: e.models.hand_full_river_rf?.hits_5km2 ?? 0,
        ny_hits5: e.models.nearest_yamuna?.hits_5km2 ?? 0,
        rise_m: e.gauge_rise_m,
      })),
    [evals]
  );

  const stageHybridBars = useMemo(
    () =>
      Object.entries(atlas.stage_hybrid.total_5km2_hits_across_12_events).map(([k, v]) => ({
        key: k,
        label: STAGE_HYBRID_MODEL_LABELS[k] ?? k,
        hits: v,
      })),
    [atlas.stage_hybrid]
  );

  // Q3 Hamirpur comparisons
  const ham22Frozen = atlas.hamirpur_confluence.august_2022;
  const ham23Frozen = atlas.hamirpur_confluence.july_2023;
  const ham22Hand = evals.find((e) => e.reach === 'hamirpur' && e.episode === 'August 2022');
  const ham23Hand = evals.find((e) => e.reach === 'hamirpur' && e.episode === 'July 2023');

  // Advanced: ROC & PR
  const rocSeries = useMemo(() => {
    const base = curves.portable_morph_ensemble?.roc ?? curves.hand_full_river_rf?.roc ?? [];
    return base.map(([fpr], i) => {
      const pt: Record<string, number> = { fpr: Number(fpr.toFixed(3)), diag: Number(fpr.toFixed(3)) };
      EVALUATION_MODELS.forEach((m) => {
        const c = curves[m.key]?.roc?.[i];
        if (c) pt[m.key] = Number(c[1].toFixed(4));
      });
      return pt;
    });
  }, [curves]);

  const prSeries = useMemo(() => {
    const base = curves.portable_morph_ensemble?.pr ?? curves.hand_full_river_rf?.pr ?? [];
    return base.map(([rec], i) => {
      const pt: Record<string, number> = { recall: Number(rec.toFixed(3)) };
      EVALUATION_MODELS.forEach((m) => {
        const c = curves[m.key]?.pr?.[i];
        if (c) pt[m.key] = Number(c[1].toFixed(4));
      });
      return pt;
    });
  }, [curves]);

  const akBench = atlas.agra_kalpi_benchmark.benchmark;
  const akCm = akBench.confusion_matrix;
  const akPrecision = akCm.true_positives / Math.max(1, akCm.true_positives + akCm.false_positives);

  const lgbFeatImp = useMemo(
    () =>
      Object.entries(atlas.hand_transfer.portable_lgb_feature_importance)
        .sort((a, b) => b[1] - a[1])
        .map(([k, v]) => ({ key: k, label: PORTABLE_FEATURE_LABELS[k] ?? k, splits: v })),
    [atlas.hand_transfer]
  );

  const rf7FeatImp = useMemo(
    () =>
      Object.entries(akBench.rf_feature_importance)
        .sort((a, b) => b[1] - a[1])
        .map(([k, v]) => ({ feature: k, importancePct: Number((v * 100).toFixed(2)) })),
    [akBench]
  );

  const xaiSeries = useMemo(() => {
    const curve = atlas.agra_kalpi_benchmark.xai_response_curves[xaiFeature];
    if (!curve) return [];
    return curve.grid.map((x, i) => ({
      x: Number(x.toFixed(2)),
      score: Number(curve.score[i].toFixed(4)),
    }));
  }, [atlas.agra_kalpi_benchmark.xai_response_curves, xaiFeature]);

  const ham22LowRiseCount = evals.filter((e) => e.gauge_rise_m < 1.0).length;

  return (
    <div className="page-container">
      <header className="page-header">
        <div>
          <h1 className="page-title">Research Findings</h1>
          <p className="page-lead">
            Empirical evaluation across <span className="num">{evals.length}</span> historical reach-events answering
            whether terrain models improve inspection prioritization, where they transfer or fail across river regimes,
            and what limitations remain in satellite-derived labels.
          </p>
        </div>
        <StatusBadge tone="info">
          Active context: {reach?.title ?? currentReach} · {activeEpMeta?.episode_label ?? currentEvent}
        </StatusBadge>
      </header>

      {/* QUESTION 1 */}
      <section className="surface-panel" aria-labelledby="rq-1">
        <div className="panel-header">
          <div>
            <h2 id="rq-1" className="section-heading">
              1. Does terrain-based analysis improve inspection prioritization?
            </h2>
            <p className="panel-subtitle">
              Under fixed field inspection budgets (1–20 km²), relative elevation and HAND features capture substantially more radar-detected change than river proximity alone.
            </p>
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
            <div className="seg-group" role="group" aria-label="Evaluation scope">
              <button
                type="button"
                className="seg-btn"
                aria-pressed={budgetScope === 'episode'}
                onClick={() => setBudgetScope('episode')}
              >
                Selected episode ({reach?.title.split(' ')[0]} {currentEvent})
              </button>
              <button
                type="button"
                className="seg-btn"
                aria-pressed={budgetScope === 'aggregate'}
                onClick={() => setBudgetScope('aggregate')}
              >
                Out-of-sample total (11 events @ 5 km²)
              </button>
            </div>
            <div className="seg-group" role="group" aria-label="Chart unit">
              <button
                type="button"
                className="seg-btn"
                aria-pressed={budgetMetric === 'hits'}
                onClick={() => setBudgetMetric('hits')}
              >
                Detections (cells)
              </button>
              <button
                type="button"
                className="seg-btn"
                aria-pressed={budgetMetric === 'recall'}
                onClick={() => setBudgetMetric('recall')}
              >
                Recall (%)
              </button>
            </div>
          </div>
        </div>

        {budgetScope === 'episode' ? (
          Object.keys(curves).length > 0 ? (
            <div style={{ width: '100%', height: 295, marginBottom: 14 }}>
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={episodeBudgetSeries} margin={{ top: 10, right: 20, left: 4, bottom: 5 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e4e1d8" />
                  <XAxis dataKey="area" stroke="#53616e" fontSize={13} />
                  <YAxis
                    stroke="#53616e"
                    fontSize={13}
                    label={{
                      value: budgetMetric === 'recall' ? 'Recall (%)' : 'Captured detections',
                      angle: -90,
                      position: 'insideLeft',
                      style: { fontSize: 12, fill: '#53616e' },
                    }}
                  />
                  <Tooltip contentStyle={CHART_TOOLTIP} />
                  <Legend wrapperStyle={{ fontSize: 12.5 }} />
                  {EVALUATION_MODELS.map((m) => (
                    <Line
                      key={m.key}
                      type="monotone"
                      dataKey={m.key}
                      name={m.label}
                      stroke={m.color}
                      strokeWidth={m.strokeWidth ?? 2}
                      strokeDasharray={m.dashed ? '5 4' : undefined}
                      dot={{ r: 3.5 }}
                      isAnimationActive={false}
                    />
                  ))}
                </LineChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <p className="muted">Loading episode inspection-budget curves…</p>
          )
        ) : (
          <div style={{ width: '100%', height: 295, marginBottom: 14 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={aggregate5kmSeries} layout="vertical" margin={{ top: 8, right: 24, left: 10, bottom: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e4e1d8" />
                <XAxis type="number" stroke="#53616e" fontSize={12.5} />
                <YAxis type="category" dataKey="label" stroke="#182c3b" fontSize={12.5} width={180} />
                <Tooltip contentStyle={CHART_TOOLTIP} />
                <Bar
                  dataKey="value"
                  name={budgetMetric === 'recall' ? 'Aggregate 5 km² recall (%)' : 'Aggregate 5 km² detections'}
                  fill="#286c70"
                  radius={[0, 4, 4, 0]}
                  isAnimationActive={false}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}

        <div className="table-scroll">
          <table className="atlas-table">
            <thead>
              <tr>
                <th>Model (Agra Jul 2023 trained)</th>
                <th className="num">Active 1 km²</th>
                <th className="num">Active 5 km² (Recall)</th>
                <th className="num">Active 20 km²</th>
                <th className="num">Active AUC</th>
                <th className="num">11-Event OOS 5 km²</th>
                <th className="num">Mean OOS AUC</th>
              </tr>
            </thead>
            <tbody>
              {EVALUATION_MODELS.map((m) => {
                const mm = metrics[m.key];
                const oos = aggOos[m.key];
                return (
                  <tr key={m.key}>
                    <td>
                      <strong>{m.label}</strong>
                      <div className="muted" style={{ fontSize: 12 }}>{m.technicalName}</div>
                    </td>
                    <td className="num">{fmtInt(mm?.hits_1km2)}</td>
                    <td className="num">
                      {fmtInt(mm?.hits_5km2)} ({mm?.recall_5km2 != null ? fmtPct(mm.recall_5km2, 1, true) : '—'})
                    </td>
                    <td className="num">{fmtInt(mm?.hits_20km2)}</td>
                    <td className="num">{mm?.roc_auc?.toFixed(3) ?? '—'}</td>
                    <td className="num"><strong>{fmtInt(oos?.totalHits5km2)}</strong></td>
                    <td className="num">{oos ? oos.meanAuc.toFixed(3) : '—'}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {/* QUESTION 2 */}
      <section className="surface-panel" aria-labelledby="rq-2">
        <div className="panel-header">
          <div>
            <h2 id="rq-2" className="section-heading">
              2. Do models perform consistently across reaches and river stages?
            </h2>
            <p className="panel-subtitle">
              Performance transfers well during substantial overbank rises, but terrain-only models drop behind bank proximity during shallow rises (&lt;1.0 m; {ham22LowRiseCount} episodes) unless conditioned by a stage gate.
            </p>
          </div>
        </div>

        <div className="grid-2" style={{ marginBottom: 16 }}>
          <div>
            <div style={{ fontWeight: 600, fontSize: 14, marginBottom: 6 }}>
              5 km² Hits Across All {evals.length} Reach-Events
            </div>
            <div style={{ width: '100%', height: 265 }}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={crossReachBars} margin={{ top: 6, right: 10, left: 0, bottom: 26 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e4e1d8" />
                  <XAxis dataKey="label" stroke="#53616e" fontSize={11} angle={-28} textAnchor="end" height={54} />
                  <YAxis stroke="#53616e" fontSize={12} />
                  <Tooltip contentStyle={CHART_TOOLTIP} />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="ens_hits5" name="Terrain Ensemble" fill="#286c70" isAnimationActive={false} />
                  <Bar dataKey="hand_hits5" name="HAND + Tributary RF" fill="#d97706" isAnimationActive={false} />
                  <Bar dataKey="ny_hits5" name="Nearest Yamuna" fill="#64748b" isAnimationActive={false} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div>
            <div style={{ fontWeight: 600, fontSize: 14, marginBottom: 6 }}>
              Stage-Conditioned Hybrid 12-Event Totals (5 km²)
            </div>
            <div style={{ width: '100%', height: 305 }}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={stageHybridBars} layout="vertical" margin={{ top: 6, right: 16, left: 10, bottom: 4 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e4e1d8" />
                  <XAxis type="number" stroke="#53616e" fontSize={12} />
                  <YAxis type="category" dataKey="label" stroke="#182c3b" fontSize={11} width={215} interval={0} />
                  <Tooltip contentStyle={CHART_TOOLTIP} />
                  <Bar dataKey="hits" name="12-Event 5 km² hits" fill="#182c3b" radius={[0, 4, 4, 0]} isAnimationActive={false} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>

        <details className="atlas-disclosure">
          <summary>Full 12-episode transfer &amp; stage-rise breakdown table</summary>
          <div className="table-scroll" style={{ marginTop: 10 }}>
            <table className="atlas-table">
              <thead>
                <tr>
                  <th>Reach · Episode</th>
                  <th className="num">Gauge Rise</th>
                  <th className="num">SAR Positives</th>
                  <th className="num">Random 5 km²</th>
                  <th className="num">Nearest Yamuna</th>
                  <th className="num">HAND + Trib RF</th>
                  <th className="num">Terrain Ensemble</th>
                  <th className="num">Ensemble AUC</th>
                </tr>
              </thead>
              <tbody>
                {evals.map((ev) => (
                  <tr key={`${ev.reach}-${ev.episode}`} className={ev.is_training_event ? 'row-highlight' : undefined}>
                    <td>
                      <strong style={{ textTransform: 'capitalize' }}>{ev.reach}</strong> · {ev.episode}
                      {ev.is_training_event && <span className="muted"> (Training)</span>}
                    </td>
                    <td className="num">{fmtSignedMeters(ev.gauge_rise_m, 2)}</td>
                    <td className="num">{fmtInt(ev.radar_positive_cells)}</td>
                    <td className="num">{fmtNum(ev.expected_random_5km2, 1)}</td>
                    <td className="num">{fmtInt(ev.models.nearest_yamuna?.hits_5km2)}</td>
                    <td className="num">{fmtInt(ev.models.hand_full_river_rf?.hits_5km2)}</td>
                    <td className="num"><strong>{fmtInt(ev.models.portable_morph_ensemble?.hits_5km2)}</strong></td>
                    <td className="num">{ev.models.portable_morph_ensemble?.roc_auc?.toFixed(3) ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      </section>

      {/* QUESTION 3 */}
      <section className="surface-panel" aria-labelledby="rq-3">
        <div className="panel-header">
          <div>
            <h2 id="rq-3" className="section-heading">
              3. Why does local geography matter? (Hamirpur Confluence Case Study)
            </h2>
            <p className="panel-subtitle">
              At the Yamuna–Betwa confluence, mainstem-only models fail below random chance because most floodwater detections occur on the Betwa tributary.
            </p>
          </div>
          <StatusBadge tone="neutral">Protocol-separated comparison</StatusBadge>
        </div>

        <ScopeBanner tone="info" >
          <strong>Experiment separation:</strong> Left numbers within each card preserve the original frozen 4-way benchmark (3-feature Yamuna RF vs. Euclidean river proximity). Expanded 4-feature and 11-feature full-river models are reported separately on their common reach grid.
        </ScopeBanner>

        <div className="grid-2" style={{ marginTop: 14 }}>
          {[
            { title: 'Hamirpur · August 2022 (+6.63 m rise)', frozen: ham22Frozen, hand: ham22Hand },
            { title: 'Hamirpur · July 2023 (+1.68 m rise)', frozen: ham23Frozen, hand: ham23Hand },
          ].map(({ title, frozen, hand }) => (
            <div key={title} className="surface-subtle">
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 8, gap: 8, flexWrap: 'wrap' }}>
                <strong>{title}</strong>
                <span className="muted num" style={{ fontSize: 13 }}>
                  {fmtInt(frozen.radar_positive_cells)} SAR detections (expected random 5 km²: {frozen.expected_random_hits_at_5km2})
                </span>
              </div>
              <dl className="kv-list">
                <KvRow
                  label="Yamuna-side detections"
                  value={`${fmtInt(frozen.river_proximity_groups.yamuna.positive)} (${fmtPct((100 * frozen.river_proximity_groups.yamuna.positive) / frozen.radar_positive_cells, 1)})`}
                />
                <KvRow
                  label="Betwa tributary-side detections"
                  value={`${fmtInt(frozen.river_proximity_groups.betwa.positive)} (${fmtPct((100 * frozen.river_proximity_groups.betwa.positive) / frozen.radar_positive_cells, 1)})`}
                />
                <KvRow
                  label="Frozen baseline: Nearest Yamuna (5 km²)"
                  value={`${frozen.five_km2_gain_loss_vs_yamuna.hits_nearest_yamuna} hits (AUC ${frozen.roc_auc.nearest_yamuna.toFixed(3)})`}
                />
                <KvRow
                  label="Frozen baseline: Nearest Either River"
                  value={`${frozen.five_km2_gain_loss_vs_yamuna.hits_nearest_either} hits (+${frozen.five_km2_gain_loss_vs_yamuna.gained_detections} Betwa, −${frozen.five_km2_gain_loss_vs_yamuna.lost_detections} Yamuna)`}
                />
                <KvRow
                  label="Frozen 3-feature Yamuna RF"
                  value={`${frozen.five_km2_gain_loss_vs_yamuna.hits_terrain_forest} hits (AUC ${frozen.roc_auc.terrain_forest.toFixed(3)})`}
                />
                <KvRow
                  label="Expanded 4-feat HAND + Tributary RF"
                  value={`${fmtInt(hand?.models.hand_full_river_rf?.hits_5km2)} hits (AUC ${hand?.models.hand_full_river_rf?.roc_auc?.toFixed(3) ?? '—'})`}
                />
                <KvRow
                  label="Expanded 11-feat Terrain Ensemble"
                  value={`${fmtInt(hand?.models.portable_morph_ensemble?.hits_5km2)} hits (AUC ${hand?.models.portable_morph_ensemble?.roc_auc?.toFixed(3) ?? '—'})`}
                />
              </dl>
            </div>
          ))}
        </div>
      </section>

      {/* QUESTION 4 */}
      <section className="surface-panel" aria-labelledby="rq-4">
        <div className="panel-header">
          <div>
            <h2 id="rq-4" className="section-heading">
              4. What are the limitations of satellite-derived flood labels?
            </h2>
            <p className="panel-subtitle">
              Sentinel-1 radar detections indicate possible new water, not verified ground flooding; monsoon cloud cover and permanent channel water both affect validation.
            </p>
          </div>
        </div>

        <div className="table-scroll" style={{ marginBottom: 16 }}>
          <table className="atlas-table">
            <thead>
              <tr>
                <th>Optical Cross-Check Episode</th>
                <th>Audit Target</th>
                <th className="num">Audited Cells</th>
                <th className="num">Clear Both Dates</th>
                <th className="num">Optical Land → Water</th>
                <th className="num">Cloud / Shadow Unresolved</th>
                <th>Key Finding</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(atlas.optical_and_fusion.hamirpur)
                .filter(([, h]) => Boolean(h && typeof h === 'object' && 'primary_evaluation' in h))
                .map(([key, h]) => {
                  const p = h.primary_evaluation.groups.all_radar_positive;
                  return (
                    <tr key={`ham-${key}`}>
                      <td><strong>Hamirpur · {h.episode}</strong></td>
                      <td>All SAR positives</td>
                      <td className="num">{fmtInt(p.total_cells)}</td>
                      <td className="num">{fmtInt(p.clear_both)} ({fmtPct(h.primary_evaluation.study_window_clear_pct, 1)})</td>
                      <td className="num">{fmtInt(p.land_to_water)}</td>
                      <td className="num">{fmtInt(p.unresolved)}</td>
                      <td>
                        {p.clear_both > 0
                          ? `${fmtPct(Number(p.supported_fraction_among_clear), 1, true)} of clear detections confirmed`
                          : '100% cloud-obscured during pass'}
                      </td>
                    </tr>
                  );
                })}
              {Object.entries(atlas.optical_and_fusion.fresh_disagreement).map(([key, f]) => (
                <tr key={key}>
                  <td><strong style={{ textTransform: 'capitalize' }}>{f.reach} · {f.event}</strong></td>
                  <td>5 km² disagreement</td>
                  <td className="num">{fmtInt(f.disagreement_overall.cells)}</td>
                  <td className="num">{fmtInt(f.disagreement_overall.clear_both)}</td>
                  <td className="num">{fmtInt(f.disagreement_overall.optical_new_water)}</td>
                  <td className="num">{fmtInt(f.disagreement_overall.unresolved)}</td>
                  <td>{fmtPct((100 * f.disagreement_overall.unresolved) / f.disagreement_overall.cells, 1)} cloud unresolved</td>
                </tr>
              ))}
              <tr>
                <td><strong>Agra · July 2024</strong></td>
                <td>All SAR positives</td>
                <td className="num">{fmtInt(atlas.optical_and_fusion.agra_2024.optical_comparison.radar_positive)}</td>
                <td className="num">{fmtInt(atlas.optical_and_fusion.agra_2024.optical_comparison.clear_both)}</td>
                <td className="num">{fmtInt(atlas.optical_and_fusion.agra_2024.optical_comparison.optical_new_water)}</td>
                <td className="num">{fmtInt(atlas.optical_and_fusion.agra_2024.optical_comparison.radar_positive)}</td>
                <td>{atlas.optical_and_fusion.agra_2024.sentinel2_optical_scenes_agra_july2024[0]?.tile_cloud_percent.toFixed(1)}% before-scene cloud cover</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div className="grid-2">
          <div className="surface-subtle">
            <strong style={{ display: 'block', marginBottom: 8 }}>SAR + Optical Fusion (Hamirpur Composites)</strong>
            {atlas.optical_and_fusion.multi_sensor_fusion.hamirpur_sar_optical_fusion.map((fus) => (
              <dl key={fus.episode} className="kv-list" style={{ marginBottom: 10 }}>
                <KvRow label={`${fus.episode} · Confirmed both (Tier 1)`} value={fmtInt(fus.tier1_high_conf_sar_and_optical_new_water)} />
                <KvRow label={`${fus.episode} · Optical only missed by SAR (Tier 3)`} value={fmtInt(fus.tier3_optical_only_radar_missed_new_water)} />
                <KvRow label={`${fus.episode} · Contradicted clear dry (Tier 5)`} value={fmtInt(fus.tier5_sar_pos_contradicted_by_clear_dry_optical)} />
                <KvRow label={`${fus.episode} · Combined union`} value={`${fmtInt(fus.combined_union_new_water_cells)} (+${fus.gain_over_sar_only_pct}%)`} />
              </dl>
            ))}
          </div>

          <div className="surface-subtle">
            <strong style={{ display: 'block', marginBottom: 8 }}>Permanent Channel Water Cleanup (ESA WorldCover Class 80)</strong>
            <div className="table-scroll">
              <table className="atlas-table">
                <thead>
                  <tr>
                    <th>Event</th>
                    <th className="num">In Class 80 (%)</th>
                    <th className="num">Unmasked → Cleaned Land AP</th>
                  </tr>
                </thead>
                <tbody>
                  {atlas.label_and_dem_audit.permanent_water_cleanup.evaluations.map((ev) => (
                    <tr key={ev.event}>
                      <td><strong style={{ textTransform: 'capitalize' }}>{ev.event.replace('_', ' ')}</strong></td>
                      <td className="num">{fmtPct(ev.pct_positives_in_perm_water, 1)}</td>
                      <td className="num">
                        {ev.unmasked_rf_on_land.average_precision.toFixed(3)} → <strong>{ev.cleaned_rf_on_land.average_precision.toFixed(3)}</strong>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </section>

      {/* SECTION 5: ADVANCED TECHNICAL ANALYSIS */}
      <section className="surface-panel" aria-labelledby="adv-analysis">
        <div className="panel-header">
          <div>
            <h2 id="adv-analysis" className="section-heading">
              Advanced Benchmark Analysis
            </h2>
            <p className="panel-subtitle">
              Detailed ROC/PR discrimination, feature drivers, AHP weight stability, and negative-result gauge and elevation audits.
            </p>
          </div>
        </div>

        <nav className="subtabs" aria-label="Advanced analysis sections" style={{ marginBottom: 16 }}>
          {(
            [
              ['roc_pr', 'ROC, Precision-Recall & Thresholds'],
              ['features_ablation', 'Feature Drivers, XAI & Ablation'],
              ['ahp', 'AHP Weights & Stability'],
              ['gauge_dsm', 'Gauge-LOO & Copernicus DSM Audits'],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              className="subtab-btn"
              aria-selected={advTab === id}
              onClick={() => setAdvTab(id)}
            >
              {label}
            </button>
          ))}
        </nav>

        {advTab === 'roc_pr' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
            <div className="grid-2">
              <div>
                <strong style={{ fontSize: 14, display: 'block', marginBottom: 6 }}>
                  ROC Curves — {reach?.title} ({activeEpMeta?.episode_label})
                </strong>
                <div style={{ width: '100%', height: 265 }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={rocSeries}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e4e1d8" />
                      <XAxis dataKey="fpr" stroke="#53616e" fontSize={12} />
                      <YAxis domain={[0, 1]} stroke="#53616e" fontSize={12} />
                      <Tooltip contentStyle={CHART_TOOLTIP} />
                      <Legend wrapperStyle={{ fontSize: 11.5 }} />
                      <Line type="monotone" dataKey="diag" name="Random (0.50)" stroke="#94a3b8" strokeDasharray="4 4" dot={false} isAnimationActive={false} />
                      {EVALUATION_MODELS.map((m) => (
                        <Line key={m.key} type="monotone" dataKey={m.key} name={m.label} stroke={m.color} strokeWidth={m.strokeWidth ?? 1.8} dot={false} isAnimationActive={false} />
                      ))}
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div>
                <strong style={{ fontSize: 14, display: 'block', marginBottom: 6 }}>
                  Precision–Recall (Baseline prevalence: {fmtPct(activeEvData?.prevalence ?? 0, 2, true)})
                </strong>
                <div style={{ width: '100%', height: 265 }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={prSeries}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e4e1d8" />
                      <XAxis dataKey="recall" stroke="#53616e" fontSize={12} />
                      <YAxis domain={[0, 1]} stroke="#53616e" fontSize={12} />
                      <Tooltip contentStyle={CHART_TOOLTIP} />
                      <Legend wrapperStyle={{ fontSize: 11.5 }} />
                      <ReferenceLine y={activeEvData?.prevalence ?? 0} stroke="#64748b" strokeDasharray="4 4" />
                      {EVALUATION_MODELS.map((m) => (
                        <Line
                          key={m.key}
                          type="monotone"
                          dataKey={m.key}
                          name={`${m.label} (AP ${curves[m.key]?.average_precision?.toFixed(3) ?? '—'})`}
                          stroke={m.color}
                          strokeWidth={m.strokeWidth ?? 1.8}
                          dot={false}
                          isAnimationActive={false}
                        />
                      ))}
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>

            <div className="surface-subtle">
              <strong style={{ display: 'block', marginBottom: 8 }}>
                7-Feature Agra → Kalpi Benchmark Matrix (threshold {akBench.optimal_decision_threshold.toFixed(4)})
              </strong>
              <div className="grid-4">
                <div><span className="muted">True positives:</span> <strong className="num">{fmtInt(akCm.true_positives)}</strong></div>
                <div><span className="muted">False positives:</span> <strong className="num">{fmtInt(akCm.false_positives)}</strong></div>
                <div><span className="muted">Sensitivity / Precision:</span> <strong className="num">{fmtPct(akCm.sensitivity, 1, true)} / {fmtPct(akPrecision, 1, true)}</strong></div>
                <div><span className="muted">Kalpi holdout RF AUC / AP:</span> <strong className="num">{akBench.kalpi_holdout_auc['Random Forest']} / {akBench.average_precision['Random Forest']}</strong></div>
              </div>
            </div>
          </div>
        )}

        {advTab === 'features_ablation' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
            <div className="grid-2">
              <div>
                <strong style={{ fontSize: 14, display: 'block', marginBottom: 6 }}>
                  11-Feature Portable LightGBM Split Importances
                </strong>
                <div style={{ width: '100%', height: 280 }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={lgbFeatImp} layout="vertical" margin={{ left: 10, right: 16 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e4e1d8" />
                      <XAxis type="number" stroke="#53616e" fontSize={12} />
                      <YAxis type="category" dataKey="label" stroke="#182c3b" fontSize={11.5} width={190} />
                      <Tooltip contentStyle={CHART_TOOLTIP} />
                      <Bar dataKey="splits" name="Split count" fill="#286c70" radius={[0, 3, 3, 0]} isAnimationActive={false} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div>
                <strong style={{ fontSize: 14, display: 'block', marginBottom: 6 }}>
                  7-Feature Agra RF Gini Importance (%)
                </strong>
                <div style={{ width: '100%', height: 280 }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={rf7FeatImp} layout="vertical" margin={{ left: 10, right: 16 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e4e1d8" />
                      <XAxis type="number" stroke="#53616e" fontSize={12} unit="%" />
                      <YAxis type="category" dataKey="feature" stroke="#182c3b" fontSize={11.5} width={185} />
                      <Tooltip contentStyle={CHART_TOOLTIP} />
                      <Bar dataKey="importancePct" name="Importance (%)" fill="#0284c7" radius={[0, 3, 3, 0]} isAnimationActive={false} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>

            <div className="grid-2">
              <div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6, gap: 8, flexWrap: 'wrap' }}>
                  <strong style={{ fontSize: 14 }}>Partial Dependence (XAI) Response Curve</strong>
                  <select
                    className="atlas-select"
                    aria-label="Select XAI feature"
                    value={xaiFeature}
                    onChange={(e) => setXaiFeature(e.target.value)}
                  >
                    {Object.keys(atlas.agra_kalpi_benchmark.xai_response_curves).map((k) => (
                      <option key={k} value={k}>{k}</option>
                    ))}
                  </select>
                </div>
                <div style={{ width: '100%', height: 220 }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={xaiSeries}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e4e1d8" />
                      <XAxis dataKey="x" stroke="#53616e" fontSize={12} />
                      <YAxis stroke="#53616e" fontSize={12} />
                      <Tooltip contentStyle={CHART_TOOLTIP} />
                      <Line type="monotone" dataKey="score" name="Mean predicted RF score" stroke="#286c70" strokeWidth={2.2} dot={{ r: 2.5 }} isAnimationActive={false} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div>
                <strong style={{ fontSize: 14, display: 'block', marginBottom: 6 }}>
                  Feature-Group Ablation Study (Kalpi Holdout)
                </strong>
                <div className="table-scroll">
                  <table className="atlas-table">
                    <thead>
                      <tr>
                        <th>Feature Group</th>
                        <th className="num">ROC-AUC</th>
                        <th className="num">Average Precision</th>
                      </tr>
                    </thead>
                    <tbody>
                      {Object.entries(atlas.agra_kalpi_benchmark.ablation).map(([subset, row]) => (
                        <tr key={subset}>
                          <td><strong style={{ textTransform: 'capitalize' }}>{subset.replace('_', ' ')}</strong></td>
                          <td className="num">{row.roc_auc.toFixed(4)}</td>
                          <td className="num">{row.average_precision.toFixed(4)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          </div>
        )}

        {advTab === 'ahp' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div className="table-scroll">
              <table className="atlas-table">
                <thead>
                  <tr>
                    <th>Reach</th>
                    <th className="num">CR</th>
                    <th className="num">High Stays High (±20%)</th>
                    <th className="num">All Trials Unchanged</th>
                    <th className="num">Pooled AUC (AHP vs. Dist)</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(atlas.ahp.reaches).map(([rKey, res]) => (
                    <tr key={rKey}>
                      <td><strong style={{ textTransform: 'capitalize' }}>{rKey}</strong></td>
                      <td className="num">{res.consistency_ratio.toFixed(4)}</td>
                      <td className="num">{fmtPct(res.high_stays_high, 1, true)}</td>
                      <td className="num">{fmtPct(res.same_tier_all_trials, 1, true)}</td>
                      <td className="num">{res.pooled_radar_auc.AHP.toFixed(4)} vs {res.pooled_radar_auc.Distance.toFixed(4)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="muted" style={{ margin: 0, fontSize: 13.5 }}>
              AHP pairwise factor weights: {Object.entries(Object.values(atlas.ahp.reaches)[0]?.weights ?? {}).map(([k, w]) => `${AHP_FACTOR_LABELS[k] ?? k}: ${fmtPct(w, 1, true)}`).join(' · ')}. Kalpi transfer AUC: {atlas.ahp.kalpi_transferred_auc}.
            </p>
          </div>
        )}

        {advTab === 'gauge_dsm' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
            <div className="table-scroll">
              <table className="atlas-table">
                <thead>
                  <tr>
                    <th>Held-Out Event (Gauge-LOO)</th>
                    <th className="num">Gauge Rise</th>
                    <th className="num">Distance (5 km²)</th>
                    <th className="num">Terrain RF (5 km²)</th>
                    <th className="num">Terrain + Gauge (5 km²)</th>
                    <th className="num">Physical Rule F1</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(atlas.gauge_loo_experiments.leave_one_event_out).map(([evKey, ev]) => {
                    const d5 = ev.distance_only.area_limited_recall.find((a) => a.area_limit_km2 === 5)?.hits ?? 0;
                    const t5 = ev.terrain.area_limited_recall.find((a) => a.area_limit_km2 === 5)?.hits ?? 0;
                    const tg5 = ev.terrain_and_gauge.area_limited_recall.find((a) => a.area_limit_km2 === 5)?.hits ?? 0;
                    const rule = Object.values(ev.rules_comparison)[0];
                    return (
                      <tr key={evKey}>
                        <td><strong style={{ textTransform: 'capitalize' }}>{evKey.replace('_', ' ')}</strong></td>
                        <td className="num">{fmtSignedMeters(ev.gauge_rise_m, 2)}</td>
                        <td className="num">{fmtInt(d5)}</td>
                        <td className="num">{fmtInt(t5)}</td>
                        <td className="num" style={tg5 < t5 ? { color: 'var(--status-danger-text)', fontWeight: 700 } : undefined}>{fmtInt(tg5)}</td>
                        <td className="num">{rule.f1.toFixed(3)} ({fmtPct(rule.recall, 1, true)} recall)</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div className="table-scroll">
              <table className="atlas-table">
                <thead>
                  <tr>
                    <th>Copernicus 30 m DSM Surface Bias Audit</th>
                    <th className="num">Tree + Built-Up Share</th>
                    <th className="num">Tree Median Offset</th>
                    <th className="num">Built-Up Median Offset</th>
                    <th className="num">p90 Built-Up Offset</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(atlas.label_and_dem_audit.dem_canopy_urban_bias_audit.reaches).map(([rKey, d]) => (
                    <tr key={rKey}>
                      <td><strong style={{ textTransform: 'capitalize' }}>{rKey}</strong></td>
                      <td className="num">{fmtPct(d.combined_non_bare_pct, 1)}</td>
                      <td className="num">+{d.median_tree_dsm_offset_vs_bare_neighbors_m.toFixed(2)} m</td>
                      <td className="num">+{d.median_builtup_dsm_offset_vs_bare_neighbors_m.toFixed(2)} m</td>
                      <td className="num">+{d.p90_builtup_dsm_offset_m.toFixed(2)} m</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
