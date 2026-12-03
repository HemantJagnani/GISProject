export type ReachKey = 'agra' | 'bateshwar' | 'etawah' | 'auraiya' | 'kalpi' | 'hamirpur';
export type ModelOverlayKey = 'morph_ens' | 'hand_rf' | 'base_rf' | 'diff' | 'ahp' | 'depth';
export type BasemapKey = 'sat' | 'osm' | 'dark';
export type WorkspaceId =
  | 'overview'
  | 'atlas'
  | 'findings'
  | 'response'
  | 'methodology';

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
  geotransform?: [number, number, number, number, number, number];
  step_y?: number;
  step_x?: number;
  full_rows?: number;
  full_cols?: number;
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
  events?: { label: string; status: string; code: number }[];
}

export interface CwcTelemetry {
  status?: string;
  latest_level_m?: number;
  rise_24h_m?: number | null;
  rise_72h_m?: number | null;
  rise_12d_m?: number | null;
  latest_timestamp_ist?: string;
  record_count?: number;
}

export interface ReachPayload {
  key: ReachKey;
  title: string;
  station: string;
  bounds: [number, number, number, number];
  utm_outline?: [number, number][];
  default_event: string;
  overlays: Record<ModelOverlayKey, string | null>;
  events: Record<string, ReachEventData>;
  rivers: GeoJSON.FeatureCollection;
  roads: GeoJSON.FeatureCollection;
  submerged_roads: GeoJSON.FeatureCollection;
  priority_5km2: GeoJSON.FeatureCollection;
  facilities: FacilityItem[];
  stage_sim: StageSimData | null;
  cwc_live: CwcTelemetry;
  cwc_alert: string;
  exposure_summary: {
    facilities_total: number;
    facilities_ahp_high: number;
    facilities_top5: number;
    builtup_proxy?: {
      total_builtup_ha?: number;
      sar_2023_flooded_builtup_ha?: number;
      ahp_high_risk_builtup_ha?: number | null;
      top_5km2_rf_builtup_ha?: number | null;
      est_pop_in_ahp_high_risk_proxy?: number;
      est_pop_in_top_5km2_rf_proxy?: number;
      est_pop_in_sar_2023_proxy?: number;
    } | null;
    flood_by_landcover_ha?: Record<string, number> | null;
  };
  probe: ProbeGrid;
}

export interface CrossReachEpisodeSummary {
  reach: ReachKey;
  episode: string;
  gauge_rise_m: number;
  usable_cells: number;
  prevalence_pct: number;
  radar_positive_cells: number;
  expected_random_5km2: number;
  is_training_event?: boolean;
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

export interface InspectionSite {
  id: string;
  name: string;
  kind: string;
  center: [number, number];
  radar_cells: number;
  survey_cells: number;
  observed_cells: number;
  possible_water_ha: number;
  residents_exposed: number | null;
  residents_in_search: number | null;
  historical_checks: { episode: string; detections: number; observed_cells: number }[];
  repeat_cells: number | null;
  access_roads: GeoJSON.FeatureCollection | null;
  road_water_overlap: GeoJSON.FeatureCollection | null;
  road_overlap_m: number | null;
  repeat_road_overlap_m: number | null;
  nearby_facilities?: { name: string; category: string }[];
  field_check: string;
}

export interface AccessNetwork {
  nodes: [number, number][];
  edges: { a: number; b: number; metres: number; name: string; coords: [number, number][] }[];
  radar_overlap: number[];
}

export interface CandidateAccess {
  baseline: AccessPath | null;
  avoidingRadar: AccessPath | null;
  gaps: [[number, number], [number, number]][];
  gapMetres: number[];
}

export interface AccessPath {
  lines: [number, number][][];
  metres: number;
}

export interface AccessStage {
  gauge_stage_m: number;
  is_reachable: boolean;
  evacuation_distance_m: number | null;
  route: GeoJSON.FeatureCollection | null;
}

export interface ExerciseRouting {
  baseline_km: number | null;
  origin_snap_m: number;
  destination_snap_m: number;
  baseline_route: GeoJSON.FeatureCollection;
  network_gaps: GeoJSON.FeatureCollection;
  first_blocked_stage_m: number | null;
  stages: AccessStage[];
}

export interface ResponseExercise {
  reach: ReachKey;
  event: string;
  episode: string;
  radius_m: number;
  before_date: string;
  during_date: string;
  sites: InspectionSite[];
  population_source: { year: number; label: string; url: string } | null;
  routing: ExerciseRouting | null;
  place_source: string;
  access_network: AccessNetwork;
}

export interface SiteAnalysisGeometry {
  utm_center: [number, number];
  circle_utm_area_m2: number;
  observed_pct: number;
  is_partial_coverage: boolean;
  search_circle: GeoJSON.Polygon;
  unobserved_region: GeoJSON.Polygon | GeoJSON.MultiPolygon | null;
}

export interface ResponseGeometryPayload {
  reach: ReachKey;
  event: string;
  radius_m: number;
  analysis_crs: string;
  sites: Record<string, SiteAnalysisGeometry>;
}

/* Research Atlas Types (exported from verified repository outputs) */
export interface StudyReachMeta {
  key: ReachKey;
  title: string;
  shortLabel: string;
  station: string;
  role: string;
  bounds: [number, number, number, number] | null;
  rivers: GeoJSON.FeatureCollection | null;
  grid_shape: [number, number];
  total_cells: number;
  cell_area_km2: number;
  dem_min_m: number;
  dem_max_m: number;
  near_river_median_m: number | null;
  mapped_rivers: string[];
  event_keys: string[];
  overlays_available: Record<ModelOverlayKey, boolean>;
  has_stage_simulator: boolean;
  has_full_road_classification: boolean;
  has_ahp_local: boolean;
  facilities_count: number;
  warning_level_m: number | null;
  danger_level_m: number | null;
  cwc_telemetry: CwcTelemetry | null;
  cwc_alert_status: string | null;
  negative_flow_share: number | null;
}

export interface EpisodeGaugeMatch {
  station: string;
  before_pass_ist: string;
  during_pass_ist: string;
  before_observed_ist: string | null;
  during_observed_ist: string | null;
  before_level_m: number;
  during_level_m: number;
  rise_m: number;
  lag_minutes: (number | null)[];
  previous_day_mean_during_m: number | null;
  source: string | null;
}

export interface EpisodeOpticalStatus {
  type: 'scene_pair_audit' | '5km2_disagreement_audit' | 'full_reach_optical_audit';
  status: 'cloud_obscured' | 'nearly_all_obscured' | 'corroborated';
  study_window_clear_pct?: number;
  disagreement_cells?: number;
  radar_positive?: number;
  clear_both: number;
  confirmed_new_water: number;
  water_both_dates?: number;
  clear_land_both?: number;
  unresolved?: number;
  supported_fraction_among_clear?: number | string;
  note: string;
}

export interface EpisodeCatalogEntry {
  reach: ReachKey;
  reach_title: string;
  event_key: string;
  episode_label: string;
  display_label: string;
  before_date: string | null;
  during_date: string | null;
  valid_cells: number;
  missing_cells: number;
  radar_positive_cells: number;
  possible_water_ha: number;
  observed_area_km2: number;
  prevalence_pct: number;
  expected_random_5km2: number | null;
  is_training_event: boolean;
  gauge: EpisodeGaugeMatch | null;
  optical: EpisodeOpticalStatus | null;
  freeze: { protocol: string; rf_sha256: string | null } | null;
  settlement_count: number;
  sites_with_detections: number;
  sites_without_detections: number;
}

export interface AhpReachResult {
  weights: Record<string, number>;
  matrix: number[][];
  consistency_ratio: number;
  valid_cells: number;
  cells_by_tier: number[];
  high_stays_high: number;
  same_tier_all_trials: number;
  top_fifth_intersection_over_union: number | null;
  radar_positive: number;
  radar_negative: number;
  pooled_radar_auc: Record<string, number>;
}

export interface GaugeLooBudgetRow {
  area_limit_km2: number;
  hits: number;
  flagged_cells: number;
  flagged_km2: number;
  recall: number;
}

export interface GaugeLooRuleRow {
  hits: number;
  false_alarms: number;
  missed: number;
  correct_negatives: number;
  flagged_cells: number;
  flagged_km2: number;
  recall: number;
  precision: number;
  f1: number;
}

export interface GaugeLooEventResult {
  training_events: string[];
  test_cells: number;
  positive_cells: number;
  gauge_rise_m: number;
  cell_area_km2: number;
  rule_note?: string;
  distance_only: { average_precision: number; area_limited_recall: GaugeLooBudgetRow[] };
  terrain: { average_precision: number; roc_auc: number; area_limited_recall: GaugeLooBudgetRow[] };
  terrain_and_gauge: { average_precision: number; roc_auc: number; area_limited_recall: GaugeLooBudgetRow[] };
  rules_comparison: Record<string, GaugeLooRuleRow>;
}

export interface HamirpurEpisodeComparison {
  reach: string;
  episode: string;
  usable_cells?: number;
  valid_cells?: number;
  radar_positive_cells: number;
  expected_random_hits_at_5km2: number;
  roc_auc: Record<string, number>;
  average_precision: Record<string, number>;
  five_km2_gain_loss_vs_yamuna: {
    hits_nearest_yamuna: number;
    hits_nearest_either: number;
    hits_terrain_forest: number;
    gained_detections: number;
    lost_detections: number;
    net_gain: number;
    both_found: number;
    neither_found: number;
    sum_check: number;
  };
  river_proximity_groups: Record<string, {
    cells: number;
    area_km2: number;
    positive: number;
    detection_rate: number | null;
    missed_terrain: number;
    missed_yamuna: number;
    gained: number;
    lost: number;
  }>;
}

export interface ResearchAtlasPayload {
  generated_at_note: string;
  cwc_snapshot_checked_at_ist: string | null;
  study_reaches: StudyReachMeta[];
  episodes: EpisodeCatalogEntry[];
  ahp: {
    reaches: Record<string, AhpReachResult>;
    kalpi_transferred_auc: number | null;
  };
  agra_kalpi_benchmark: {
    benchmark: {
      rf_feature_importance: Record<string, number>;
      agra_in_sample_auc: Record<string, number>;
      kalpi_holdout_auc: Record<string, number>;
      average_precision: Record<string, number>;
      positive_prevalence: number;
      optimal_decision_threshold: number;
      threshold_source: string;
      confusion_matrix: {
        true_positives: number;
        true_negatives: number;
        false_positives: number;
        false_negatives: number;
        sensitivity: number;
        specificity: number;
      };
      training_samples: number;
      testing_samples: number;
      settings: {
        seed: number;
        background_to_positive_ratio: number;
        spatial_folds: number;
        buffer_columns: number;
      };
    };
    ablation: Record<string, { roc_auc: number; average_precision: number }>;
    xai_response_curves: Record<string, { grid: number[]; score: number[] }>;
  };
  hand_transfer: {
    description: string;
    hand_rf_feature_importance: Record<string, number>;
    portable_lgb_feature_importance: Record<string, number>;
    reaches_river_networks: Record<string, string[]>;
    evaluations: CrossReachEpisodeSummary[];
  };
  stage_hybrid: {
    description: string;
    total_5km2_hits_across_12_events: Record<string, number>;
    evaluations: {
      reach: ReachKey;
      episode: string;
      gauge_rise_m: number;
      positives: number;
      fixed_gate_terrain_weight: number;
      models: Record<string, { roc_auc: number; average_precision: number; hits_5km2: number; recall_5km2: number }>;
    }[];
  };
  gauge_loo_experiments: {
    leave_one_event_out: Record<string, GaugeLooEventResult>;
    kalpi_multi_event: {
      july_2023_event: {
        candidate_hectares: number;
        flooded_cells: number;
        mean_river_distance_m: number;
        rf_roc_auc: number;
        distance_roc_auc: number;
        pr_auc: number;
        measured_gauge_change_m: number;
        at_agra_threshold_0_8236: { tp: number; fp: number; tn: number; fn: number; recall: number; specificity: number; precision: number };
      };
      august_2022_event: {
        candidate_hectares: number;
        flooded_cells: number;
        mean_river_distance_m: number;
        rf_roc_auc: number;
        distance_roc_auc: number;
        pr_auc: number;
        measured_gauge_change_m: number;
        at_agra_threshold_0_8236: { tp: number; fp: number; tn: number; fn: number; recall: number; specificity: number; precision: number };
        at_adaptive_threshold: { threshold: number; tp: number; fp: number; tn: number; fn: number; recall: number; specificity: number; precision: number };
      };
      interpretation: string;
    };
  };
  hamirpur_confluence: {
    august_2022: HamirpurEpisodeComparison;
    july_2023: HamirpurEpisodeComparison;
    multi_reach_ordered: {
      reach: ReachKey;
      episode: string;
      gauge_rise_m: number;
      radar_positive_cells: number;
      terrain_rf_5km2_hits: number;
      nearest_river_5km2_hits: number;
      terrain_advantage: boolean;
    }[];
  };
  optical_and_fusion: {
    hamirpur: Record<string, {
      reach: string;
      episode: string;
      primary_evaluation: {
        study_window_clear_cells: number;
        study_window_clear_pct: number;
        sentinel2_scenes: { before: { id: string; study_window_cloud_pct: number; acquisition_time_utc: string }; during: { id: string; study_window_cloud_pct: number; acquisition_time_utc: string } };
        groups: Record<string, {
          total_cells: number;
          clear_both: number;
          land_to_water: number;
          water_both_dates: number;
          clear_land_both: number;
          water_to_land: number;
          unresolved: number;
          cloud_or_shadow: number;
          supported_fraction_among_clear: number | string;
        }>;
      };
      sensitivity_evaluation: {
        study_window_clear_cells: number;
        study_window_clear_pct: number;
        sentinel2_scenes: { before: { id: string; study_window_cloud_pct: number; acquisition_time_utc: string }; during: { id: string; study_window_cloud_pct: number; acquisition_time_utc: string } };
        groups: Record<string, {
          total_cells: number;
          clear_both: number;
          land_to_water: number;
          water_both_dates: number;
          clear_land_both: number;
          unresolved: number;
          supported_fraction_among_clear: number | string;
        }>;
      };
    }>;
    fresh_disagreement: Record<string, {
      reach: string;
      event: string;
      sentinel2_scenes: { before: { id: string; tile_cloud_cover_pct: number }; during: { id: string; tile_cloud_cover_pct: number } };
      disagreement_overall: { cells: number; clear_both: number; optical_new_water: number; water_on_later_image: number; unresolved: number };
      only_terrain_found: { cells: number; clear_both: number; unresolved: number };
      only_river_distance_found: { cells: number; clear_both: number; optical_new_water: number; water_on_later_image: number; unresolved: number };
    }>;
    agra_2024: {
      sentinel2_optical_scenes_agra_july2024: { id: string; radar_date: string; tile_cloud_percent: number }[];
      optical_comparison: { radar_positive: number; clear_both: number; optical_new_water: number; water_on_later_image: number };
    };
    multi_sensor_fusion: {
      hamirpur_sar_optical_fusion: {
        episode: string;
        valid_sar_cells: number;
        sar_positive_cells: number;
        tier1_high_conf_sar_and_optical_new_water: number;
        tier2_sar_only_optical_unresolved: number;
        tier3_optical_only_radar_missed_new_water: number;
        tier4_preexisting_permanent_water: number;
        tier5_sar_pos_contradicted_by_clear_dry_optical: number;
        combined_union_new_water_cells: number;
        gain_over_sar_only_pct: number;
      }[];
      sentinel1_temporal_gaps: Record<string, { passes_count: number; pass_dates_ist: string[]; inter_pass_gaps_days: number[]; min_monsoon_revisit_days: number }>;
    };
  };
  label_and_dem_audit: {
    sentinel1_dual_pol_archive_audit: { archive: string; folder: string; has_vv: boolean; has_vh: boolean; dual_pol_ready: boolean }[];
    permanent_water_cleanup: {
      agra_training_removed_perm_water_cells: number;
      agra_training_removed_perm_water_positives: number;
      evaluations: {
        event: string;
        raw_positives: number;
        positives_inside_class80_perm_water: number;
        pct_positives_in_perm_water: number;
        floodplain_land_positives: number;
        floodplain_land_cells: number;
        unmasked_rf_on_land: { roc_auc: number; average_precision: number; hits_5km2: number; recall_5km2: number };
        cleaned_rf_on_land: { roc_auc: number; average_precision: number; hits_5km2: number; recall_5km2: number };
      }[];
    };
    dem_canopy_urban_bias_audit: {
      fabdem_status: string;
      reaches: Record<string, {
        total_valid_cells: number;
        tree_cover_pct: number;
        built_up_pct: number;
        combined_non_bare_pct: number;
        high_risk_cells_with_tree_or_builtup: number;
        median_tree_dsm_offset_vs_bare_neighbors_m: number;
        p90_tree_dsm_offset_m: number;
        median_builtup_dsm_offset_vs_bare_neighbors_m: number;
        p90_builtup_dsm_offset_m: number;
      }>;
    };
  };
  exposure: {
    landcover: Record<string, {
      reach: string;
      total_valid_cells: number;
      total_area_ha: number;
      flood_detected_cells: number;
      flood_detected_ha: number;
      landcover_summary: Record<string, { code: number; cells: number; area_ha: number; percentage: number }>;
      ahp_exposure_ha: Record<string, Record<string, number>>;
      flood_by_landcover_ha: Record<string, number>;
    }>;
    hydraulic_depth: Record<string, {
      reach_name: string;
      model: string;
      shoreline_sample_size: number;
      bed_slope_m_per_km: number;
      wse_min_m: number;
      wse_max_m: number;
      hydraulic_drop_m: number;
      inundated_area_ha: number;
      mean_depth_m: number;
      median_depth_m: number;
      max_depth_m: number;
      p90_depth_m: number;
      total_volume_mcm: number;
      shallow_area_ha: number;
      moderate_area_ha: number;
      deep_area_ha: number;
    }>;
    flat_pool_depth: Record<string, {
      reach_name: string;
      scenario: string;
      water_surface_elevation_m: number;
      inundated_area_ha: number;
      mean_depth_m: number;
      max_depth_m: number;
      total_retained_volume_mcm: number;
    }>;
    roads: Record<string, {
      total_network_km: number;
      total_segments: number;
      july_2023_submerged_m: number;
      july_2023_submerged_segments: number;
      august_2022_submerged_m?: number;
      by_highway_classification: Record<string, { total_km: number; sar_submerged_km: number }>;
    }>;
    facilities_and_population_proxy: {
      worldpop_raster_present: boolean;
      population_estimation_basis: string;
      reaches: Record<string, {
        total_osm_facilities: number;
        facility_categories: Record<string, number>;
        facilities_in_sar_2023: number;
        facilities_in_top_5km2_rf: number;
        facilities_in_ahp_high_risk: number;
        builtup_population_proxy: Record<string, number> | null;
      }>;
    };
  };
  scenarios: {
    kalpi_stage_curves: {
      reach: string;
      reference_gauge_station: string;
      warning_level_m: number;
      danger_level_m: number;
      historic_hfl_m: number;
      total_surveyed_roads_km: number;
      stages: {
        gauge_stage_m: number;
        cwc_status: string;
        flooded_cells: number;
        inundated_area_ha: number;
        storage_volume_mcm: number;
        mean_depth_m: number;
        max_depth_m: number;
        submerged_road_km: number;
        submerged_road_pct: number;
      }[];
    };
    kalpi_evacuation_severance: {
      reach: string;
      total_nodes: number;
      total_edges: number;
      origin_settlement: string;
      destination_checkpoint: string;
      baseline_evac_distance_km: number | null;
      critical_severance_stage_m: number | null;
      first_blocked_test_stage_m: number | null;
      origin_snap_distance_m: number;
      destination_snap_distance_m: number;
      edges: { edge_id: number; name: string; highway: string; length_m: number; min_elev_m: number; h_crit_gauge_m: number }[];
      evacuation_simulation: {
        gauge_stage_m: number;
        passable_edges: number;
        failed_edges: number;
        is_reachable: boolean;
        evacuation_distance_m: number | null;
      }[];
    };
  };
}
