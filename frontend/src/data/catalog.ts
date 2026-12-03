import type { BasemapKey, ModelOverlayKey, WorkspaceId } from '../types/flood';

export const WORKSPACES: {
  id: WorkspaceId;
  label: string;
  shortLabel: string;
  mapDriven: boolean;
  description: string;
}[] = [
  {
    id: 'overview',
    label: 'Overview',
    shortLabel: 'Overview',
    mapDriven: false,
    description: 'Project scope, study corridor map, major finding highlight, and workflow links.',
  },
  {
    id: 'atlas',
    label: 'Flood Atlas',
    shortLabel: 'Flood Atlas',
    mapDriven: true,
    description: 'Historical Sentinel-1 radar evidence and terrain susceptibility map layers.',
  },
  {
    id: 'findings',
    label: 'Research Findings',
    shortLabel: 'Findings',
    mapDriven: false,
    description: 'Research questions, inspection-budget transfer, Hamirpur case study, and audits.',
  },
  {
    id: 'response',
    label: 'Response Planning',
    shortLabel: 'Response',
    mapDriven: true,
    description: 'Settlement triage, WorldPop exposure overlap, road access, and hypothetical scenarios.',
  },
  {
    id: 'methodology',
    label: 'Methodology',
    shortLabel: 'Methodology',
    mapDriven: false,
    description: 'Datasets, coordinate systems, algorithms, processing assumptions, and limitations.',
  },
];

export const BASEMAPS: { key: BasemapKey; label: string; url: string; attribution: string; className?: string }[] = [
  {
    key: 'sat',
    label: 'Satellite',
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
    attribution: 'Esri World Imagery',
  },
  {
    key: 'osm',
    label: 'Streets',
    url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
    attribution: 'OpenStreetMap contributors',
  },
  {
    key: 'dark',
    label: 'Muted Dark',
    url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
    attribution: 'OpenStreetMap contributors (Filtered)',
    className: 'dark-basemap-tiles',
  },
];

export interface OverlayDescriptor {
  key: ModelOverlayKey;
  label: string;
  shortLabel: string;
  technicalName: string;
  description: string;
  category: 'ranking' | 'comparison' | 'susceptibility' | 'scenario';
  legendKind: 'score' | 'diff' | 'ahp' | 'depth';
  caveat?: string;
}

export const OVERLAY_DESCRIPTORS: OverlayDescriptor[] = [
  {
    key: 'morph_ens',
    label: 'Terrain susceptibility ensemble',
    shortLabel: 'Terrain Ensemble',
    technicalName: '11-feature Portable Morphometry Ensemble (LightGBM + XGBoost + RF)',
    description:
      'Combined percentile ranking trained on Agra July 2023 using Height Above Nearest Drainage (HAND), full-river distance, multi-scale TPI, effective slope, and Geomorphic Flood Index.',
    category: 'ranking',
    legendKind: 'score',
  },
  {
    key: 'hand_rf',
    label: 'River-network terrain model',
    shortLabel: 'HAND + Tributary RF',
    technicalName: '4-feature HAND + Full-River Random Forest',
    description:
      'Random Forest trained on Agra July 2023 using nearest-river HAND, Priority-Flood D8 HAND, full-river network distance (Yamuna + Betwa + Chambal + Sengur), and terrain slope.',
    category: 'ranking',
    legendKind: 'score',
  },
  {
    key: 'base_rf',
    label: 'Mainstem-only baseline model',
    shortLabel: 'Yamuna-Only RF',
    technicalName: '3-feature Agra-Trained Random Forest (Yamuna distance only)',
    description:
      'Earlier portable Random Forest measuring height and distance strictly relative to mapped Yamuna centrelines; overlooks tributary floodplains such as the Betwa at Hamirpur.',
    category: 'ranking',
    legendKind: 'score',
  },
  {
    key: 'diff',
    label: 'Top 5 km² model disagreement',
    shortLabel: '5 km² Agreement Diff',
    technicalName: 'Top 5 km² Priority Footprint: Morphometry Ensemble vs. Yamuna-Only RF',
    description:
      'Highlights spatial agreement and divergence within the top-ranked 5 km² inspection footprint of the ensemble versus the mainstem-only model.',
    category: 'comparison',
    legendKind: 'diff',
  },
  {
    key: 'ahp',
    label: 'Expert multi-criteria tiers (AHP)',
    shortLabel: 'AHP 5-Tier',
    technicalName: '5-Factor Analytic Hierarchy Process Weighted Overlay',
    description:
      'Rule-based susceptibility index combining river distance, elevation, slope, wetness (TWI), and flow magnitude into five equal-interval tiers (Very Low to Very High).',
    category: 'susceptibility',
    legendKind: 'ahp',
  },
  {
    key: 'depth',
    label: 'Modeled 2D water depth (July 2023)',
    shortLabel: '2D Flood Depth',
    technicalName: '2D Huber-Regularized Longitudinal Water Surface Minus 30 m DEM',
    description:
      'Uncalibrated scenario depth computed by fitting a sloped water surface to July 2023 Sentinel-1 shoreline elevations and subtracting Copernicus GLO-30 terrain height.',
    category: 'scenario',
    legendKind: 'depth',
    caveat: 'Uncalibrated 30 m DSM scenario without riverbed bathymetry surveys.',
  },
];

export interface ChartModelMeta {
  key: string;
  label: string;
  technicalName: string;
  color: string;
  dashed?: boolean;
  strokeWidth?: number;
}

export const EVALUATION_MODELS: ChartModelMeta[] = [
  {
    key: 'portable_morph_ensemble',
    label: 'Terrain susceptibility ensemble',
    technicalName: 'RankAvg(RF, LightGBM, XGBoost), 11 portable features',
    color: '#0f5f7a',
    strokeWidth: 2.6,
  },
  {
    key: 'portable_morph_lgb',
    label: 'Portable LightGBM',
    technicalName: '11-feature LightGBM trained on Agra July 2023',
    color: '#0284c7',
    strokeWidth: 1.8,
  },
  {
    key: 'portable_morph_xgb',
    label: 'Portable XGBoost',
    technicalName: '11-feature XGBoost trained on Agra July 2023',
    color: '#059669',
    strokeWidth: 1.8,
  },
  {
    key: 'hand_full_river_rf',
    label: 'River-network terrain RF',
    technicalName: '4-feature HAND + Full-River Random Forest',
    color: '#d97706',
    strokeWidth: 1.8,
  },
  {
    key: 'baseline_yamuna_rf',
    label: 'Mainstem-only RF',
    technicalName: '3-feature Yamuna-Only Random Forest',
    color: '#7c3aed',
    strokeWidth: 1.7,
  },
  {
    key: 'nearest_full_rivers',
    label: 'Nearest mapped river',
    technicalName: 'Euclidean proximity to all mapped rivers (Yamuna + tributaries)',
    color: '#db2777',
    strokeWidth: 1.6,
    dashed: true,
  },
  {
    key: 'nearest_yamuna',
    label: 'Nearest Yamuna baseline',
    technicalName: 'Euclidean proximity strictly to mapped Yamuna centreline',
    color: '#64748b',
    strokeWidth: 1.6,
    dashed: true,
  },
];

export const STAGE_HYBRID_MODEL_LABELS: Record<string, string> = {
  nearest_yamuna: 'Nearest Yamuna baseline',
  nearest_full_rivers: 'Nearest mapped river',
  loro_hand_rf: 'LORO 4-feat HAND RF',
  hybrid_fixed_gate: 'LORO HAND RF + fixed stage gate',
  hybrid_loro_gate: 'LORO HAND RF + LORO stage gate',
  loro_morph_ensemble: 'LORO 11-feat Terrain Ensemble',
  hybrid_loro_morph_fixed_gate: 'LORO Ensemble + fixed stage gate',
  hybrid_loro_morph_loro_gate: 'LORO Ensemble + LORO stage gate',
  agra_hand_rf: 'Agra-trained 4-feat HAND RF',
  agra_morph_ensemble: 'Agra-trained 11-feat Terrain Ensemble',
  hybrid_agra_morph_fixed_gate: 'Agra Ensemble + fixed stage gate',
};

export const PORTABLE_FEATURE_LABELS: Record<string, string> = {
  log1p_dist_full_rivers: 'Log distance to full river network',
  slope_mean_3x3: '3×3 neighborhood mean slope',
  tpi_450m: 'Topographic Position Index (450 m)',
  gfi: 'Geomorphic Flood Index (GFI)',
  hand_d8_river: 'Priority-Flood D8 HAND (river-only)',
  eff_slope_to_river: 'Effective gradient to nearest river',
  hand_mean_3x3: '3×3 neighborhood mean HAND',
  log1p_slope: 'Log local terrain slope',
  tpi_150m: 'Topographic Position Index (150 m)',
  hand_min_5x5: '5×5 neighborhood minimum HAND',
  hand_river: 'Height above nearest mapped river pixel',
};

export const AHP_TIER_META: { tier: number; label: string; color: string }[] = [
  { tier: 1, label: 'Tier 1 · Very Low', color: '#22c55e' },
  { tier: 2, label: 'Tier 2 · Low', color: '#84cc16' },
  { tier: 3, label: 'Tier 3 · Moderate', color: '#facc15' },
  { tier: 4, label: 'Tier 4 · High', color: '#f97316' },
  { tier: 5, label: 'Tier 5 · Very High', color: '#ef4444' },
];

export const AHP_FACTOR_LABELS: Record<string, string> = {
  river_distance: 'Distance to mapped Yamuna',
  elevation: 'Terrain elevation (m MSL)',
  slope: 'Terrain slope (degrees)',
  wetness: 'Topographic Wetness Index (TWI)',
  flow_magnitude: 'GRASS flow accumulation magnitude',
};

export const METHODOLOGY_TERMINOLOGY: { term: string; technical: string; explanation: string }[] = [
  {
    term: 'Possible new water',
    technical: 'Sentinel-1 VV backscatter screening rule',
    explanation:
      'A 30 m cell is labeled 1 when pre-flood radar backscatter is >= -17 dB, during-flood backscatter drops below -17 dB, and the drop exceeds 3 dB. Unchanged permanent water and dry land both remain 0; radar swath gaps are 255.',
  },
  {
    term: 'Terrain susceptibility ranking',
    technical: 'Ordinal / percentile flood-proneness score (0–1)',
    explanation:
      'Model scores rank relative spatial priority within a reach under fixed inspection budgets (e.g., 5 km²). They are NOT calibrated flood probabilities.',
  },
  {
    term: 'Height Above Nearest Drainage (HAND)',
    technical: 'Vertical relief above local river or D8 drainage cell (m)',
    explanation:
      'Measures height relative to the local channel rather than mean sea level, enabling models trained at Agra (~146 m) to transfer downstream to Kalpi (~94 m) and Hamirpur (~88 m).',
  },
  {
    term: 'Modeled population overlap',
    technical: 'WorldPop Global2 R2025A v1 (2023, 100 m) area-apportioned count',
    explanation:
      'Estimates residents inside a 500 m settlement search circle and inside overlapping radar detections. Search circles can overlap, so estimates must not be summed across settlements.',
  },
  {
    term: 'Uncalibrated hydraulic / access scenario',
    technical: '2D Huber WSE surface & 8-connected stage filling on 30 m DSM',
    explanation:
      'Explores hypothetical water extents and road-network disconnections from 95.0 to 111.0 m MSL without underwater riverbed bathymetry or local culvert surveys.',
  },
];
