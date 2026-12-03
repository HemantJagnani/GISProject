import { useState } from 'react';
import { ChevronDown, ChevronUp } from 'lucide-react';
import { AHP_TIER_META, OVERLAY_DESCRIPTORS } from '../../data/catalog';
import { SYMBOL_SVGS } from '../../lib/mapSymbols';
import type { ModelOverlayKey } from '../../types/flood';

interface MapLegendProps {
  activeModel?: ModelOverlayKey | null;
  showModel?: boolean;
  showSar?: boolean;
  showStageScenario?: boolean;
  stageMeters?: number | null;
  showRivers?: boolean;
  hasBetwaOrTrib?: boolean;
  showPriority?: boolean;
  showRoads?: boolean;
  hasSubmergedRoads?: boolean;
  showFacilities?: boolean;
  hasClusteredFacilities?: boolean;
  showCandidateRoute?: boolean;
  showScenarioRoute?: boolean;
  showSettlementCircle?: boolean;
  hasPartialCoverage?: boolean;
  showNeighborSettlements?: boolean;
  hasLocalAssets?: boolean;
}

function SymbolSwatch({ html }: { html: string }) {
  return (
    <span
      style={{ display: 'inline-flex', alignItems: 'center', justifyContent: 'center', width: 16, height: 16, flexShrink: 0 }}
      dangerouslySetInnerHTML={{ __html: html }}
    />
  );
}

export function MapLegend({
  activeModel = null,
  showModel = false,
  showSar = false,
  showStageScenario = false,
  stageMeters = null,
  showRivers = false,
  hasBetwaOrTrib = false,
  showPriority = false,
  showRoads = false,
  hasSubmergedRoads = false,
  showFacilities = false,
  hasClusteredFacilities = false,
  showCandidateRoute = false,
  showScenarioRoute = false,
  showSettlementCircle = false,
  hasPartialCoverage = false,
  showNeighborSettlements = false,
  hasLocalAssets = false,
}: MapLegendProps) {
  const [collapsed, setCollapsed] = useState(false);
  const modelMeta = activeModel ? OVERLAY_DESCRIPTORS.find((d) => d.key === activeModel) : null;

  const hasAnyLayer =
    (showModel && Boolean(modelMeta)) ||
    showSar ||
    showStageScenario ||
    showRivers ||
    showPriority ||
    showRoads ||
    showFacilities ||
    showCandidateRoute ||
    showScenarioRoute ||
    showSettlementCircle ||
    hasLocalAssets;

  if (!hasAnyLayer) return null;

  return (
    <div className="map-float-card map-legend-dock" aria-label="Map legend">
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: 8,
          marginBottom: collapsed ? 0 : 6,
        }}
      >
        <span style={{ fontWeight: 600, fontSize: 12.5, color: 'var(--text-primary)' }}>
          Map legend
        </span>
        <button
          type="button"
          onClick={() => setCollapsed((v) => !v)}
          aria-expanded={!collapsed}
          aria-label={collapsed ? 'Expand map legend' : 'Collapse map legend'}
          style={{
            border: 'none',
            background: 'transparent',
            cursor: 'pointer',
            padding: 2,
            color: 'var(--text-secondary)',
            display: 'inline-flex',
          }}
        >
          {collapsed ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
        </button>
      </div>

      {!collapsed && (
        <>
          {showModel && modelMeta && (
            <div style={{ marginBottom: 7, paddingBottom: 7, borderBottom: '1px solid var(--border-hairline)' }}>
              <div style={{ fontWeight: 600, fontSize: 12, color: 'var(--text-primary)' }}>
                {modelMeta.label}
              </div>
              {modelMeta.legendKind === 'ahp' && (
                <>
                  <div
                    style={{
                      display: 'flex',
                      height: 8,
                      borderRadius: 2,
                      overflow: 'hidden',
                      margin: '5px 0 3px',
                      border: '1px solid var(--border-hairline)',
                    }}
                  >
                    {AHP_TIER_META.map((t) => (
                      <div key={t.tier} style={{ flex: 1, background: t.color }} title={t.label} />
                    ))}
                  </div>
                  <div className="legend-scale">
                    <span>1 Very low</span>
                    <span>3 Moderate</span>
                    <span>5 Very high</span>
                  </div>
                </>
              )}
              {modelMeta.legendKind === 'depth' && (
                <>
                  <div
                    className="legend-gradient"
                    style={{ background: 'linear-gradient(90deg,#eff6ff,#60a5fa,#1d4ed8,#1e3a8a)' }}
                  />
                  <div className="legend-scale">
                    <span>0.0 m</span>
                    <span>1.7 m</span>
                    <span>3.5+ m</span>
                  </div>
                </>
              )}
              {modelMeta.legendKind === 'diff' && (
                <div className="legend-swatches" style={{ marginTop: 4 }}>
                  <span className="legend-swatch-item">
                    <span className="legend-swatch" style={{ background: '#10b981' }} />
                    Both top 5 km²
                  </span>
                  <span className="legend-swatch-item">
                    <span className="legend-swatch" style={{ background: '#f59e0b' }} />
                    Ensemble only
                  </span>
                  <span className="legend-swatch-item">
                    <span className="legend-swatch" style={{ background: '#a855f7' }} />
                    Mainstem RF only
                  </span>
                </div>
              )}
              {modelMeta.legendKind === 'score' && (
                <>
                  <div
                    className="legend-gradient"
                    style={{ background: 'linear-gradient(90deg,#ffffb2,#fecc5c,#fd8d3c,#f03b20,#bd0026)' }}
                  />
                  <div className="legend-scale">
                    <span>Lower priority</span>
                    <span>Higher priority</span>
                  </div>
                </>
              )}
            </div>
          )}

          <div className="legend-swatches">
            {showSar && (
              <span className="legend-swatch-item">
                <span className="legend-swatch" style={{ background: '#38bdf8', border: '1px solid #0284c7' }} />
                Possible new water (SAR)
              </span>
            )}
            {showStageScenario && (
              <span className="legend-swatch-item">
                <span className="legend-swatch" style={{ background: '#5b21b6' }} />
                Simulated stage ({stageMeters != null ? `${stageMeters.toFixed(1)} m` : 'scenario'})
              </span>
            )}
            {showRivers && (
              <span className="legend-swatch-item">
                <span className="legend-swatch" style={{ background: '#0284c7' }} />
                Yamuna
              </span>
            )}
            {showRivers && hasBetwaOrTrib && (
              <span className="legend-swatch-item">
                <span className="legend-swatch" style={{ background: '#b45309' }} />
                Tributaries
              </span>
            )}
            {showPriority && (
              <span className="legend-swatch-item">
                <span className="legend-swatch" style={{ background: 'rgba(190,18,60,0.35)', border: '1px solid #be123c' }} />
                Top 5 km² priority zones
              </span>
            )}
            {showRoads && (
              <span className="legend-swatch-item">
                <span className="legend-swatch" style={{ background: '#475569' }} />
                Mapped roads
              </span>
            )}
            {showRoads && hasSubmergedRoads && (
              <span className="legend-swatch-item">
                <span className="legend-swatch" style={{ background: '#dc2626' }} />
                Road–radar overlap
              </span>
            )}
            {showSettlementCircle && (
              <>
                <span className="legend-swatch-item">
                  <SymbolSwatch html={SYMBOL_SVGS.settlementSelected} />
                  Selected settlement
                </span>
                <span className="legend-swatch-item">
                  <span className="legend-swatch round" style={{ background: 'transparent', border: '1.8px dashed #182c3b' }} />
                  500 m inspection radius (~78.5 ha)
                </span>
                {hasPartialCoverage && (
                  <span className="legend-swatch-item">
                    <span className="legend-swatch" style={{ background: 'rgba(105,118,130,0.45)', border: '1px dashed #53616e' }} />
                    Unobserved sector (not dry)
                  </span>
                )}
              </>
            )}
            {showNeighborSettlements && (
              <span className="legend-swatch-item">
                <SymbolSwatch html={SYMBOL_SVGS.settlement} />
                Queue settlement
              </span>
            )}
            {hasLocalAssets && (
              <span className="legend-swatch-item">
                <SymbolSwatch html={SYMBOL_SVGS.shelterUnverified} />
                Imported asset (unverified)
              </span>
            )}
            {showCandidateRoute && (
              <>
                <span className="legend-swatch-item">
                  <span className="legend-swatch" style={{ background: '#475569' }} />
                  Shortest mapped route
                </span>
                <span className="legend-swatch-item">
                  <span className="legend-swatch" style={{ background: '#0d9488' }} />
                  Avoiding radar water
                </span>
                <span className="legend-swatch-item">
                  <span className="legend-swatch" style={{ background: '#d97706' }} />
                  Approach gap
                </span>
              </>
            )}
            {showScenarioRoute && (
              <>
                <span className="legend-swatch-item">
                  <span className="legend-swatch" style={{ background: '#0d9488' }} />
                  Passable route segment
                </span>
                <span className="legend-swatch-item">
                  <span className="legend-swatch" style={{ background: '#dc2626' }} />
                  Inundated at stage
                </span>
              </>
            )}
            {showFacilities && (
              <>
                <span className="legend-swatch-item">
                  <SymbolSwatch html={SYMBOL_SVGS.medical} />
                  Medical
                </span>
                <span className="legend-swatch-item">
                  <SymbolSwatch html={SYMBOL_SVGS.education} />
                  Education
                </span>
                <span className="legend-swatch-item">
                  <SymbolSwatch html={SYMBOL_SVGS.civic} />
                  Civic / Police
                </span>
                {hasClusteredFacilities && (
                  <span className="muted" style={{ fontSize: 11, width: '100%', marginTop: 2 }}>
                    Dense clusters shown at reach zoom; zoom in to expand.
                  </span>
                )}
              </>
            )}
          </div>
        </>
      )}
    </div>
  );
}
