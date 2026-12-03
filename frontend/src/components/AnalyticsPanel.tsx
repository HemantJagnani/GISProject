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
import { X } from 'lucide-react';
import type { AtlasManifest, ReachPayload } from '../types/flood';

interface AnalyticsPanelProps {
  manifest: AtlasManifest | null;
  reach: ReachPayload;
  currentEvent: string;
  onClose: () => void;
}

type TabKey = 'roc_ap' | 'area_budget' | 'cross_reach' | 'stage_features';

const MODEL_META: { key: string; label: string; color: string }[] = [
  { key: 'portable_morph_ensemble', label: 'Morph Ens (LGB+XGB+RF)', color: '#facc15' },
  { key: 'portable_morph_lgb', label: 'Portable LightGBM', color: '#22d3ee' },
  { key: 'portable_morph_xgb', label: 'Portable XGBoost', color: '#34d399' },
  { key: 'hand_full_river_rf', label: 'HAND + Trib RF', color: '#fb923c' },
  { key: 'baseline_yamuna_rf', label: 'Yamuna-Only RF', color: '#a78bfa' },
  { key: 'nearest_full_rivers', label: 'Nearest Full River', color: '#f472b6' },
  { key: 'nearest_yamuna', label: 'Nearest Yamuna', color: '#94a3b8' },
];

export function AnalyticsPanel({
  manifest,
  reach,
  currentEvent,
  onClose,
}: AnalyticsPanelProps) {
  const [tab, setTab] = useState<TabKey>('roc_ap');
  const [budgetMetric, setBudgetMetric] = useState<'recall' | 'hits'>('recall');
  const ev = reach.events[currentEvent];
  const curves = ev?.curves || {};

  // 1. Build merged ROC curve points for Recharts
  const rocSeries = useMemo(() => {
    const sample = curves.portable_morph_ensemble?.roc || curves.hand_full_river_rf?.roc || [];
    return sample.map(([fpr], i) => {
      const row: Record<string, number> = { fpr: Number(fpr.toFixed(3)), diag: Number(fpr.toFixed(3)) };
      MODEL_META.forEach((m) => {
        const pt = curves[m.key]?.roc?.[i];
        if (pt) row[m.key] = Number(pt[1].toFixed(4));
      });
      return row;
    });
  }, [curves]);

  // 2. Build merged PR curve points for Recharts
  const prSeries = useMemo(() => {
    const sample = curves.portable_morph_ensemble?.pr || curves.hand_full_river_rf?.pr || [];
    return sample.map(([rec], i) => {
      const row: Record<string, number> = {
        recall: Number(rec.toFixed(3)),
        baseline: Number((ev?.prevalence ?? 0).toFixed(4)),
      };
      MODEL_META.forEach((m) => {
        const pt = curves[m.key]?.pr?.[i];
        if (pt) row[m.key] = Number(pt[1].toFixed(4));
      });
      return row;
    });
  }, [curves, ev]);

  // 3. ROC-AUC & AP bar comparison for current episode
  const barData = useMemo(() => {
    const metrics = ev?.metrics || {};
    return MODEL_META.filter((m) => metrics[m.key]).map((m) => ({
      name: m.label.replace(' (LGB+XGB+RF)', ''),
      roc_auc: metrics[m.key].roc_auc ?? 0,
      ap: metrics[m.key].average_precision ?? 0,
      hits5: metrics[m.key].hits_5km2 ?? 0,
    }));
  }, [ev]);

  // 4. Area-Budget Recall curves (1, 2, 5, 10, 20 km2)
  const areaBudgetSeries = useMemo(() => {
    const budgets = [1, 2, 5, 10, 20];
    return budgets.map((km2, i) => {
      const row: Record<string, number | string> = { area: `${km2} km²` };
      MODEL_META.forEach((m) => {
        const b = curves[m.key]?.area_budget?.[i];
        if (b) {
          row[m.key] = budgetMetric === 'recall' ? Number((b.recall * 100).toFixed(2)) : b.hits;
        }
      });
      return row;
    });
  }, [curves, budgetMetric]);

  // 5. Cross-reach 12-episode summary
  const crossReachRows = useMemo(() => {
    if (!manifest) return [];
    return manifest.cross_reach_summary.map((e) => ({
      label: `${e.reach.slice(0, 4).toUpperCase()} ${e.episode.replace('July ', 'Jul ').replace('August ', 'Aug ')}`,
      reach: e.reach,
      episode: e.episode,
      rise: e.gauge_rise_m,
      pos: e.radar_positive_cells,
      ens_auc: e.models.portable_morph_ensemble?.roc_auc ?? 0,
      hand_auc: e.models.hand_full_river_rf?.roc_auc ?? 0,
      yam_auc: e.models.baseline_yamuna_rf?.roc_auc ?? 0,
      ens_ap: e.models.portable_morph_ensemble?.average_precision ?? 0,
      hand_ap: e.models.hand_full_river_rf?.average_precision ?? 0,
      ens_hits5: e.models.portable_morph_ensemble?.hits_5km2 ?? 0,
      lgb_hits5: e.models.portable_morph_lgb?.hits_5km2 ?? 0,
      hand_hits5: e.models.hand_full_river_rf?.hits_5km2 ?? 0,
      yam_hits5: e.models.baseline_yamuna_rf?.hits_5km2 ?? 0,
      ny_hits5: e.models.nearest_yamuna?.hits_5km2 ?? 0,
    }));
  }, [manifest]);

  // 6. Feature importances & Stage-Hybrid totals
  const featImpData = useMemo(() => {
    if (!manifest) return [];
    return Object.entries(manifest.feature_importance)
      .sort((a, b) => b[1] - a[1])
      .map(([k, v]) => ({ feature: k, splits: v }));
  }, [manifest]);

  const hybridTotalsData = useMemo(() => {
    if (!manifest) return [];
    return Object.entries(manifest.stage_hybrid_totals).map(([k, v]) => ({
      model: k.replace('hybrid_', 'hyb_').replace('_fixed_gate', '_fixed').replace('_loro_gate', '_loro'),
      hits: v,
    }));
  }, [manifest]);

  const activeMetrics = ev?.metrics;

  return (
    <section className="analytics-overlay glass">
      <div className="analytics-header">
        <div>
          <div style={{ fontSize: 15, fontWeight: 700 }}>
            Model Diagnostics &amp; Benchmark Analytics — {reach.title} ({ev?.label})
          </div>
          <div style={{ fontSize: 11.5, color: 'var(--muted)' }}>
            Interactive ROC-AUC, Average Precision (AP / PR-AUC), Equal-Area Budget Recall (1–20
            km²), and 12-Episode Cross-Reach Evaluation
          </div>
        </div>

        <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
          <div className="pill-group">
            {(
              [
                ['roc_ap', 'ROC-AUC & AP Curves'],
                ['area_budget', 'Area-Budget Recall'],
                ['cross_reach', '12-Event Comparison'],
                ['stage_features', 'Stage & Features'],
              ] as const
            ).map(([k, lbl]) => (
              <button
                key={k}
                className={`pill-btn ${tab === k ? 'active' : ''}`}
                onClick={() => setTab(k)}
              >
                {lbl}
              </button>
            ))}
          </div>
          <button className="pill-btn" onClick={onClose} title="Close Analytics">
            <X size={15} />
            Close
          </button>
        </div>
      </div>

      <div className="analytics-scroll">
        {/* KPI Strip */}
        <div className="kpi-strip">
          <div className="kpi-box">
            <div className="kpi-label">Morph Ens ROC-AUC</div>
            <div className="kpi-val" style={{ color: '#facc15' }}>
              {activeMetrics?.portable_morph_ensemble?.roc_auc ?? '—'}
            </div>
            <div className="kpi-sub">
              vs Yamuna-RF: {activeMetrics?.baseline_yamuna_rf?.roc_auc ?? '—'}
            </div>
          </div>
          <div className="kpi-box">
            <div className="kpi-label">Morph Ens Avg Precision (AP)</div>
            <div className="kpi-val" style={{ color: '#22d3ee' }}>
              {activeMetrics?.portable_morph_ensemble?.average_precision ?? '—'}
            </div>
            <div className="kpi-sub">
              Prevalence baseline: {((ev?.prevalence ?? 0) * 100).toFixed(2)}%
            </div>
          </div>
          <div className="kpi-box">
            <div className="kpi-label">5 km² Budget Hits</div>
            <div className="kpi-val" style={{ color: '#34d399' }}>
              {activeMetrics?.portable_morph_ensemble?.hits_5km2 ?? '—'}
            </div>
            <div className="kpi-sub">
              Recall:{' '}
              {activeMetrics?.portable_morph_ensemble
                ? `${(activeMetrics.portable_morph_ensemble.recall_5km2 * 100).toFixed(1)}%`
                : '—'}{' '}
              | Nearest Yam: {activeMetrics?.nearest_yamuna?.hits_5km2 ?? '—'}
            </div>
          </div>
          <div className="kpi-box">
            <div className="kpi-label">Best Single Model (5 km²)</div>
            <div className="kpi-val" style={{ color: '#fb923c' }}>
              {Math.max(
                activeMetrics?.portable_morph_lgb?.hits_5km2 ?? 0,
                activeMetrics?.portable_morph_xgb?.hits_5km2 ?? 0,
                activeMetrics?.portable_morph_ensemble?.hits_5km2 ?? 0,
                activeMetrics?.hand_full_river_rf?.hits_5km2 ?? 0
              )}
            </div>
            <div className="kpi-sub">Out of {ev?.pos_cells.toLocaleString() ?? '—'} SAR hits</div>
          </div>
        </div>

        {tab === 'roc_ap' && (
          <>
            <div className="charts-grid-2">
              <div className="chart-card">
                <div className="chart-title">ROC Curves (True Positive Rate vs False Positive Rate)</div>
                <div className="chart-subtitle">
                  Active reach &amp; episode: {reach.title} — {ev?.label}
                </div>
                <ResponsiveContainer width="100%" height={270}>
                  <LineChart data={rocSeries}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.08)" />
                    <XAxis dataKey="fpr" stroke="#94a3b8" fontSize={11} label={{ value: 'False Positive Rate', position: 'insideBottom', offset: -2, fill: '#94a3b8', fontSize: 10 }} />
                    <YAxis domain={[0, 1]} stroke="#94a3b8" fontSize={11} />
                    <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid rgba(255,255,255,0.15)', fontSize: 11 }} />
                    <Legend wrapperStyle={{ fontSize: 10.5 }} />
                    <Line type="monotone" dataKey="diag" name="Random (0.50)" stroke="#475569" strokeDasharray="4 4" dot={false} />
                    {MODEL_META.map((m) => (
                      <Line
                        key={m.key}
                        type="monotone"
                        dataKey={m.key}
                        name={m.label}
                        stroke={m.color}
                        strokeWidth={m.key === 'portable_morph_ensemble' ? 2.6 : 1.7}
                        dot={false}
                      />
                    ))}
                  </LineChart>
                </ResponsiveContainer>
              </div>

              <div className="chart-card">
                <div className="chart-title">Precision-Recall Curves (Average Precision / AP)</div>
                <div className="chart-subtitle">
                  Dashed line = flood prevalence ({((ev?.prevalence ?? 0) * 100).toFixed(2)}%)
                </div>
                <ResponsiveContainer width="100%" height={270}>
                  <LineChart data={prSeries}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.08)" />
                    <XAxis dataKey="recall" stroke="#94a3b8" fontSize={11} label={{ value: 'Recall', position: 'insideBottom', offset: -2, fill: '#94a3b8', fontSize: 10 }} />
                    <YAxis domain={[0, 1]} stroke="#94a3b8" fontSize={11} />
                    <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid rgba(255,255,255,0.15)', fontSize: 11 }} />
                    <Legend wrapperStyle={{ fontSize: 10.5 }} />
                    <ReferenceLine y={ev?.prevalence ?? 0} stroke="#64748b" strokeDasharray="4 4" />
                    {MODEL_META.map((m) => (
                      <Line
                        key={m.key}
                        type="monotone"
                        dataKey={m.key}
                        name={`${m.label} (AP ${curves[m.key]?.average_precision ?? '—'})`}
                        stroke={m.color}
                        strokeWidth={m.key === 'portable_morph_ensemble' ? 2.6 : 1.7}
                        dot={false}
                      />
                    ))}
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="chart-card">
              <div className="chart-title">ROC-AUC vs Average Precision (AP) Side-by-Side</div>
              <div className="chart-subtitle">
                Why both metrics matter: ROC-AUC can exceed 0.90 even when rare-event AP is modest.
              </div>
              <ResponsiveContainer width="100%" height={240}>
                <BarChart data={barData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.08)" />
                  <XAxis dataKey="name" stroke="#94a3b8" fontSize={10.5} />
                  <YAxis domain={[0, 1]} stroke="#94a3b8" fontSize={11} />
                  <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid rgba(255,255,255,0.15)', fontSize: 11 }} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="roc_auc" name="ROC-AUC" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="ap" name="Average Precision (AP)" fill="#facc15" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </>
        )}

        {tab === 'area_budget' && (
          <>
            <div className="chart-card">
              <div
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  flexWrap: 'wrap',
                  gap: 8,
                }}
              >
                <div>
                  <div className="chart-title">
                    Area-Budget Recall Curve (1, 2, 5, 10, 20 km² Inspection Budgets)
                  </div>
                  <div className="chart-subtitle">
                    Fair equal-area comparison: how many actual SAR flood cells each model captures
                    within a fixed inspection budget.
                  </div>
                </div>
                <div className="pill-group">
                  <button
                    className={`pill-btn ${budgetMetric === 'recall' ? 'active' : ''}`}
                    onClick={() => setBudgetMetric('recall')}
                  >
                    Recall (%)
                  </button>
                  <button
                    className={`pill-btn ${budgetMetric === 'hits' ? 'active' : ''}`}
                    onClick={() => setBudgetMetric('hits')}
                  >
                    Flood Hits (cells)
                  </button>
                </div>
              </div>
              <ResponsiveContainer width="100%" height={300}>
                <LineChart data={areaBudgetSeries}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.08)" />
                  <XAxis dataKey="area" stroke="#94a3b8" fontSize={11} />
                  <YAxis
                    stroke="#94a3b8"
                    fontSize={11}
                    domain={budgetMetric === 'recall' ? [0, 100] : ['auto', 'auto']}
                  />
                  <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid rgba(255,255,255,0.15)', fontSize: 11 }} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  {MODEL_META.map((m) => (
                    <Line
                      key={m.key}
                      type="monotone"
                      dataKey={m.key}
                      name={m.label}
                      stroke={m.color}
                      strokeWidth={m.key === 'portable_morph_ensemble' ? 2.8 : 2}
                      dot={{ r: 4 }}
                    />
                  ))}
                </LineChart>
              </ResponsiveContainer>
            </div>

            <div className="chart-card">
              <div className="chart-title">Exact Area-Budget Recall &amp; Hits Table</div>
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Model</th>
                    <th className="num">1 km²</th>
                    <th className="num">2 km²</th>
                    <th className="num">5 km²</th>
                    <th className="num">10 km²</th>
                    <th className="num">20 km²</th>
                    <th className="num">ROC-AUC</th>
                    <th className="num">AP</th>
                  </tr>
                </thead>
                <tbody>
                  {MODEL_META.filter((m) => activeMetrics?.[m.key]).map((m) => {
                    const d = activeMetrics![m.key];
                    return (
                      <tr key={m.key}>
                        <td style={{ color: m.color, fontWeight: 600 }}>{m.label}</td>
                        <td className="num">{d.hits_1km2 ?? '—'}</td>
                        <td className="num">{d.hits_2km2 ?? '—'}</td>
                        <td className="num">
                          <b>{d.hits_5km2}</b> ({(d.recall_5km2 * 100).toFixed(1)}%)
                        </td>
                        <td className="num">{d.hits_10km2 ?? '—'}</td>
                        <td className="num">{d.hits_20km2 ?? '—'}</td>
                        <td className="num">{d.roc_auc ?? '—'}</td>
                        <td className="num">{d.average_precision ?? '—'}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </>
        )}

        {tab === 'cross_reach' && (
          <>
            <div className="charts-grid-2">
              <div className="chart-card">
                <div className="chart-title">ROC-AUC Across All 12 Reach-Episodes</div>
                <div className="chart-subtitle">
                  Morphometry Ensemble vs HAND+Trib RF vs Yamuna-Only RF (notice Hamirpur gain!)
                </div>
                <ResponsiveContainer width="100%" height={270}>
                  <BarChart data={crossReachRows}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.08)" />
                    <XAxis dataKey="label" stroke="#94a3b8" fontSize={9.5} angle={-25} textAnchor="end" height={52} />
                    <YAxis domain={[0.4, 1]} stroke="#94a3b8" fontSize={11} />
                    <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid rgba(255,255,255,0.15)', fontSize: 11 }} />
                    <Legend wrapperStyle={{ fontSize: 10.5 }} />
                    <Bar dataKey="ens_auc" name="Morph Ens" fill="#facc15" />
                    <Bar dataKey="hand_auc" name="HAND+Trib RF" fill="#fb923c" />
                    <Bar dataKey="yam_auc" name="Yamuna-Only RF" fill="#a78bfa" />
                  </BarChart>
                </ResponsiveContainer>
              </div>

              <div className="chart-card">
                <div className="chart-title">5 km² Budget Hits Across All 12 Episodes</div>
                <div className="chart-subtitle">
                  Total 12-Event Hits: Portable LGB = 15,442 | Morph Ens = 15,276 | HAND RF = 14,741
                  | Yamuna RF = 14,063
                </div>
                <ResponsiveContainer width="100%" height={270}>
                  <BarChart data={crossReachRows}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.08)" />
                    <XAxis dataKey="label" stroke="#94a3b8" fontSize={9.5} angle={-25} textAnchor="end" height={52} />
                    <YAxis stroke="#94a3b8" fontSize={11} />
                    <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid rgba(255,255,255,0.15)', fontSize: 11 }} />
                    <Legend wrapperStyle={{ fontSize: 10.5 }} />
                    <Bar dataKey="lgb_hits5" name="Portable LightGBM" fill="#22d3ee" />
                    <Bar dataKey="ens_hits5" name="Morph Ens" fill="#facc15" />
                    <Bar dataKey="hand_hits5" name="HAND+Trib RF" fill="#fb923c" />
                    <Bar dataKey="ny_hits5" name="Nearest Yamuna" fill="#64748b" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </>
        )}

        {tab === 'stage_features' && (
          <div className="charts-grid-2">
            <div className="chart-card">
              <div className="chart-title">Stage-Hybrid Total 5 km² Hits (All 12 Episodes)</div>
              <div className="chart-subtitle">
                Combining bank proximity (low stage) with Morphometry Ensemble (high stage) reaches
                15,395 total hits.
              </div>
              <ResponsiveContainer width="100%" height={270}>
                <BarChart data={hybridTotalsData} layout="vertical" margin={{ left: 40 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.08)" />
                  <XAxis type="number" stroke="#94a3b8" fontSize={11} />
                  <YAxis type="category" dataKey="model" stroke="#94a3b8" fontSize={10} width={135} />
                  <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid rgba(255,255,255,0.15)', fontSize: 11 }} />
                  <Bar dataKey="hits" name="Total 5 km² Hits" fill="#34d399" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>

            <div className="chart-card">
              <div className="chart-title">11 Portable Morphometry Feature Importances (LightGBM)</div>
              <div className="chart-subtitle">
                River-network-agnostic splits learned on Agra July 2023 without Yamuna-only leakage.
              </div>
              <ResponsiveContainer width="100%" height={270}>
                <BarChart data={featImpData} layout="vertical" margin={{ left: 30 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.08)" />
                  <XAxis type="number" stroke="#94a3b8" fontSize={11} />
                  <YAxis type="category" dataKey="feature" stroke="#94a3b8" fontSize={10} width={125} />
                  <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid rgba(255,255,255,0.15)', fontSize: 11 }} />
                  <Bar dataKey="splits" name="Split Count" fill="#38bdf8" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
