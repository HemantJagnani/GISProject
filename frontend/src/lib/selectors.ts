import type {
  CrossReachEpisodeSummary,
  EpisodeCatalogEntry,
  FacilityItem,
  InspectionSite,
  ReachKey,
  ResearchAtlasPayload,
  StudyReachMeta,
} from '../types/flood';

export function getReachMeta(atlas: ResearchAtlasPayload | null, reach: ReachKey): StudyReachMeta | undefined {
  return atlas?.study_reaches.find((r) => r.key === reach);
}

export function getEpisodeMeta(
  atlas: ResearchAtlasPayload | null,
  reach: ReachKey,
  eventKey: string
): EpisodeCatalogEntry | undefined {
  return atlas?.episodes.find((e) => e.reach === reach && e.event_key === eventKey);
}

export function computeCrossReachAggregates(
  evaluations: CrossReachEpisodeSummary[],
  modelKeys: string[],
  excludeTraining = false
): Record<string, { totalHits5km2: number; totalPositives: number; meanAuc: number; meanAp: number; count: number }> {
  const subset = excludeTraining ? evaluations.filter((e) => !e.is_training_event) : evaluations;
  const totalPositives = subset.reduce((acc, e) => acc + e.radar_positive_cells, 0);
  const out: Record<string, { totalHits5km2: number; totalPositives: number; meanAuc: number; meanAp: number; count: number }> = {};

  for (const mKey of modelKeys) {
    let hits = 0;
    let aucSum = 0;
    let apSum = 0;
    let validN = 0;
    for (const ev of subset) {
      const m = ev.models[mKey];
      if (!m) continue;
      hits += m.hits_5km2 ?? 0;
      if (m.roc_auc != null) aucSum += m.roc_auc;
      if (m.average_precision != null) apSum += m.average_precision;
      validN += 1;
    }
    out[mKey] = {
      totalHits5km2: hits,
      totalPositives,
      meanAuc: validN ? aucSum / validN : 0,
      meanAp: validN ? apSum / validN : 0,
      count: validN,
    };
  }
  return out;
}

export function groupFacilityCategories(facilities: FacilityItem[]) {
  let medical = 0;
  let education = 0;
  let civic = 0;
  for (const f of facilities) {
    if (/hospital|clinic|doctors|pharmacy/.test(f.category)) medical += 1;
    else if (/school|college|university/.test(f.category)) education += 1;
    else civic += 1;
  }
  return { total: facilities.length, medical, education, civic };
}

export function getFacilityGroup(category: string): 'medical' | 'education' | 'civic' {
  if (/hospital|clinic|doctors|pharmacy/.test(category)) return 'medical';
  if (/school|college|university/.test(category)) return 'education';
  return 'civic';
}

export type SiteFilterMode = 'all' | 'detected' | 'none_detected' | 'partial_coverage' | 'checked';

export function filterAndClassifySites(
  sites: InspectionSite[],
  query: string,
  filterMode: SiteFilterMode,
  checkedMap: Record<string, { status: string }>
): InspectionSite[] {
  const norm = (s: string) => s.normalize('NFD').replace(/\p{M}/gu, '').toLocaleLowerCase();
  const q = norm(query.trim());

  return sites.filter((site) => {
    if (q && !norm(site.name).includes(q)) return false;
    if (filterMode === 'detected') return site.radar_cells > 0;
    if (filterMode === 'none_detected') return site.observed_cells > 0 && site.radar_cells === 0;
    if (filterMode === 'partial_coverage') return site.observed_cells < site.survey_cells;
    if (filterMode === 'checked') return Boolean(checkedMap[site.id] && checkedMap[site.id].status !== 'To check');
    return true;
  });
}

export function getSiteCoverageTag(site: InspectionSite): {
  label: string;
  tone: 'info' | 'neutral' | 'warn';
} {
  if (site.observed_cells === 0) {
    return { label: 'Radar coverage unavailable', tone: 'warn' };
  }
  if (site.observed_cells < site.survey_cells) {
    return {
      label: site.radar_cells > 0 ? 'Detections · partial coverage' : 'Partial coverage · no change',
      tone: 'warn',
    };
  }
  if (site.radar_cells > 0) {
    return { label: `${site.radar_cells} detections nearby`, tone: 'info' };
  }
  return { label: 'No change detected nearby', tone: 'neutral' };
}
