import { useState } from 'react';
import { Info } from 'lucide-react';
import { AHP_FACTOR_LABELS, OVERLAY_DESCRIPTORS } from '../../data/catalog';
import {
  fmtHa,
  fmtInt,
  fmtKm2,
  fmtMeters,
  fmtNum,
  fmtPct,
  fmtSignedMeters,
  fmtTimestampIST,
} from '../../lib/formatters';
import { getEpisodeMeta, groupFacilityCategories } from '../../lib/selectors';
import type {
  BasemapKey,
  ModelOverlayKey,
  ReachPayload,
  ResearchAtlasPayload,
} from '../../types/flood';
import { FloodMap, type FacilityFilter } from '../map/FloodMap';
import { KvRow, StateNotice, StatusBadge } from '../ui/AtlasPrimitives';

type AtlasMode = 'evidence' | 'susceptibility';

interface FloodAtlasWorkbenchProps {
  atlas: ResearchAtlasPayload | null;
  reach: ReachPayload | null;
  loading: boolean;
  error: string | null;
  currentEvent: string;
  currentModel: ModelOverlayKey;
  onSelectModel: (m: ModelOverlayKey) => void;
  basemap: BasemapKey;
  onSelectBasemap: (bm: BasemapKey) => void;
  onOpenFindings: () => void;
}

export function FloodAtlasWorkbench({
  atlas,
  reach,
  loading,
  error,
  currentEvent,
  currentModel,
  onSelectModel,
  basemap,
  onSelectBasemap,
  onOpenFindings,
}: FloodAtlasWorkbenchProps) {
  const [mode, setMode] = useState<AtlasMode>('evidence');
  const [opacity, setOpacity] = useState(0.76);
  const [showTechDetails, setShowTechDetails] = useState(false);

  // Uncluttered defaults: only Rivers + primary mode layer active on entry
  const [showSarInSusceptibility, setShowSarInSusceptibility] = useState(false);
  const [showRivers, setShowRivers] = useState(true);
  const [showPriority, setShowPriority] = useState(false);
  const [showRoads, setShowRoads] = useState(false);
  const [showFacilities, setShowFacilities] = useState(false);
  const [facilityFilter, setFacilityFilter] = useState<FacilityFilter>('all');

  const epMeta = reach ? getEpisodeMeta(atlas, reach.key, currentEvent) : undefined;
  const evData = reach?.events[currentEvent];
  const facCounts = reach ? groupFacilityCategories(reach.facilities) : null;
  const activeDesc = OVERLAY_DESCRIPTORS.find((d) => d.key === currentModel);
  const ahpReach = reach ? atlas?.ahp.reaches[reach.key] : undefined;
  const builtupProxy = reach?.exposure_summary.builtup_proxy;
  const lcData = reach && currentEvent === '2023' ? atlas?.exposure.landcover[reach.key] : undefined;
  const roadExp = reach && atlas?.exposure.roads[reach.key];
  const permWaterEval =
    reach &&
    atlas?.label_and_dem_audit.permanent_water_cleanup.evaluations.find(
      (x) => x.event === `${reach.key}_${currentEvent}`
    );

  const showModel = mode === 'susceptibility';
  const showSar = mode === 'evidence' || showSarInSusceptibility;

  return (
    <div className="workbench">
      <aside className="workbench-aside" aria-label="Flood Atlas layer controls and summary">
        {/* Primary Mode Selector */}
        <div className="aside-section">
          <div className="seg-group" role="tablist" aria-label="Atlas layer mode" style={{ width: '100%' }}>
            <button
              type="button"
              role="tab"
              aria-selected={mode === 'evidence'}
              className={`seg-btn ${mode === 'evidence' ? 'active' : ''}`}
              style={{ flex: 1, justifyContent: 'center' }}
              onClick={() => setMode('evidence')}
            >
              Historical Evidence
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={mode === 'susceptibility'}
              className={`seg-btn ${mode === 'susceptibility' ? 'active' : ''}`}
              style={{ flex: 1, justifyContent: 'center' }}
              onClick={() => setMode('susceptibility')}
            >
              Susceptibility &amp; Models
            </button>
          </div>
          <p className="muted" style={{ margin: '8px 0 0', fontSize: 13, lineHeight: 1.45 }}>
            {mode === 'evidence'
              ? 'Sentinel-1 radar backscatter change (possible new water, not confirmed flood ground truth).'
              : 'Spatial terrain susceptibility and model layers (relative ranking scores, not probabilities).'}
          </p>
        </div>

        {error && (
          <div className="aside-section">
            <StateNotice title="Unable to load study reach layers" message={error} tone="danger" />
          </div>
        )}

        {loading || !reach ? (
          <div className="aside-section">
            <StateNotice title="Loading map layers…" message="Fetching geospatial rasters and vector layers." />
          </div>
        ) : (
          <>
            {/* MODE A: HISTORICAL EVIDENCE */}
            {mode === 'evidence' && (
              <div className="aside-section" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                <div>
                  <div className="aside-heading">
                    <span>{reach.title}</span>
                    <StatusBadge tone="info">{evData?.label ?? currentEvent}</StatusBadge>
                  </div>
                  <dl className="kv-list">
                    <KvRow
                      label="Pass dates"
                      value={
                        epMeta?.before_date && epMeta?.during_date
                          ? `${epMeta.before_date} → ${epMeta.during_date}`
                          : evData?.label ?? '—'
                      }
                    />
                    <KvRow
                      label="Possible new water"
                      value={`${fmtHa(evData?.pos_ha ?? epMeta?.possible_water_ha, 1)} (${fmtInt(evData?.pos_cells)} cells)`}
                    />
                    <KvRow
                      label="Observed window"
                      value={`${fmtKm2(epMeta?.observed_area_km2, 1)} (${fmtPct(evData?.prevalence, 2, true)} prev.)`}
                    />
                    {epMeta && epMeta.missing_cells > 0 && (
                      <KvRow
                        label="Masked radar gaps"
                        value={`${fmtInt(epMeta.missing_cells)} cells`}
                      />
                    )}
                    <KvRow
                      label="Matched river gauge"
                      value={
                        epMeta?.gauge
                          ? `${fmtSignedMeters(epMeta.gauge.rise_m, 2)} (${fmtNum(epMeta.gauge.before_level_m, 2)} → ${fmtNum(epMeta.gauge.during_level_m, 2)} m)`
                          : 'No overpass pair'
                      }
                    />
                    <KvRow
                      label="Sentinel-2 optical check"
                      value={
                        epMeta?.optical ? (
                          <StatusBadge tone={epMeta.optical.status === 'corroborated' ? 'ok' : 'warn'}>
                            {epMeta.optical.status === 'corroborated'
                              ? `${fmtInt(epMeta.optical.confirmed_new_water)}/${fmtInt(epMeta.optical.clear_both)} confirmed`
                              : 'Cloud obscured'}
                          </StatusBadge>
                        ) : (
                          'Not audited'
                        )
                      }
                    />
                  </dl>
                </div>

                {epMeta?.optical && (
                  <p className="muted" style={{ margin: 0, fontSize: 13 }}>
                    {epMeta.optical.note}
                  </p>
                )}

                {(lcData || roadExp || permWaterEval || epMeta?.gauge) && (
                  <details className="atlas-disclosure">
                    <summary>Land cover, road overlap &amp; gauge timing</summary>
                    <dl className="kv-list" style={{ marginTop: 8 }}>
                      {epMeta?.gauge && (
                        <>
                          <KvRow label="Gauge station" value={epMeta.gauge.station} />
                          <KvRow label="During SAR pass" value={fmtTimestampIST(epMeta.gauge.during_pass_ist)} />
                        </>
                      )}
                      {permWaterEval && (
                        <KvRow
                          label="Permanent water overlap (Class 80)"
                          value={`${fmtInt(permWaterEval.positives_inside_class80_perm_water)} (${fmtPct(permWaterEval.pct_positives_in_perm_water, 1)})`}
                        />
                      )}
                      {lcData && (
                        <>
                          <KvRow label="Cropland overlap" value={fmtHa(lcData.flood_by_landcover_ha['Cropland'] ?? 0, 1)} />
                          <KvRow label="Built-up overlap" value={fmtHa(lcData.flood_by_landcover_ha['Built-up'] ?? 0, 1)} />
                        </>
                      )}
                      {roadExp && (
                        <KvRow
                          label="Road–SAR overlap"
                          value={
                            currentEvent === '2022' && roadExp.august_2022_submerged_m != null
                              ? fmtMeters(roadExp.august_2022_submerged_m, 0)
                              : currentEvent === '2023'
                              ? `${fmtMeters(roadExp.july_2023_submerged_m, 0)} (${roadExp.july_2023_submerged_segments} segs)`
                              : 'Not audited for 2024'
                          }
                        />
                      )}
                    </dl>
                  </details>
                )}
              </div>
            )}

            {/* MODE B: SUSCEPTIBILITY & MODEL LAYERS */}
            {mode === 'susceptibility' && (
              <div className="aside-section" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                <div>
                  <div className="aside-heading">
                    <span>Thematic layer</span>
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => setShowTechDetails((v) => !v)}
                    >
                      <Info size={13} />
                      {showTechDetails ? 'Hide details' : 'Model info'}
                    </button>
                  </div>

                  <div className="choice-stack" role="group" aria-label="Susceptibility and model layers">
                    {OVERLAY_DESCRIPTORS.map((desc) => {
                      const available = Boolean(reach.overlays[desc.key]);
                      return (
                        <button
                          key={desc.key}
                          type="button"
                          className="choice-item"
                          disabled={!available}
                          aria-pressed={currentModel === desc.key}
                          onClick={() => onSelectModel(desc.key)}
                        >
                          <span>
                            <span className="choice-item-title">{desc.label}</span>
                            {showTechDetails && (
                              <span className="choice-item-sub">{desc.technicalName}</span>
                            )}
                          </span>
                          <StatusBadge
                            tone={!available ? 'neutral' : desc.category === 'scenario' ? 'warn' : 'info'}
                          >
                            {!available
                              ? 'Unavailable'
                              : desc.category === 'scenario'
                              ? 'Scenario'
                              : desc.category === 'susceptibility'
                              ? 'AHP'
                              : desc.category === 'comparison'
                              ? 'Diff'
                              : 'Ranking'}
                          </StatusBadge>
                        </button>
                      );
                    })}
                  </div>
                </div>

                {activeDesc && (
                  <p style={{ margin: 0, fontSize: 13, color: 'var(--text-secondary)', lineHeight: 1.45 }}>
                    {activeDesc.description}
                    {activeDesc.caveat ? ` (${activeDesc.caveat})` : ''}
                  </p>
                )}

                <label className="field-label">
                  <span>Layer opacity ({Math.round(opacity * 100)}%)</span>
                  <input
                    type="range"
                    min={0.1}
                    max={1}
                    step={0.05}
                    value={opacity}
                    onChange={(e) => setOpacity(parseFloat(e.target.value))}
                    style={{ accentColor: 'var(--accent-primary)' }}
                  />
                </label>

                <details className="atlas-disclosure">
                  <summary>Active episode benchmarks &amp; AHP weights</summary>
                  <div style={{ marginTop: 10, display: 'flex', flexDirection: 'column', gap: 10 }}>
                    {evData?.metrics && (
                      <dl className="kv-list">
                        {evData.metrics.portable_morph_ensemble && (
                          <KvRow
                            label="Terrain Ensemble (5 km²)"
                            value={`${fmtInt(evData.metrics.portable_morph_ensemble.hits_5km2)} hits (AUC ${evData.metrics.portable_morph_ensemble.roc_auc?.toFixed(3)})`}
                          />
                        )}
                        <KvRow
                          label="HAND + Tributary RF (5 km²)"
                          value={`${fmtInt(evData.metrics.hand_full_river_rf.hits_5km2)} hits (AUC ${evData.metrics.hand_full_river_rf.roc_auc?.toFixed(3)})`}
                        />
                        <KvRow
                          label="Nearest Yamuna (5 km²)"
                          value={`${fmtInt(evData.metrics.nearest_yamuna.hits_5km2)} hits (AUC ${evData.metrics.nearest_yamuna.roc_auc?.toFixed(3)})`}
                        />
                      </dl>
                    )}

                    {currentModel === 'ahp' && (
                      <div className="surface-subtle">
                        {ahpReach ? (
                          <dl className="kv-list">
                            {Object.entries(ahpReach.weights).map(([k, w]) => (
                              <KvRow key={k} label={AHP_FACTOR_LABELS[k] ?? k} value={fmtPct(w, 1, true)} />
                            ))}
                            <KvRow label="Consistency ratio (CR)" value={ahpReach.consistency_ratio.toFixed(4)} />
                            <KvRow label="High stays High (±20%)" value={fmtPct(ahpReach.high_stays_high, 1, true)} />
                          </dl>
                        ) : (
                          <span style={{ fontSize: 13 }}>
                            Kalpi uses Agra-transferred AHP factor scales (holdout AUC {atlas?.ahp.kalpi_transferred_auc ?? '—'}).
                          </span>
                        )}
                      </div>
                    )}

                    {builtupProxy && (
                      <dl className="kv-list">
                        <KvRow
                          label="OSM facilities (Total / Top 5 km²)"
                          value={`${reach.facilities.length} / ${reach.exposure_summary.facilities_top5}`}
                        />
                        {builtupProxy.top_5km2_rf_builtup_ha != null && (
                          <KvRow
                            label="Built-up inside Top 5 km²"
                            value={fmtHa(builtupProxy.top_5km2_rf_builtup_ha, 1)}
                          />
                        )}
                      </dl>
                    )}

                    <button type="button" className="btn btn-sm" onClick={onOpenFindings}>
                      Open full benchmark story
                    </button>
                  </div>
                </details>
              </div>
            )}

            {/* Compact Additional Map Overlays (off by default to keep map clean) */}
            <div className="aside-section">
              <details className="atlas-disclosure" style={{ borderTop: 'none', paddingTop: 0 }}>
                <summary>Additional map overlays</summary>
                <div style={{ marginTop: 8 }}>
                  {mode === 'susceptibility' && (
                    <label className="layer-toggle">
                      <span>Overlay radar detections ({evData?.label})</span>
                      <input
                        type="checkbox"
                        checked={showSarInSusceptibility}
                        onChange={(e) => setShowSarInSusceptibility(e.target.checked)}
                      />
                    </label>
                  )}
                  <label className="layer-toggle">
                    <span>Mapped rivers &amp; tributaries</span>
                    <input
                      type="checkbox"
                      checked={showRivers}
                      onChange={(e) => setShowRivers(e.target.checked)}
                    />
                  </label>
                  <label className="layer-toggle">
                    <span>Top 5 km² priority polygons</span>
                    <input
                      type="checkbox"
                      checked={showPriority}
                      onChange={(e) => setShowPriority(e.target.checked)}
                    />
                  </label>
                  <label className="layer-toggle">
                    <span>
                      Mapped OSM roads{reach.roads.features.length === 0 ? ' (Agra & Kalpi only)' : ''}
                    </span>
                    <input
                      type="checkbox"
                      checked={showRoads && reach.roads.features.length > 0}
                      disabled={reach.roads.features.length === 0}
                      onChange={(e) => setShowRoads(e.target.checked)}
                    />
                  </label>
                  <label className="layer-toggle">
                    <span>Public facilities ({reach.facilities.length})</span>
                    <input
                      type="checkbox"
                      checked={showFacilities && reach.facilities.length > 0}
                      disabled={reach.facilities.length === 0}
                      onChange={(e) => setShowFacilities(e.target.checked)}
                    />
                  </label>

                  {showFacilities && facCounts && facCounts.total > 0 && (
                    <div className="seg-group" role="group" aria-label="Filter facilities" style={{ marginTop: 6 }}>
                      {(
                        [
                          ['all', `All (${facCounts.total})`],
                          ['medical', `Medical (${facCounts.medical})`],
                          ['education', `Education (${facCounts.education})`],
                          ['civic', `Civic (${facCounts.civic})`],
                        ] as const
                      ).map(([k, lbl]) => (
                        <button
                          key={k}
                          type="button"
                          className="seg-btn"
                          aria-pressed={facilityFilter === k}
                          onClick={() => setFacilityFilter(k)}
                        >
                          {lbl}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              </details>
            </div>
          </>
        )}
      </aside>

      <FloodMap
        reach={reach}
        currentEvent={currentEvent}
        currentModel={currentModel}
        basemap={basemap}
        onSelectBasemap={onSelectBasemap}
        opacity={opacity}
        layers={{
          sar: showSar,
          rivers: showRivers,
          priority: showPriority,
          roads: showRoads,
          facilities: showFacilities,
        }}
        facilityFilter={facilityFilter}
        showModel={showModel}
        allowProbe={true}
        showModelScoresInProbe={mode === 'susceptibility'}
      />
    </div>
  );
}
