import { useEffect, useMemo, useState, type ChangeEvent } from 'react';
import {
  ArrowRight,
  Download,
  FileJson,
  MapPin,
  Printer,
  Route,
  Search,
  Trash2,
  Upload,
} from 'lucide-react';
import {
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
import { compareAccess } from '../../lib/accessRoutes';
import { useResponseGeometry } from '../../hooks/useFloodData';
import { fmtHa, fmtInt, fmtMeters, fmtNum, fmtPct, fmtPopEstimate } from '../../lib/formatters';
import {
  filterAndClassifySites,
  getReachMeta,
  getSiteCoverageTag,
  type SiteFilterMode,
} from '../../lib/selectors';
import type {
  AccessStage,
  BasemapKey,
  InspectionSite,
  ReachKey,
  ReachPayload,
  ResearchAtlasPayload,
  ResponseExercise,
} from '../../types/flood';
import { FloodMap } from '../map/FloodMap';
import { KvRow, ScopeBanner, StateNotice, StatusBadge } from '../ui/AtlasPrimitives';

const CHECK_STATES = ['To check', 'Checked', 'Road blocked', 'Water observed'] as const;
type CheckState = (typeof CHECK_STATES)[number];

const SHELTER_STATES = ['Unverified', 'Open', 'Closed', 'At capacity'] as const;
type ShelterState = (typeof SHELTER_STATES)[number];

const ASSET_KINDS = ['Shelter', 'Embankment', 'Drainage crossing'] as const;
type AssetKind = (typeof ASSET_KINDS)[number];

export interface FieldCheck {
  status: CheckState;
  note: string;
  recordedAt: string;
  shelter?: ShelterState;
  availableSpaces?: number | null;
}

export interface LocalAsset {
  id: string;
  name: string;
  kind: AssetKind;
  center: [number, number];
  source: string;
  checkedOn: string;
  status: string;
  availableSpaces?: number;
}

type ResponseMode = 'settlements' | 'scenarios';
type SecondaryTab = 'recurrence' | 'assets' | 'fieldlog';

function isLocalAsset(value: unknown): value is LocalAsset {
  if (!value || typeof value !== 'object') return false;
  const item = value as Partial<LocalAsset>;
  return (
    typeof item.id === 'string' &&
    /^[a-z0-9-]{1,80}$/i.test(item.id) &&
    typeof item.name === 'string' &&
    item.name.trim().length > 0 &&
    item.name.length <= 120 &&
    ASSET_KINDS.includes(item.kind as AssetKind) &&
    Array.isArray(item.center) &&
    item.center.length === 2 &&
    typeof item.center[0] === 'number' &&
    Number.isFinite(item.center[0]) &&
    Math.abs(item.center[0]) <= 90 &&
    typeof item.center[1] === 'number' &&
    Number.isFinite(item.center[1]) &&
    Math.abs(item.center[1]) <= 180 &&
    typeof item.source === 'string' &&
    item.source.trim().length > 0 &&
    item.source.length <= 250 &&
    typeof item.status === 'string' &&
    item.status.length <= 100 &&
    typeof item.checkedOn === 'string' &&
    /^\d{4}-\d{2}-\d{2}$/.test(item.checkedOn) &&
    Number.isFinite(Date.parse(item.checkedOn)) &&
    (item.availableSpaces === undefined ||
      (typeof item.availableSpaces === 'number' &&
        Number.isSafeInteger(item.availableSpaces) &&
        item.availableSpaces >= 0))
  );
}

function isCheck(value: unknown): value is FieldCheck {
  if (!value || typeof value !== 'object') return false;
  const check = value as Partial<FieldCheck>;
  return (
    CHECK_STATES.includes(check.status as CheckState) &&
    typeof check.note === 'string' &&
    check.note.length <= 500 &&
    typeof check.recordedAt === 'string' &&
    Number.isFinite(Date.parse(check.recordedAt)) &&
    (check.shelter === undefined || SHELTER_STATES.includes(check.shelter as ShelterState)) &&
    (check.availableSpaces === undefined ||
      check.availableSpaces === null ||
      (typeof check.availableSpaces === 'number' &&
        Number.isSafeInteger(check.availableSpaces) &&
        check.availableSpaces >= 0))
  );
}

const ASSET_SCHEMA_EXAMPLE = JSON.stringify(
  [
    {
      id: 'kalpi-block-school',
      name: 'Kalpi Block Relief School (example)',
      kind: 'Shelter',
      center: [26.121, 79.749],
      source: 'Local revenue / block survey list',
      checkedOn: '2026-12-03',
      status: 'Planned shelter — unverified locally',
    },
  ],
  null,
  2
);

interface ResponseWorkbenchProps {
  atlas: ResearchAtlasPayload | null;
  reach: ReachPayload | null;
  exercise: ResponseExercise | null;
  loading: boolean;
  error: string | null;
  currentReach: ReachKey;
  currentEvent: string;
  basemap: BasemapKey;
  onSelectBasemap: (bm: BasemapKey) => void;
  onSelectReach: (r: ReachKey, explicitReason?: string) => void;
}

export function ResponseWorkbench({
  atlas,
  reach,
  exercise,
  loading,
  error,
  currentReach,
  currentEvent,
  basemap,
  onSelectBasemap,
  onSelectReach,
}: ResponseWorkbenchProps) {
  const [mode, setMode] = useState<ResponseMode>('settlements');
  const [secondaryTab, setSecondaryTab] = useState<SecondaryTab>('recurrence');

  // Settlement triage state
  const [selectedId, setSelectedId] = useState<string>('');
  const [query, setQuery] = useState('');
  const [filterMode, setFilterMode] = useState<SiteFilterMode>('all');
  const [showAllSites, setShowAllSites] = useState(false);

  // Local field logs & shelters
  const [checks, setChecks] = useState<Record<string, FieldCheck>>({});
  const [assets, setAssets] = useState<LocalAsset[]>([]);
  const [assetError, setAssetError] = useState<string | null>(null);
  const [checkImportStatus, setCheckImportStatus] = useState<string | null>(null);
  const [showSchemaHelp, setShowSchemaHelp] = useState(false);

  // Access routing & scenarios
  const [targetId, setTargetId] = useState<string>('');
  const [showCandidateOnMap, setShowCandidateOnMap] = useState(false);
  const [assetFocus, setAssetFocus] = useState<{ name: string; center: [number, number] } | null>(null);

  const [stageIndex, setStageIndex] = useState(0);
  const [showStageMask, setShowStageMask] = useState(true);
  const [showSeveranceRoute, setShowSeveranceRoute] = useState(false);
  const [routingStageIdx, setRoutingStageIdx] = useState(0);
  const [showDepthOverlay, setShowDepthOverlay] = useState(false);
  const [scenarioOrigId, setScenarioOrigId] = useState('');
  const [scenarioDestId, setScenarioDestId] = useState('');
  const [showScenarioNetRoute, setShowScenarioNetRoute] = useState(false);

  // Minimal clean map layer defaults
  const [showSar, setShowSar] = useState(true);
  const [showRivers, setShowRivers] = useState(true);
  const [showRoads, setShowRoads] = useState(false);
  const [showFacilities, setShowFacilities] = useState(false);

  const reachMeta = getReachMeta(atlas, currentReach);
  const responseGeometry = useResponseGeometry(
    currentReach,
    currentEvent,
    Boolean(exercise) && mode === 'settlements'
  );
  const storageKey = exercise ? `gisproject:${exercise.reach}-${exercise.event}-exercise:v1` : '';
  const assetKey = exercise ? `gisproject:${exercise.reach}-local-assets:v1` : '';

  useEffect(() => {
    setAssetError(null);
    setCheckImportStatus(null);
    setAssetFocus(null);
    setShowCandidateOnMap(false);
    setShowSeveranceRoute(false);
    setShowDepthOverlay(false);
    setShowScenarioNetRoute(false);
    setStageIndex(0);
    setRoutingStageIdx(0);
    if (!exercise) return;

    try {
      const savedChecks = JSON.parse(localStorage.getItem(storageKey) || '{}');
      if (savedChecks && typeof savedChecks === 'object' && !Array.isArray(savedChecks)) {
        const clean: Record<string, FieldCheck> = {};
        for (const [k, v] of Object.entries(savedChecks)) {
          if (isCheck(v)) clean[k] = v;
        }
        setChecks(clean);
      } else {
        setChecks({});
      }
    } catch {
      setChecks({});
    }

    try {
      const savedAssets = JSON.parse(localStorage.getItem(assetKey) || '[]');
      if (Array.isArray(savedAssets)) {
        setAssets(savedAssets.filter(isLocalAsset));
      } else {
        setAssets([]);
      }
    } catch {
      setAssets([]);
    }
  }, [exercise?.reach, exercise?.event, storageKey, assetKey]);

  useEffect(() => {
    if (!exercise?.sites.length) {
      setSelectedId('');
      setScenarioOrigId('');
      setScenarioDestId('');
      return;
    }
    setSelectedId((prev) =>
      exercise.sites.some((s) => s.id === prev) ? prev : exercise.sites[0].id
    );
    const first = exercise.sites[0];
    const cleanAlt =
      exercise.sites.find((s) => s.id !== first.id && s.radar_cells === 0) ??
      exercise.sites[1] ??
      first;
    setScenarioOrigId(first.id);
    setScenarioDestId(cleanAlt.id);
  }, [exercise]);

  // Keep Kalpi Tari Bulanda routing stage synced smoothly with stage slider
  const stageSim = reach?.stage_sim ?? null;
  const activeFrame = stageSim ? stageSim.frames[stageIndex] ?? stageSim.frames[0] : null;
  const routing = exercise?.routing ?? null;

  useEffect(() => {
    if (!stageSim || !routing || !activeFrame) return;
    let bestIdx = 0;
    let bestDiff = Infinity;
    routing.stages.forEach((st, idx) => {
      const d = Math.abs(st.gauge_stage_m - activeFrame.stage_m);
      if (d < bestDiff) {
        bestDiff = d;
        bestIdx = idx;
      }
    });
    setRoutingStageIdx(bestIdx);
  }, [stageSim, routing, activeFrame?.stage_m]);

  const filteredSites = useMemo(() => {
    if (!exercise) return [];
    return filterAndClassifySites(exercise.sites, query, filterMode, checks);
  }, [exercise, query, filterMode, checks]);

  const visibleSites = useMemo(() => {
    if (showAllSites || filteredSites.length <= 8) return filteredSites;
    const base = filteredSites.slice(0, 8);
    const active = filteredSites.find((s) => s.id === selectedId);
    if (active && !base.some((s) => s.id === active.id)) return [...base, active];
    return base;
  }, [filteredSites, showAllSites, selectedId]);

  const selectedSite: InspectionSite | undefined = useMemo(() => {
    if (!exercise?.sites.length) return undefined;
    return exercise.sites.find((s) => s.id === selectedId) ?? exercise.sites[0];
  }, [exercise, selectedId]);

  useEffect(() => {
    if (!exercise || !selectedSite) {
      setTargetId('');
      return;
    }
    if (assets.length > 0) {
      setTargetId(`asset:${assets[0].id}`);
      return;
    }
    const cleanAlt =
      exercise.sites.find((s) => s.id !== selectedSite.id && s.radar_cells === 0) ??
      exercise.sites.find((s) => s.id !== selectedSite.id);
    setTargetId(cleanAlt ? `site:${cleanAlt.id}` : '');
  }, [exercise, selectedSite?.id, assets]);

  const targetDestination = useMemo(() => {
    if (!exercise || !targetId) return null;
    if (targetId.startsWith('asset:')) {
      const a = assets.find((item) => item.id === targetId.slice(6));
      return a ? { label: `${a.name} (${a.kind})`, center: a.center } : null;
    }
    if (targetId.startsWith('site:')) {
      const s = exercise.sites.find((item) => item.id === targetId.slice(5));
      return s ? { label: `${s.name} (${s.kind})`, center: s.center } : null;
    }
    return null;
  }, [exercise, assets, targetId]);

  const candidateAccess = useMemo(() => {
    if (!exercise || !selectedSite || !targetDestination) return null;
    return compareAccess(exercise.access_network, selectedSite, {
      center: targetDestination.center,
    });
  }, [exercise, selectedSite, targetDestination]);

  const scenarioNetAccess = useMemo(() => {
    if (!exercise || !scenarioOrigId || !scenarioDestId || scenarioOrigId === scenarioDestId) {
      return null;
    }
    const o = exercise.sites.find((s) => s.id === scenarioOrigId);
    const d = exercise.sites.find((s) => s.id === scenarioDestId);
    if (!o || !d) return null;
    return compareAccess(exercise.access_network, o, d);
  }, [exercise, scenarioOrigId, scenarioDestId]);

  const activeScenarioStage: AccessStage | null = useMemo(() => {
    if (!routing || !showSeveranceRoute) return null;
    return routing.stages[routingStageIdx] ?? routing.stages[0] ?? null;
  }, [routing, showSeveranceRoute, routingStageIdx]);

  const stageCurveData = useMemo(() => {
    if (!atlas) return [];
    return atlas.scenarios.kalpi_stage_curves.stages.map((s) => ({
      stage_m: s.gauge_stage_m,
      inundated_area_ha: s.inundated_area_ha,
      submerged_road_km: s.submerged_road_km,
    }));
  }, [atlas]);

  function jumpToStageMeters(targetMeters: number) {
    if (!stageSim) return;
    let bestIdx = 0;
    let bestDiff = Infinity;
    stageSim.frames.forEach((f, idx) => {
      const d = Math.abs(f.stage_m - targetMeters);
      if (d < bestDiff) {
        bestDiff = d;
        bestIdx = idx;
      }
    });
    setStageIndex(bestIdx);
  }

  function persistChecks(next: Record<string, FieldCheck>) {
    setChecks(next);
    if (storageKey) localStorage.setItem(storageKey, JSON.stringify(next));
  }

  function updateSiteCheck(siteId: string, patch: Partial<FieldCheck>) {
    const existing: FieldCheck = checks[siteId] ?? {
      status: 'To check',
      note: '',
      recordedAt: new Date().toISOString(),
    };
    persistChecks({
      ...checks,
      [siteId]: { ...existing, ...patch, recordedAt: new Date().toISOString() },
    });
  }

  function handleImportAssets(e: ChangeEvent<HTMLInputElement>) {
    setAssetError(null);
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file || !reach) return;

    const reader = new FileReader();
    reader.onload = () => {
      try {
        const parsed = JSON.parse(String(reader.result));
        if (!Array.isArray(parsed)) {
          setAssetError('Expected a JSON array of shelter, embankment, or crossing records.');
          return;
        }
        const valid: LocalAsset[] = [];
        const b = reach.bounds;
        for (const item of parsed) {
          if (!isLocalAsset(item)) {
            setAssetError(
              'Validation error: each entry requires id, name, kind (Shelter | Embankment | Drainage crossing), center [lat, lon], source, checkedOn (YYYY-MM-DD), and status.'
            );
            return;
          }
          const [lat, lon] = item.center;
          if (lat < b[0] - 0.02 || lat > b[2] + 0.02 || lon < b[1] - 0.02 || lon > b[3] + 0.02) {
            setAssetError(`"${item.name}" lies outside ${reach.title} study bounds.`);
            return;
          }
          valid.push(item);
        }
        setAssets(valid);
        if (assetKey) localStorage.setItem(assetKey, JSON.stringify(valid));
        if (valid.length > 0) {
          setTargetId(`asset:${valid[0].id}`);
          setAssetFocus({ name: valid[0].name, center: valid[0].center });
        }
      } catch {
        setAssetError('Could not parse JSON file.');
      }
    };
    reader.readAsText(file);
  }

  function handleClearAssets() {
    setAssets([]);
    setAssetFocus(null);
    setAssetError(null);
    if (assetKey) localStorage.removeItem(assetKey);
  }

  function handleDownloadChecklist() {
    if (!exercise) return;
    const payload = {
      reach: exercise.reach,
      event: exercise.event,
      episode: exercise.episode,
      exportedAt: new Date().toISOString(),
      note: 'Local practice inspection checklist exported from Lower Yamuna Flood Atlas.',
      checks,
      assets,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${exercise.reach}-${exercise.event}-inspection-list.json`;
    a.click();
    URL.revokeObjectURL(url);
  }

  function handleImportChecklist(e: ChangeEvent<HTMLInputElement>) {
    setCheckImportStatus(null);
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file || !exercise || !reach) return;

    const reader = new FileReader();
    reader.onload = () => {
      try {
        const parsed = JSON.parse(String(reader.result));
        if (!parsed || typeof parsed !== 'object') {
          setCheckImportStatus('Invalid checklist JSON.');
          return;
        }
        if (parsed.reach && parsed.reach !== exercise.reach) {
          setCheckImportStatus(`File belongs to "${parsed.reach}", not active reach "${exercise.reach}".`);
          return;
        }
        const incomingChecks = parsed.checks && typeof parsed.checks === 'object' ? parsed.checks : {};
        const merged = { ...checks };
        let mergedCount = 0;
        for (const [siteId, raw] of Object.entries(incomingChecks)) {
          if (!isCheck(raw)) continue;
          const cur = merged[siteId];
          if (!cur || Date.parse(raw.recordedAt) > Date.parse(cur.recordedAt)) {
            merged[siteId] = raw;
            mergedCount += 1;
          }
        }
        persistChecks(merged);

        let assetCount = 0;
        if (Array.isArray(parsed.assets)) {
          const b = reach.bounds;
          const validAssets = parsed.assets.filter(
            (item: unknown): item is LocalAsset =>
              isLocalAsset(item) &&
              item.center[0] >= b[0] - 0.02 &&
              item.center[0] <= b[2] + 0.02 &&
              item.center[1] >= b[1] - 0.02 &&
              item.center[1] <= b[3] + 0.02
          );
          if (validAssets.length > 0) {
            setAssets(validAssets);
            if (assetKey) localStorage.setItem(assetKey, JSON.stringify(validAssets));
            assetCount = validAssets.length;
          }
        }
        setCheckImportStatus(
          `Merged ${mergedCount} site records${assetCount ? ` and ${assetCount} local assets` : ''}.`
        );
      } catch {
        setCheckImportStatus('Could not parse imported checklist JSON.');
      }
    };
    reader.readAsText(file);
  }

  const checkedCount = useMemo(
    () => Object.values(checks).filter((c) => c.status !== 'To check').length,
    [checks]
  );

  const currentCheck: FieldCheck = selectedSite
    ? checks[selectedSite.id] ?? { status: 'To check', note: '', recordedAt: '' }
    : { status: 'To check', note: '', recordedAt: '' };

  const printSites = useMemo(() => {
    if (!exercise) return [];
    return exercise.sites.filter(
      (site, index) => index < 8 || site.id === selectedSite?.id || Boolean(checks[site.id])
    );
  }, [exercise, selectedSite, checks]);

  const gapMetresTotal = candidateAccess
    ? candidateAccess.gapMetres.reduce((acc, g) => acc + g, 0)
    : 0;

  const severance = atlas?.scenarios.kalpi_evacuation_severance;
  const currentRoadStats = atlas?.exposure.roads[currentReach];
  const currentDepthStats = atlas?.exposure.hydraulic_depth[currentReach];
  const currentFlatPool = atlas?.exposure.flat_pool_depth[currentReach];

  return (
    <div className="workbench wide-panel">
      <aside className="workbench-aside" aria-label="Response planning queue and hypothetical scenarios">
        {/* Top Mode Toggle: Settlement Triage vs Hypothetical Scenarios */}
        <div className="aside-section">
          <div className="seg-group" role="tablist" aria-label="Response planning mode" style={{ width: '100%' }}>
            <button
              type="button"
              role="tab"
              aria-selected={mode === 'settlements'}
              className={`seg-btn ${mode === 'settlements' ? 'active' : ''}`}
              style={{ flex: 1, justifyContent: 'center' }}
              onClick={() => setMode('settlements')}
            >
              Settlement Triage
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={mode === 'scenarios'}
              className={`seg-btn ${mode === 'scenarios' ? 'active' : ''}`}
              style={{ flex: 1, justifyContent: 'center' }}
              onClick={() => {
                setMode('scenarios');
                setShowCandidateOnMap(false);
              }}
            >
              Hypothetical Scenarios
            </button>
          </div>
          <p className="muted" style={{ margin: '8px 0 0', fontSize: 13 }}>
            {mode === 'settlements'
              ? 'Historical Sentinel-1 observations paired with WorldPop 2023 modeled overlap and OSM access graphs.'
              : 'Uncalibrated 30 m surface simulations without riverbed bathymetry or live road closures.'}
          </p>
        </div>

        {/* SETTLEMENT TRIAGE WORKFLOW */}
        {mode === 'settlements' && (
          <>
            {loading && !exercise ? (
              <div className="aside-section">
                <StateNotice title="Loading settlements…" message="Fetching radar detections and road network." />
              </div>
            ) : error ? (
              <div className="aside-section">
                <StateNotice title="Settlement queue unavailable" message={error} tone="danger" />
              </div>
            ) : !exercise ? (
              <div className="aside-section">
                <StateNotice
                  title="No queue archived for this selection"
                  message="Choose another reach or episode in the top bar."
                />
              </div>
            ) : (
              <>
                <div className="aside-section">
                  <div className="aside-heading">
                    <span>Places to inspect ({exercise.sites.length})</span>
                    <span className="muted" style={{ fontSize: 12.5 }}>
                      {exercise.before_date} → {exercise.during_date}
                    </span>
                  </div>

                  <div style={{ position: 'relative', marginBottom: 8 }}>
                    <Search
                      size={15}
                      style={{
                        position: 'absolute',
                        left: 10,
                        top: '50%',
                        transform: 'translateY(-50%)',
                        color: 'var(--text-muted)',
                      }}
                      aria-hidden="true"
                    />
                    <input
                      type="search"
                      className="field-input"
                      style={{ paddingLeft: 32 }}
                      placeholder="Search settlements…"
                      value={query}
                      onChange={(e) => setQuery(e.target.value)}
                      aria-label="Search settlements"
                    />
                  </div>

                  <div className="seg-group" style={{ width: '100%', marginBottom: 10 }}>
                    {(
                      [
                        { id: 'all', label: `All (${exercise.sites.length})` },
                        { id: 'detected', label: `Detections (${exercise.sites.filter((s) => s.radar_cells > 0).length})` },
                        { id: 'none_detected', label: 'No change' },
                        { id: 'partial_coverage', label: 'Partial' },
                        { id: 'checked', label: `Logged (${checkedCount})` },
                      ] as { id: SiteFilterMode; label: string }[]
                    ).map((f) => (
                      <button
                        key={f.id}
                        type="button"
                        className="seg-btn"
                        aria-pressed={filterMode === f.id}
                        onClick={() => setFilterMode(f.id)}
                      >
                        {f.label}
                      </button>
                    ))}
                  </div>

                  {filteredSites.length === 0 ? (
                    <StateNotice title="No matching places" message="Clear search or change filter." />
                  ) : (
                    <>
                      <ul className="queue-list" aria-label="Ranked settlement queue">
                        {visibleSites.map((site) => {
                          const rank = exercise.sites.findIndex((s) => s.id === site.id) + 1;
                          const tag = getSiteCoverageTag(site);
                          const check = checks[site.id];
                          return (
                            <li key={site.id}>
                              <button
                                type="button"
                                className="queue-btn"
                                aria-pressed={site.id === selectedSite?.id}
                                onClick={() => {
                                  setSelectedId(site.id);
                                  setAssetFocus(null);
                                }}
                              >
                                <div style={{ minWidth: 0 }}>
                                  <div style={{ fontWeight: 600, fontSize: 14.5 }}>
                                    <span className="num muted" style={{ marginRight: 6 }}>#{rank}</span>
                                    {site.name}
                                  </div>
                                  <div className="muted" style={{ fontSize: 12.5, marginTop: 2 }}>
                                    {site.kind} · {fmtHa(site.possible_water_ha, 1)} ·{' '}
                                    {site.residents_in_search != null
                                      ? `${fmtPopEstimate(site.residents_in_search)} in 500 m`
                                      : 'Population unavailable'}
                                  </div>
                                </div>
                                <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: 4 }}>
                                  <StatusBadge tone={tag.tone}>{tag.label}</StatusBadge>
                                  {check && check.status !== 'To check' && (
                                    <StatusBadge tone="ok">{check.status}</StatusBadge>
                                  )}
                                </div>
                              </button>
                            </li>
                          );
                        })}
                      </ul>

                      {filteredSites.length > 8 && (
                        <button
                          type="button"
                          className="btn btn-sm"
                          style={{ marginTop: 8, width: '100%' }}
                          onClick={() => setShowAllSites((v) => !v)}
                        >
                          {showAllSites ? 'Show top 8 only' : `Show all ${filteredSites.length} places`}
                        </button>
                      )}
                    </>
                  )}
                </div>

                {/* PRIMARY SETTLEMENT DETAILS: Evidence + Modeled Exposure + Road Access */}
                {selectedSite && (
                  <>
                    <div className="aside-section" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
                        <div>
                          <h3 className="panel-title">{selectedSite.name}</h3>
                          <p className="panel-subtitle">{selectedSite.kind}</p>
                        </div>
                        <StatusBadge tone={getSiteCoverageTag(selectedSite).tone}>
                          {getSiteCoverageTag(selectedSite).label}
                        </StatusBadge>
                      </div>

                      {selectedSite.observed_cells < selectedSite.survey_cells && (
                        <ScopeBanner tone="warn">
                          Partial coverage ({fmtInt(selectedSite.observed_cells)} of{' '}
                          {fmtInt(selectedSite.survey_cells)} cells observed). Missing detections do not confirm dry conditions.
                        </ScopeBanner>
                      )}

                      <dl className="kv-list">
                        <KvRow
                          label="Possible new water (500 m)"
                          value={`${fmtHa(selectedSite.possible_water_ha)} (${fmtInt(selectedSite.radar_cells)} cells)`}
                        />
                        <KvRow
                          label="Modeled population in 500 m"
                          value={fmtPopEstimate(selectedSite.residents_in_search)}
                        />
                        <KvRow
                          label="Modeled overlap with detections"
                          value={fmtPopEstimate(selectedSite.residents_exposed, true)}
                        />
                        <KvRow
                          label="Local road–radar overlap"
                          value={
                            selectedSite.road_overlap_m != null
                              ? fmtMeters(selectedSite.road_overlap_m, 0)
                              : '—'
                          }
                        />
                      </dl>

                      <p className="muted" style={{ margin: 0, fontSize: 12.5, lineHeight: 1.45 }}>
                        Population figures use WorldPop 2023 residential distribution inside overlapping 500 m search circles (do not sum across settlements; requires field verification).
                      </p>

                      {/* Primary Candidate Route Access */}
                      <div className="surface-subtle">
                        <div className="aside-heading">
                          <span>Candidate road access check</span>
                        </div>
                        <label className="field-label" style={{ marginBottom: 8 }}>
                          Destination settlement or imported local asset
                          <select
                            className="field-select"
                            value={targetId}
                            onChange={(e) => setTargetId(e.target.value)}
                          >
                            {assets.length > 0 && (
                              <optgroup label="Imported local assets">
                                {assets.map((a) => (
                                  <option key={a.id} value={`asset:${a.id}`}>
                                    {a.name} ({a.kind})
                                  </option>
                                ))}
                              </optgroup>
                            )}
                            <optgroup label="Study settlements">
                              {exercise.sites
                                .filter((s) => s.id !== selectedSite.id)
                                .map((s) => (
                                  <option key={s.id} value={`site:${s.id}`}>
                                    {s.name} ({s.radar_cells === 0 ? '0 detections' : `${s.radar_cells} cells`})
                                  </option>
                                ))}
                            </optgroup>
                          </select>
                        </label>

                        {candidateAccess && (
                          <>
                            <dl className="kv-list">
                              <KvRow
                                label="Shortest mapped path"
                                value={
                                  candidateAccess.baseline
                                    ? `${fmtNum(candidateAccess.baseline.metres / 1000, 2)} km`
                                    : 'No mapped path'
                                }
                              />
                              <KvRow
                                label="Avoiding radar detections"
                                value={
                                  candidateAccess.avoidingRadar
                                    ? `${fmtNum(candidateAccess.avoidingRadar.metres / 1000, 2)} km`
                                    : 'No radar-free alternate'
                                }
                              />
                              <KvRow
                                label="Unmapped approach gaps"
                                value={
                                  candidateAccess.gaps.length > 0
                                    ? `${candidateAccess.gaps.length} gap(s) · ${fmtMeters(gapMetresTotal, 0)}`
                                    : 'None'
                                }
                              />
                            </dl>
                            <button
                              type="button"
                              className={`btn btn-sm ${showCandidateOnMap ? 'btn-primary' : ''}`}
                              style={{ marginTop: 8, width: '100%' }}
                              onClick={() => setShowCandidateOnMap((v) => !v)}
                            >
                              <Route size={14} />
                              {showCandidateOnMap ? 'Hide route on map' : 'Draw candidate route on map'}
                            </button>
                          </>
                        )}
                      </div>
                    </div>

                    {/* SECONDARY TOOLS TABS */}
                    <div className="aside-section">
                      <div className="subtabs" role="tablist" aria-label="Secondary response tools">
                        {(
                          [
                            ['recurrence', 'Recurrence & Facilities'],
                            ['assets', `Local Assets (${assets.length})`],
                            ['fieldlog', 'Notes, Export & Print'],
                          ] as const
                        ).map(([id, label]) => (
                          <button
                            key={id}
                            type="button"
                            role="tab"
                            className="subtab-btn"
                            aria-selected={secondaryTab === id}
                            onClick={() => setSecondaryTab(id)}
                          >
                            {label}
                          </button>
                        ))}
                      </div>

                      {secondaryTab === 'recurrence' && (
                        <div style={{ marginTop: 12, display: 'flex', flexDirection: 'column', gap: 10 }}>
                          {selectedSite.historical_checks.length > 0 && (
                            <div className="table-scroll">
                              <table className="atlas-table">
                                <thead>
                                  <tr>
                                    <th>Archived Episode</th>
                                    <th className="num">Detections</th>
                                    <th className="num">Observed Cells</th>
                                  </tr>
                                </thead>
                                <tbody>
                                  {selectedSite.historical_checks.map((hc) => (
                                    <tr key={hc.episode}>
                                      <td>{hc.episode}</td>
                                      <td className="num">{fmtInt(hc.detections)}</td>
                                      <td className="num">{fmtInt(hc.observed_cells)}</td>
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            </div>
                          )}

                          <dl className="kv-list">
                            <KvRow
                              label="Multi-date repeat water cells"
                              value={selectedSite.repeat_cells != null ? fmtInt(selectedSite.repeat_cells) : '—'}
                            />
                            <KvRow
                              label="Repeat road–water overlap"
                              value={
                                selectedSite.repeat_road_overlap_m != null
                                  ? fmtMeters(selectedSite.repeat_road_overlap_m, 0)
                                  : '—'
                              }
                            />
                            {reach?.exposure_summary && (
                              <KvRow
                                label="Reach OSM facilities (Top 5 km²)"
                                value={`${reach.exposure_summary.facilities_total} total (${reach.exposure_summary.facilities_top5} inside Top 5 km²)`}
                              />
                            )}
                          </dl>

                          {selectedSite.nearby_facilities && selectedSite.nearby_facilities.length > 0 && (
                            <div className="surface-subtle">
                              <strong style={{ fontSize: 13 }}>Nearby mapped facilities</strong>
                              <ul style={{ margin: '6px 0 0', paddingLeft: 18, fontSize: 13 }}>
                                {selectedSite.nearby_facilities.map((fac, idx) => (
                                  <li key={`${fac.name}-${idx}`}>
                                    {fac.name} <span className="muted">({fac.category})</span>
                                  </li>
                                ))}
                              </ul>
                            </div>
                          )}
                        </div>
                      )}

                      {secondaryTab === 'assets' && (
                        <div style={{ marginTop: 12, display: 'flex', flexDirection: 'column', gap: 10 }}>
                          <p className="muted" style={{ margin: 0, fontSize: 13 }}>
                            Import vetted local shelter, embankment, or drainage JSON records into browser{' '}
                            <code className="mono">localStorage</code> for route testing.
                          </p>
                          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                            <label className="btn btn-sm btn-primary" style={{ cursor: 'pointer' }}>
                              <Upload size={13} />
                              Import local JSON
                              <input type="file" accept=".json,application/json" hidden onChange={handleImportAssets} />
                            </label>
                            <button type="button" className="btn btn-sm" onClick={() => setShowSchemaHelp((v) => !v)}>
                              <FileJson size={13} />
                              {showSchemaHelp ? 'Hide schema' : 'JSON format'}
                            </button>
                            {assets.length > 0 && (
                              <button type="button" className="btn btn-sm" onClick={handleClearAssets}>
                                <Trash2 size={13} />
                                Clear
                              </button>
                            )}
                          </div>

                          {assetError && <StateNotice title="Import validation error" message={assetError} tone="danger" />}

                          {showSchemaHelp && (
                            <pre style={{ margin: 0, padding: 10, background: 'var(--bg-canvas)', border: '1px solid var(--border-hairline)', borderRadius: 6, fontSize: 11.5, overflowX: 'auto' }}>
                              {ASSET_SCHEMA_EXAMPLE}
                            </pre>
                          )}

                          {assets.map((asset) => (
                            <div key={asset.id} className="surface-subtle">
                              <div style={{ fontWeight: 600, fontSize: 14 }}>{asset.name}</div>
                              <div className="muted" style={{ fontSize: 12.5 }}>
                                {asset.kind} · Checked {asset.checkedOn} · {asset.source}
                              </div>
                              <div style={{ display: 'flex', gap: 6, marginTop: 8 }}>
                                <button type="button" className="btn btn-sm" onClick={() => setAssetFocus({ name: asset.name, center: asset.center })}>
                                  <MapPin size={13} />
                                  Locate on map
                                </button>
                                <button
                                  type="button"
                                  className="btn btn-sm"
                                  onClick={() => {
                                    setTargetId(`asset:${asset.id}`);
                                    setShowCandidateOnMap(true);
                                  }}
                                >
                                  <Route size={13} />
                                  Check route
                                </button>
                              </div>
                            </div>
                          ))}
                        </div>
                      )}

                      {secondaryTab === 'fieldlog' && (
                        <div style={{ marginTop: 12, display: 'flex', flexDirection: 'column', gap: 10 }}>
                          <p className="muted" style={{ margin: 0, fontSize: 13 }}>
                            Browser-only practice log saved via <code className="mono">localStorage</code> and JSON downloads (no server or live capacity feed).
                          </p>
                          <label className="field-label">
                            Status for {selectedSite.name}
                            <select
                              className="field-select"
                              value={currentCheck.status}
                              onChange={(e) => updateSiteCheck(selectedSite.id, { status: e.target.value as CheckState })}
                            >
                              {CHECK_STATES.map((st) => (
                                <option key={st} value={st}>{st}</option>
                              ))}
                            </select>
                          </label>
                          <label className="field-label">
                            Field note
                            <textarea
                              rows={3}
                              maxLength={500}
                              className="field-textarea"
                              placeholder="Observations, road blockages, or verification notes…"
                              value={currentCheck.note}
                              onChange={(e) => updateSiteCheck(selectedSite.id, { note: e.target.value })}
                            />
                          </label>
                          <div className="grid-2">
                            <label className="field-label">
                              Shelter status note (local only)
                              <select
                                className="field-select"
                                value={currentCheck.shelter ?? 'Unverified'}
                                onChange={(e) => updateSiteCheck(selectedSite.id, { shelter: e.target.value as ShelterState })}
                              >
                                {SHELTER_STATES.map((st) => (
                                  <option key={st} value={st}>{st}</option>
                                ))}
                              </select>
                            </label>
                            <label className="field-label">
                              Unverified spaces note
                              <input
                                type="number"
                                min={0}
                                className="field-input"
                                placeholder="Unknown"
                                value={currentCheck.availableSpaces ?? ''}
                                onChange={(e) => {
                                  const raw = e.target.value;
                                  if (raw === '') updateSiteCheck(selectedSite.id, { availableSpaces: null });
                                  else {
                                    const n = Number(raw);
                                    if (Number.isSafeInteger(n) && n >= 0) updateSiteCheck(selectedSite.id, { availableSpaces: n });
                                  }
                                }}
                              />
                            </label>
                          </div>
                          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                            <button type="button" className="btn btn-sm" onClick={handleDownloadChecklist}>
                              <Download size={13} />
                              Download JSON
                            </button>
                            <label className="btn btn-sm" style={{ cursor: 'pointer' }}>
                              <Upload size={13} />
                              Import JSON
                              <input type="file" accept=".json,application/json" hidden onChange={handleImportChecklist} />
                            </label>
                            <button type="button" className="btn btn-sm btn-primary" onClick={() => window.print()}>
                              <Printer size={13} />
                              Print checklist
                            </button>
                          </div>
                          {checkImportStatus && <StateNotice title="Checklist import" message={checkImportStatus} />}
                        </div>
                      )}
                    </div>
                  </>
                )}
              </>
            )}
          </>
        )}

        {/* HYPOTHETICAL SCENARIOS MODE */}
        {mode === 'scenarios' && (
          <div className="aside-section" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            {/* 1. Kalpi Multi-Stage Simulator & Severance when Kalpi is active */}
            {currentReach === 'kalpi' && stageSim && activeFrame ? (
              <>
                <div className="surface-subtle">
                  <div className="aside-heading">
                    <span>Kalpi Water-Level Simulator (Hypothetical)</span>
                    <StatusBadge tone="info">{activeFrame.stage_m.toFixed(1)} m MSL</StatusBadge>
                  </div>
                  <p className="muted" style={{ margin: '0 0 8px', fontSize: 12.5 }}>
                    Parameterized for Kalpi using 8-connected Copernicus 30 m DSM heights without riverbed bathymetry (uncalibrated scenario).
                  </p>
                  <input
                    type="range"
                    min={0}
                    max={stageSim.frames.length - 1}
                    value={stageIndex}
                    onChange={(e) => setStageIndex(Number(e.target.value))}
                    aria-label="Simulated Kalpi river stage in meters MSL"
                    style={{ width: '100%' }}
                  />
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4, marginTop: 8 }}>
                    <button type="button" className="seg-btn" onClick={() => jumpToStageMeters(96.0)}>96.0 m</button>
                    <button type="button" className="seg-btn" onClick={() => jumpToStageMeters(stageSim.warning_level_m)}>
                      Warn {stageSim.warning_level_m} m
                    </button>
                    <button type="button" className="seg-btn" onClick={() => jumpToStageMeters(stageSim.danger_level_m)}>
                      Danger {stageSim.danger_level_m} m
                    </button>
                    <button type="button" className="seg-btn" onClick={() => jumpToStageMeters(stageSim.historic_hfl_m)}>
                      HFL {stageSim.historic_hfl_m} m
                    </button>
                  </div>
                  <label className="layer-toggle" style={{ marginTop: 8 }}>
                    <span>Overlay simulated water extent</span>
                    <input type="checkbox" checked={showStageMask} onChange={(e) => setShowStageMask(e.target.checked)} />
                  </label>
                  <dl className="kv-list" style={{ marginTop: 6 }}>
                    <KvRow label="Hypothetical inundated area" value={fmtHa(activeFrame.inundated_area_ha, 1)} />
                    <KvRow label="Retained water volume" value={`${fmtNum(activeFrame.storage_volume_mcm, 2)} MCM`} />
                    <KvRow label="Mean / Max depth on DEM" value={`${fmtMeters(activeFrame.mean_depth_m, 2)} / ${fmtMeters(activeFrame.max_depth_m, 2)}`} />
                    <KvRow label="Roads potentially submerged" value={`${fmtNum(activeFrame.submerged_road_km, 2)} km (${fmtPct(activeFrame.submerged_road_pct, 1)})`} />
                  </dl>
                </div>

                {stageCurveData.length > 0 && (
                  <div className="surface-subtle">
                    <strong style={{ display: 'block', fontSize: 13, marginBottom: 6 }}>
                      Kalpi Stage–Inundation &amp; Road Curve
                    </strong>
                    <div style={{ width: '100%', height: 195 }}>
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={stageCurveData} margin={{ top: 8, right: 6, left: 0, bottom: 2 }}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#e4e1d8" />
                          <XAxis dataKey="stage_m" type="number" domain={[95, 111]} tick={{ fontSize: 11 }} tickFormatter={(v) => `${v}m`} />
                          <YAxis yAxisId="left" tick={{ fontSize: 11 }} width={38} />
                          <YAxis yAxisId="right" orientation="right" tick={{ fontSize: 11 }} width={32} />
                          <Tooltip />
                          <Legend wrapperStyle={{ fontSize: 11.5 }} />
                          <ReferenceLine x={stageSim.warning_level_m} yAxisId="left" stroke="#d97706" strokeDasharray="3 3" label={{ value: 'Warn 107', position: 'top', dx: -18, dy: 14, fontSize: 10, fill: '#b45309' }} />
                          <ReferenceLine x={stageSim.danger_level_m} yAxisId="left" stroke="#dc2626" strokeDasharray="3 3" label={{ value: 'Danger 108', position: 'top', dx: 22, dy: 28, fontSize: 10, fill: '#b91c1c' }} />
                          <ReferenceLine x={activeFrame.stage_m} yAxisId="left" stroke="#5b21b6" strokeWidth={2} />
                          <Line yAxisId="left" type="monotone" dataKey="inundated_area_ha" name="Area (ha)" stroke="#5b21b6" strokeWidth={2} dot={false} isAnimationActive={false} />
                          <Line yAxisId="right" type="monotone" dataKey="submerged_road_km" name="Roads (km)" stroke="#286c70" strokeWidth={2} dot={false} isAnimationActive={false} />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                )}

                {routing && severance && (
                  <div className="surface-subtle">
                    <div className="aside-heading">
                      <span>Tari Bulanda → Kalpi Tehsil Graph Test</span>
                      <StatusBadge tone={routing.stages[routingStageIdx]?.is_reachable ? 'ok' : 'danger'}>
                        {routing.stages[routingStageIdx]?.is_reachable ? 'Connected' : 'Severed'}
                      </StatusBadge>
                    </div>
                    <p className="muted" style={{ margin: '0 0 8px', fontSize: 12.5 }}>
                      Baseline path: {fmtNum(severance.baseline_evac_distance_km, 2)} km (approach gaps{' '}
                      {fmtMeters(severance.origin_snap_distance_m, 0)} / {fmtMeters(severance.destination_snap_distance_m, 0)}).
                      Disconnection occurs at {severance.first_blocked_test_stage_m} m on the 30 m DSM without culvert elevations.
                    </p>
                    <select
                      className="field-select"
                      value={routingStageIdx}
                      onChange={(e) => setRoutingStageIdx(Number(e.target.value))}
                      aria-label="Inspect Tari Bulanda severance stage"
                    >
                      {routing.stages.map((st, idx) => (
                        <option key={st.gauge_stage_m} value={idx}>
                          {st.gauge_stage_m.toFixed(1)} m MSL — {st.is_reachable ? 'Reachable' : 'Severed on graph'}
                        </option>
                      ))}
                    </select>
                    <button
                      type="button"
                      className={`btn btn-sm ${showSeveranceRoute ? 'btn-primary' : ''}`}
                      style={{ marginTop: 8, width: '100%' }}
                      onClick={() => {
                        setShowSeveranceRoute((v) => !v);
                        setShowScenarioNetRoute(false);
                      }}
                    >
                      <Route size={13} />
                      {showSeveranceRoute ? 'Hide severance route' : 'Show severance route on map'}
                    </button>
                  </div>
                )}
              </>
            ) : (
              /* For non-Kalpi reaches, provide calm contextual offer without large warning walls */
              <div className="surface-subtle">
                <strong style={{ display: 'block', fontSize: 14, marginBottom: 4 }}>
                  Kalpi Multi-Stage Flood Simulator
                </strong>
                <p className="muted" style={{ margin: '0 0 10px', fontSize: 13 }}>
                  The 22-step hypothetical stage simulator and Tari Bulanda route severance test are parameterized specifically for the Kalpi reach (uncalibrated DSM elevation scenarios).
                </p>
                <button
                  type="button"
                  className="btn btn-sm btn-primary"
                  onClick={() => onSelectReach('kalpi', 'Switched to Kalpi to open its uncalibrated stage simulator.')}
                >
                  Open Kalpi Stage Simulator
                  <ArrowRight size={13} />
                </button>
              </div>
            )}

            {/* 2. 2D Huber Water Depth & Road Classification (when available for active reach) */}
            {(currentDepthStats || currentRoadStats) && (
              <div className="surface-subtle">
                <div className="aside-heading">
                  <span>{reachMeta?.shortLabel} 2D Depth &amp; Road Summary</span>
                  {reach?.overlays.depth && (
                    <button
                      type="button"
                      className={`btn btn-sm ${showDepthOverlay ? 'btn-primary' : ''}`}
                      onClick={() => setShowDepthOverlay((v) => !v)}
                    >
                      {showDepthOverlay ? 'Hide depth' : 'Show depth'}
                    </button>
                  )}
                </div>
                {currentDepthStats && (
                  <dl className="kv-list">
                    <KvRow label="Huber WSE bed slope" value={`${fmtNum(currentDepthStats.bed_slope_m_per_km, 2)} m/km`} />
                    <KvRow label="Huber inundated area" value={fmtHa(currentDepthStats.inundated_area_ha, 0)} />
                    <KvRow label="Mean / p90 depth" value={`${fmtNum(currentDepthStats.mean_depth_m, 2)} / ${fmtNum(currentDepthStats.p90_depth_m, 2)} m`} />
                    {currentFlatPool && (
                      <KvRow label="Flat-pool comparison area" value={fmtHa(currentFlatPool.inundated_area_ha, 0)} />
                    )}
                  </dl>
                )}
                {currentRoadStats && (
                  <dl className="kv-list" style={{ marginTop: 6 }}>
                    <KvRow label="Mapped OSM road network" value={`${fmtNum(currentRoadStats.total_network_km, 1)} km`} />
                    <KvRow label="July 2023 SAR overlap" value={fmtMeters(currentRoadStats.july_2023_submerged_m, 0)} />
                  </dl>
                )}
              </div>
            )}

            {/* 3. Reach Network Access Test Avoiding Radar Detections (Works on ALL 6 Reaches) */}
            {exercise && (
              <div className="surface-subtle">
                <strong style={{ display: 'block', fontSize: 14, marginBottom: 6 }}>
                  {reachMeta?.shortLabel} Point-to-Point Network Test
                </strong>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                  <select className="field-select" value={scenarioOrigId} onChange={(e) => setScenarioOrigId(e.target.value)} aria-label="Origin settlement">
                    {exercise.sites.map((s) => (
                      <option key={s.id} value={s.id}>From: {s.name}</option>
                    ))}
                  </select>
                  <select className="field-select" value={scenarioDestId} onChange={(e) => setScenarioDestId(e.target.value)} aria-label="Destination settlement">
                    {exercise.sites.map((s) => (
                      <option key={s.id} value={s.id}>To: {s.name}</option>
                    ))}
                  </select>
                  {scenarioNetAccess && (
                    <>
                      <dl className="kv-list">
                        <KvRow
                          label="Shortest mapped path"
                          value={scenarioNetAccess.baseline ? `${fmtNum(scenarioNetAccess.baseline.metres / 1000, 2)} km` : 'Disconnected'}
                        />
                        <KvRow
                          label="Alternate avoiding SAR"
                          value={scenarioNetAccess.avoidingRadar ? `${fmtNum(scenarioNetAccess.avoidingRadar.metres / 1000, 2)} km` : 'No radar-free path'}
                        />
                      </dl>
                      <button
                        type="button"
                        className={`btn btn-sm ${showScenarioNetRoute ? 'btn-primary' : ''}`}
                        onClick={() => {
                          setShowScenarioNetRoute((v) => !v);
                          setShowSeveranceRoute(false);
                        }}
                      >
                        <Route size={13} />
                        {showScenarioNetRoute ? 'Hide network test' : 'Draw route test on map'}
                      </button>
                    </>
                  )}
                </div>
              </div>
            )}
          </div>
        )}

        {/* Map Reference Layers (Cleanly tucked at bottom) */}
        <div className="aside-section">
          <details className="atlas-disclosure" style={{ borderTop: 'none', paddingTop: 0 }}>
            <summary>Map reference layers</summary>
            <div style={{ marginTop: 8 }}>
              <label className="layer-toggle">
                <span>Historical radar detections</span>
                <input type="checkbox" checked={showSar} onChange={(e) => setShowSar(e.target.checked)} />
              </label>
              <label className="layer-toggle">
                <span>Mapped rivers &amp; tributaries</span>
                <input type="checkbox" checked={showRivers} onChange={(e) => setShowRivers(e.target.checked)} />
              </label>
              <label className="layer-toggle">
                <span>Mapped OSM roads</span>
                <input type="checkbox" checked={showRoads} onChange={(e) => setShowRoads(e.target.checked)} />
              </label>
              <label className="layer-toggle">
                <span>Public facilities ({reach?.facilities.length ?? 0})</span>
                <input
                  type="checkbox"
                  checked={showFacilities && Boolean(reach?.facilities.length)}
                  disabled={!reach?.facilities.length}
                  onChange={(e) => setShowFacilities(e.target.checked)}
                />
              </label>
            </div>
          </details>
        </div>

        {/* Printable Inspection Checklist (visible only during printing) */}
        {exercise && (
          <section className="print-checklist" aria-label="Printable inspection checklist">
            <h1>
              Lower Yamuna Flood Atlas — Settlement Checklist ({reach?.title} · {exercise.episode})
            </h1>
            <p>
              Radar window: {exercise.before_date} to {exercise.during_date}. Search radius:{' '}
              {exercise.radius_m} m (GeoNames). Detections denote possible new water; WorldPop estimates may overlap across neighboring circles.
            </p>
            {printSites.map((site, idx) => {
              const c = checks[site.id];
              return (
                <article key={site.id}>
                  <strong>#{idx + 1} {site.name} ({site.kind})</strong>
                  <div>
                    Radar: {site.radar_cells} detections / {site.observed_cells} of {site.survey_cells} observed ({fmtHa(site.possible_water_ha)}) · Modeled pop: {fmtPopEstimate(site.residents_in_search)}
                  </div>
                  <div>
                    Status: {c?.status ?? 'To check'}{c?.note ? ` · Note: ${c.note}` : ''}
                  </div>
                </article>
              );
            })}
          </section>
        )}
      </aside>

      <FloodMap
        reach={reach}
        currentEvent={currentEvent}
        currentModel="depth"
        basemap={basemap}
        onSelectBasemap={onSelectBasemap}
        opacity={0.72}
        layers={{
          sar: showSar,
          rivers: showRivers,
          priority: false,
          roads: showRoads || mode === 'scenarios',
          facilities: showFacilities,
        }}
        showModel={mode === 'scenarios' && showDepthOverlay && Boolean(reach?.overlays.depth)}
        stageEnabled={mode === 'scenarios' && currentReach === 'kalpi' && showStageMask && Boolean(stageSim)}
        stageIndex={stageIndex}
        allowProbe={true}
        showModelScoresInProbe={false}
        inspectionSite={mode === 'settlements' && !showSeveranceRoute ? selectedSite : undefined}
        inspectionRadiusM={exercise?.radius_m}
        siteGeometry={
          mode === 'settlements' && selectedSite && responseGeometry
            ? responseGeometry.sites[selectedSite.id] ?? null
            : null
        }
        allSites={mode === 'settlements' && exercise ? exercise.sites : []}
        onSelectSite={(siteId) => {
          setSelectedId(siteId);
          setAssetFocus(null);
        }}
        routeDestination={
          mode === 'settlements' && showCandidateOnMap ? targetDestination : null
        }
        localAssets={mode === 'settlements' ? assets : []}
        accessRouting={mode === 'scenarios' && showSeveranceRoute ? routing ?? undefined : undefined}
        accessStage={mode === 'scenarios' ? activeScenarioStage : null}
        candidateAccess={
          mode === 'settlements' && showCandidateOnMap
            ? candidateAccess
            : mode === 'scenarios' && showScenarioNetRoute
            ? scenarioNetAccess
            : null
        }
        assetFocus={mode === 'settlements' ? assetFocus : null}
      />
    </div>
  );
}
