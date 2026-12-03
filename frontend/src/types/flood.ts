export type ReachKey = 'agra' | 'bateshwar' | 'etawah' | 'auraiya' | 'kalpi' | 'hamirpur';
export type ModelOverlayKey = 'morph_ens' | 'hand_rf' | 'base_rf' | 'diff' | 'ahp' | 'depth';
export type BasemapKey = 'sat' | 'osm' | 'dark';

export interface AreaBudgetPoint {
  area_km2: number;
  hits: number;
  recall: number;
  precision: number;
}

export interface ModelCurveData {
  roc_auc: number | null;
  average_precision: number | null;
  roc: [number, number][];
  pr: [number, number][];
  area_budget: AreaBudgetPoint[];
}

export interface ModelMetrics {
  roc_auc: number | null;
  average_precision: number | null;
  hits_1km2?: number;
  recall_1km2?: number;
  hits_2km2?: number;
  recall_2km2?: number;
  hits_5km2: number;
  recall_5km2: number;
  hits_10km2?: number;
  recall_10km2?: number;
  hits_20km2?: number;
  recall_20km2?: number;
}

export interface ReachEventData {
  label: string;
  sar_png: string;
  pos_cells: number;
  pos_ha: number;
  prevalence: number;
  metrics: Record<string, ModelMetrics> | null;
  curves: Record<string, ModelCurveData> | null;
}

export interface FacilityItem {
  name: string;
  category: string;
  lon: number;
  lat: number;
  sar_hit: boolean;
  top5_hit: boolean;
  ahp_tier: number | null;
}

export interface StageFrame {
  stage_m: number;
  cwc_status: string;
  inundated_area_ha: number;
  storage_volume_mcm: number;
  mean_depth_m: number;
  max_depth_m: number;
  submerged_road_km: number;
  submerged_road_pct: number;
  evac_reachable: boolean | null;
  evac_failed_edges: number | null;
  mask_png: string;
}

export interface StageSimData {
  warning_level_m: number;
  danger_level_m: number;
  historic_hfl_m: number;
  total_roads_km: number;
  frames: StageFrame[];
}

export interface ProbeGrid {
  bounds: [number, number, number, number];
  rows: number;
  cols: number;
  elevation: number[][];
  rel_height: number[][];
  hand_river: number[][];
  tpi_150: number[][];
  yamuna_dist: number[][];
  full_river_dist: number[][];
  slope: number[][];
  prob_morph: number[][];
  prob_hand: number[][];
  prob_base: number[][];
  ahp_tier: number[][] | null;
  depth_m: number[][] | null;
  events: Record<string, number[][]>;
}

export interface ProbeResult {
  lat: number;
  lon: number;
  outside?: boolean;
  elevation?: number;
  rel_height?: number;
  hand_river?: number;
  tpi_150?: number;
  slope?: number;
  yamuna_dist?: number;
  full_river_dist?: number;
  prob_morph?: number;
  prob_hand?: number;
  prob_base?: number;
  ahp_tier?: number | null;
  depth_m?: number | null;
  events?: { label: string; status: string }[];
}

export interface ReachPayload {
  key: ReachKey;
  title: string;
  station: string;
  bounds: [number, number, number, number];
  default_event: string;
  overlays: Record<ModelOverlayKey, string | null>;
  events: Record<string, ReachEventData>;
  rivers: GeoJSON.FeatureCollection;
  roads: GeoJSON.FeatureCollection;
  submerged_roads: GeoJSON.FeatureCollection;
  priority_5km2: GeoJSON.FeatureCollection;
  facilities: FacilityItem[];
  stage_sim: StageSimData | null;
  cwc_live: {
    latest_level_m?: number;
    rise_24h_m?: number;
    rise_72h_m?: number;
    rise_12d_m?: number;
    latest_timestamp_ist?: string;
    status?: string;
  };
  cwc_alert: string;
  exposure_summary: {
    facilities_total: number;
    facilities_ahp_high: number;
    facilities_top5: number;
    builtup_proxy?: {
      est_pop_in_ahp_high_risk_proxy?: number;
      est_pop_in_top_5km2_rf_proxy?: number;
    } | null;
    flood_by_landcover_ha?: Record<string, number> | null;
  };
  probe: ProbeGrid;
}

export interface CrossReachEpisodeSummary {
  reach: ReachKey;
  episode: string;
  gauge_rise_m: number;
  prevalence_pct: number;
  radar_positive_cells: number;
  expected_random_5km2: number;
  models: Record<string, ModelMetrics>;
}

export interface AtlasManifest {
  reaches: {
    key: ReachKey;
    title: string;
    shortLabel: string;
    station: string;
  }[];
  cross_reach_summary: CrossReachEpisodeSummary[];
  stage_hybrid_totals: Record<string, number>;
  feature_importance: Record<string, number>;
}
