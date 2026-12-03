import { AHP_FACTOR_LABELS, METHODOLOGY_TERMINOLOGY } from '../../data/catalog';
import {
  fmtHa,
  fmtInt,
  fmtMeters,
  fmtNum,
  fmtPct,
  fmtSignedMeters,
  fmtTimestampIST,
  getArchivedGaugeSummary,
} from '../../lib/formatters';
import type { ReachKey, ResearchAtlasPayload } from '../../types/flood';
import { KvRow, StatusBadge } from '../ui/AtlasPrimitives';

interface MethodologyViewProps {
  atlas: ResearchAtlasPayload;
  onSelectEpisode: (r: ReachKey, ev: string) => void;
}

export function MethodologyView({ atlas, onSelectEpisode }: MethodologyViewProps) {
  const demAuditReaches = Object.entries(
    atlas.label_and_dem_audit.dem_canopy_urban_bias_audit.reaches
  );
  const temporalGaps = Object.entries(
    atlas.optical_and_fusion.multi_sensor_fusion.sentinel1_temporal_gaps ?? {}
  );
  const ahpEntries = Object.entries(atlas.ahp.reaches);

  return (
    <div className="page-container">
      <header className="page-header">
        <div>
          <h1 className="page-title">Methodology, Data Sources &amp; Limitations</h1>
          <p className="page-lead">
            Technical reference covering spatial coordinate systems, satellite screening rules,
            modeling assumptions, archived gauge records, and documented repository constraints across{' '}
            {atlas.study_reaches.length} study reaches and {atlas.episodes.length} historical episodes.
          </p>
        </div>
        <StatusBadge tone="neutral">
          CWC snapshot: {fmtTimestampIST(atlas.cwc_snapshot_checked_at_ist)}
        </StatusBadge>
      </header>

      {/* 1. Standardized Scientific Terminology */}
      <section aria-labelledby="meth-terms">
        <h2 id="meth-terms" className="section-heading" style={{ marginBottom: 12 }}>
          1. Definitions &amp; Interpretive Boundaries
        </h2>
        <div className="grid-2">
          {METHODOLOGY_TERMINOLOGY.map((item) => (
            <article key={item.term} className="surface-panel">
              <h3 className="panel-title">{item.term}</h3>
              <p className="muted" style={{ margin: '2px 0 8px', fontSize: 13.5 }}>
                {item.technical}
              </p>
              <p style={{ margin: 0, fontSize: 15, color: 'var(--text-secondary)', lineHeight: 1.55 }}>
                {item.explanation}
              </p>
            </article>
          ))}
        </div>
      </section>

      {/* 2. Study Reach Grid Registry & Archived Gauge Baseline */}
      <section className="surface-panel" aria-labelledby="meth-reaches">
        <div className="panel-header">
          <div>
            <h2 id="meth-reaches" className="section-heading">
              2. Corridor Spatial Grid &amp; Gauge Reference (EPSG:32644 · 30 m)
            </h2>
            <p className="panel-subtitle">
              All raster analyses align cleanly to UTM Zone 44N 30 m study windows centered on archived CWC stations.
            </p>
          </div>
        </div>

        <div className="table-scroll">
          <table className="atlas-table">
            <thead>
              <tr>
                <th>Reach</th>
                <th>CWC Station</th>
                <th>Grid Shape</th>
                <th className="num">DEM Range</th>
                <th className="num">Channel Median</th>
                <th>Mapped Tributaries</th>
                <th className="num">AHP</th>
                <th className="num">2D Depth</th>
                <th className="num">Stage Sim</th>
                <th className="num">OSM Facilities</th>
              </tr>
            </thead>
            <tbody>
              {atlas.study_reaches.map((r) => (
                <tr key={r.key}>
                  <td>
                    <strong>{r.title}</strong>
                    <div className="muted" style={{ fontSize: 12.5 }}>{r.role}</div>
                  </td>
                  <td>
                    {r.station}
                    {r.danger_level_m != null && (
                      <div className="muted" style={{ fontSize: 12 }}>
                        Warn {r.warning_level_m} m · Danger {r.danger_level_m} m
                      </div>
                    )}
                  </td>
                  <td className="num">{r.grid_shape[0]} × {r.grid_shape[1]} ({fmtInt(r.total_cells)} px)</td>
                  <td className="num">{fmtNum(r.dem_min_m, 0)}–{fmtNum(r.dem_max_m, 0)} m</td>
                  <td className="num">{r.near_river_median_m != null ? fmtMeters(r.near_river_median_m, 1) : '—'}</td>
                  <td>{r.mapped_rivers.join(', ')}</td>
                  <td className="num">{r.overlays_available.ahp ? 'Yes' : '—'}</td>
                  <td className="num">{r.overlays_available.depth ? 'Yes' : '—'}</td>
                  <td className="num">{r.has_stage_simulator ? '22 steps' : '—'}</td>
                  <td className="num">{r.facilities_count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <details className="atlas-disclosure" style={{ marginTop: 14 }}>
          <summary>Archived CWC station water-level snapshot ({fmtTimestampIST(atlas.cwc_snapshot_checked_at_ist)})</summary>
          <p className="muted" style={{ fontSize: 13.5, margin: '8px 0' }}>
            Static archived readings recorded during repository data capture—not continuous live telemetry.
          </p>
          <div className="table-scroll">
            <table className="atlas-table">
              <thead>
                <tr>
                  <th>Reach</th>
                  <th>Station</th>
                  <th className="num">Snapshot Level</th>
                  <th className="num">24h Change</th>
                  <th className="num">Warning / Danger</th>
                  <th>Recorded (IST)</th>
                </tr>
              </thead>
              <tbody>
                {atlas.study_reaches.map((r) => {
                  const gs = getArchivedGaugeSummary(r.cwc_telemetry, r.cwc_alert_status);
                  return (
                    <tr key={`cwc-${r.key}`}>
                      <td><strong>{r.shortLabel}</strong></td>
                      <td>{r.station}</td>
                      <td className="num">{gs.levelText}</td>
                      <td className="num">
                        {r.cwc_telemetry?.rise_24h_m != null
                          ? fmtSignedMeters(r.cwc_telemetry.rise_24h_m, 2)
                          : '—'}
                      </td>
                      <td className="num">
                        {r.warning_level_m != null ? `${r.warning_level_m.toFixed(1)} m` : '—'} /{' '}
                        {r.danger_level_m != null ? `${r.danger_level_m.toFixed(1)} m` : '—'}
                      </td>
                      <td>{gs.timestampText}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </details>
      </section>

      {/* 3. Complete Sentinel-1 Historical Acquisition Log */}
      <section className="surface-panel" aria-labelledby="meth-episodes">
        <div className="panel-header">
          <div>
            <h2 id="meth-episodes" className="section-heading">
              3. Historical Sentinel-1 Pass &amp; Gauge Verification Log ({atlas.episodes.length} Episodes)
            </h2>
            <p className="panel-subtitle">
              Pass dates, gauge level pairings, coverage gaps (code 255), optical cross-check state, and frozen SHA-256 verification.
            </p>
          </div>
        </div>

        <div className="table-scroll">
          <table className="atlas-table">
            <thead>
              <tr>
                <th>Reach · Episode</th>
                <th>SAR Window</th>
                <th className="num">Gauge Rise</th>
                <th className="num">Observed Cells</th>
                <th className="num">Gaps (255)</th>
                <th className="num">Possible Water</th>
                <th>Optical Status</th>
                <th>Freeze SHA</th>
              </tr>
            </thead>
            <tbody>
              {atlas.episodes.map((ep) => (
                <tr key={`${ep.reach}-${ep.event_key}`}>
                  <td>
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => onSelectEpisode(ep.reach, ep.event_key)}
                    >
                      {ep.reach_title} · {ep.episode_label}
                    </button>
                  </td>
                  <td>{ep.before_date ?? '—'} → {ep.during_date ?? '—'}</td>
                  <td className="num">{ep.gauge ? fmtSignedMeters(ep.gauge.rise_m) : '—'}</td>
                  <td className="num">{fmtInt(ep.valid_cells)}</td>
                  <td className="num">{fmtInt(ep.missing_cells)}</td>
                  <td className="num">{fmtHa(ep.possible_water_ha)} ({fmtPct(ep.prevalence_pct, 2)})</td>
                  <td>{ep.optical ? ep.optical.status.replace(/_/g, ' ') : 'Not audited'}</td>
                  <td className="mono" style={{ fontSize: 12 }}>
                    {ep.freeze?.rf_sha256 ? ep.freeze.rf_sha256.slice(0, 8) : '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* 4. Sensor, DSM & Modeling Specifications */}
      <div className="grid-2">
        <section className="surface-panel" aria-labelledby="meth-dem">
          <h2 id="meth-dem" className="section-heading" style={{ marginBottom: 6 }}>
            4. Elevation Bias, Revisit Gaps &amp; Dual-Pol Audit
          </h2>
          <p className="muted" style={{ fontSize: 13.5, margin: '0 0 12px' }}>
            {atlas.label_and_dem_audit.dem_canopy_urban_bias_audit.fabdem_status.replace(/_/g, ' ')}; Copernicus GLO-30 surface elevations include canopy and buildings.
          </p>

          <div className="table-scroll" style={{ marginBottom: 12 }}>
            <table className="atlas-table">
              <thead>
                <tr>
                  <th>Reach</th>
                  <th className="num">Tree %</th>
                  <th className="num">Built %</th>
                  <th className="num">Tree Med / P90</th>
                  <th className="num">Built Med / P90</th>
                </tr>
              </thead>
              <tbody>
                {demAuditReaches.map(([rk, st]) => (
                  <tr key={rk}>
                    <td><strong>{rk.toUpperCase()}</strong></td>
                    <td className="num">{fmtPct(st.tree_cover_pct, 1)}</td>
                    <td className="num">{fmtPct(st.built_up_pct, 1)}</td>
                    <td className="num">
                      +{fmtNum(st.median_tree_dsm_offset_vs_bare_neighbors_m, 2)} / +{fmtNum(st.p90_tree_dsm_offset_m, 2)} m
                    </td>
                    <td className="num">
                      +{fmtNum(st.median_builtup_dsm_offset_vs_bare_neighbors_m, 2)} / +{fmtNum(st.p90_builtup_dsm_offset_m, 2)} m
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {temporalGaps.length > 0 && (
            <div className="table-scroll">
              <table className="atlas-table">
                <thead>
                  <tr>
                    <th>Archive Season</th>
                    <th className="num">Passes</th>
                    <th className="num">Min Revisit</th>
                    <th>Inter-pass Gaps</th>
                  </tr>
                </thead>
                <tbody>
                  {temporalGaps.map(([label, g]) => (
                    <tr key={label}>
                      <td><strong>{label.replace(/_/g, ' ')}</strong></td>
                      <td className="num">{g.passes_count}</td>
                      <td className="num">{g.min_monsoon_revisit_days} days</td>
                      <td>{g.inter_pass_gaps_days.join(', ')} d</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section className="surface-panel" aria-labelledby="meth-sources">
          <h2 id="meth-sources" className="section-heading" style={{ marginBottom: 10 }}>
            5. AHP Specification, Datasets &amp; Constraints
          </h2>

          <div className="table-scroll" style={{ marginBottom: 12 }}>
            <table className="atlas-table">
              <thead>
                <tr>
                  <th>Reach (AHP)</th>
                  <th className="num">CR</th>
                  <th className="num">High Stays High (±20%)</th>
                </tr>
              </thead>
              <tbody>
                {ahpEntries.map(([rk, a]) => (
                  <tr key={rk}>
                    <td><strong>{rk.toUpperCase()}</strong></td>
                    <td className="num">{fmtNum(a.consistency_ratio, 4)}</td>
                    <td className="num">{fmtPct(a.high_stays_high, 1, true)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <p className="muted" style={{ fontSize: 13, margin: '0 0 12px' }}>
            Factors: {Object.values(AHP_FACTOR_LABELS).join(' · ')}. Kalpi uses empirical scales transferred from Agra (holdout AUC {fmtNum(atlas.ahp.kalpi_transferred_auc, 3)}).
          </p>

          <dl className="kv-list">
            <KvRow label="Radar imagery" value="Copernicus Sentinel-1 IW GRD (30 m VV backscatter)" />
            <KvRow label="Optical corroboration" value="Copernicus Sentinel-2 L2A (SCL cloud mask, NDWI)" />
            <KvRow label="Terrain elevation" value="Copernicus GLO-30 DEM (30 m surface model)" />
            <KvRow label="Land cover" value="ESA WorldCover v200 (2021)" />
            <KvRow
              label="Population grid"
              value={`WorldPop Global2 R2025A v1 (2023) · Local raster: ${atlas.exposure.facilities_and_population_proxy.worldpop_raster_present ? 'Yes' : 'Proxy'}`}
            />
            <KvRow label="Places & Infrastructure" value="GeoNames Places & OpenStreetMap Overpass" />
            <KvRow label="Hydrological reference" value="Central Water Commission (CWC) gauge snapshots" />
          </dl>

          <ul style={{ margin: '12px 0 0', paddingLeft: 20, fontSize: 14, color: 'var(--text-secondary)', lineHeight: 1.55 }}>
            <li>Cross-polarization VH is missing in several 2019–2021 archives, restricting vegetation detection.</li>
            <li>Public OSM facility completeness varies sharply (Agra 114 mapped; Bateshwar and Kalpi 0 mapped inside reach boxes).</li>
            <li>Persistent monsoon cloud cover prevents clear Sentinel-2 verification for most audited flood peaks.</li>
            <li>All depth and Kalpi road-severance scenarios operate on 30 m DSM elevations without bathymetry or culvert surveys.</li>
          </ul>
        </section>
      </div>
    </div>
  );
}
