import type { ReachPayload } from '../types/flood';

interface ExposureCardProps {
  reach: ReachPayload;
  currentEvent: string;
  onOpenAnalytics: () => void;
}

export function ExposureCard({ reach, currentEvent, onOpenAnalytics }: ExposureCardProps) {
  const ev = reach.events[currentEvent];
  const m = ev?.metrics;
  const t = reach.cwc_live || {};
  const ex = reach.exposure_summary;

  return (
    <>
      <div className="card">
        <div className="card-title">
          <span>
            {reach.title} · {reach.station}
          </span>
        </div>
        <div className="metric-row">
          <span className="metric-k">Live CWC Stage</span>
          <span className="metric-v">
            {t.latest_level_m ?? '—'} m <span className="status-pill">{reach.cwc_alert}</span>
          </span>
        </div>
        <div className="metric-row">
          <span className="metric-k">24h / 12d Change</span>
          <span className="metric-v">
            {t.rise_24h_m ?? '—'} m / {t.rise_12d_m ?? '—'} m
          </span>
        </div>
        <div className="metric-row">
          <span className="metric-k">Latest Obs (IST)</span>
          <span className="metric-v">{(t.latest_timestamp_ist || '—').slice(0, 16)}</span>
        </div>
      </div>

      {ev && (
        <div className="card">
          <div className="card-title">
            <span>Equal-Area 5 km² Benchmark</span>
            <button className="action-link-btn" onClick={onOpenAnalytics}>
              View ROC / AP Plots
            </button>
          </div>
          <div className="metric-row">
            <span className="metric-k">SAR Positives</span>
            <span className="metric-v">
              {ev.pos_cells.toLocaleString()} ({ev.pos_ha} ha)
            </span>
          </div>
          {m && (
            <>
              {m.portable_morph_ensemble && (
                <div className="metric-row">
                  <span className="metric-k" style={{ color: '#fde047' }}>
                    Morph Ens (LGB+XGB+RF)
                  </span>
                  <span className="metric-v">
                    {m.portable_morph_ensemble.hits_5km2} hits (AUC{' '}
                    {m.portable_morph_ensemble.roc_auc})
                  </span>
                </div>
              )}
              <div className="metric-row">
                <span className="metric-k">HAND + Trib RF</span>
                <span className="metric-v">
                  {m.hand_full_river_rf.hits_5km2} hits (AUC {m.hand_full_river_rf.roc_auc})
                </span>
              </div>
              <div className="metric-row">
                <span className="metric-k">Yamuna-Only RF</span>
                <span className="metric-v">
                  {m.baseline_yamuna_rf.hits_5km2} hits (AUC {m.baseline_yamuna_rf.roc_auc})
                </span>
              </div>
              <div className="metric-row">
                <span className="metric-k">Nearest Full River</span>
                <span className="metric-v">
                  {m.nearest_full_rivers.hits_5km2} hits (AUC {m.nearest_full_rivers.roc_auc})
                </span>
              </div>
              <div className="metric-row">
                <span className="metric-k">Nearest Yamuna</span>
                <span className="metric-v">
                  {m.nearest_yamuna.hits_5km2} hits (AUC {m.nearest_yamuna.roc_auc})
                </span>
              </div>
            </>
          )}
        </div>
      )}

      <div className="card">
        <div className="card-title">Exposure Summary</div>
        <div className="metric-row">
          <span className="metric-k">OSM Critical Facilities</span>
          <span className="metric-v">
            {ex.facilities_total} ({ex.facilities_ahp_high} AHP High, {ex.facilities_top5} Top-5km²)
          </span>
        </div>
        {ex.builtup_proxy && (
          <>
            <div className="metric-row">
              <span className="metric-k">Built-up Pop Proxy (AHP High)</span>
              <span className="metric-v">
                ~{(ex.builtup_proxy.est_pop_in_ahp_high_risk_proxy ?? 0).toLocaleString()}
              </span>
            </div>
            <div className="metric-row">
              <span className="metric-k">Built-up Pop Proxy (Top 5km²)</span>
              <span className="metric-v">
                ~{(ex.builtup_proxy.est_pop_in_top_5km2_rf_proxy ?? 0).toLocaleString()}
              </span>
            </div>
          </>
        )}
        {ex.flood_by_landcover_ha && (
          <div className="metric-row">
            <span className="metric-k">SAR Flooded Cropland</span>
            <span className="metric-v">{ex.flood_by_landcover_ha['Cropland'] ?? 0} ha</span>
          </div>
        )}
      </div>
    </>
  );
}
