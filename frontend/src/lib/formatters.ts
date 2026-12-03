import type { CwcTelemetry } from '../types/flood';

export function fmtNum(value: number | null | undefined, decimals = 0): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—';
  return Number(value.toFixed(decimals)).toLocaleString(undefined, {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
}

export function fmtInt(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—';
  return Math.round(value).toLocaleString();
}

export function fmtMeters(value: number | null | undefined, decimals = 1, suffix = 'm'): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—';
  return `${Number(value.toFixed(decimals)).toLocaleString(undefined, {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })} ${suffix}`;
}

export function fmtHa(value: number | null | undefined, decimals = 2): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—';
  return `${fmtNum(value, decimals)} ha`;
}

export function fmtKm2(value: number | null | undefined, decimals = 2): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—';
  return `${fmtNum(value, decimals)} km²`;
}

export function fmtPct(value: number | null | undefined, decimals = 1, isFraction = false): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—';
  const pct = isFraction ? value * 100 : value;
  return `${pct.toFixed(decimals)}%`;
}

export function fmtScore(value: number | null | undefined, decimals = 3): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—';
  return Number(value).toFixed(decimals);
}

export function fmtCoord(lat: number, lon: number): string {
  return `${lat.toFixed(5)}°N, ${lon.toFixed(5)}°E`;
}

export function fmtSignedMeters(value: number | null | undefined, decimals = 2): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—';
  const sign = value > 0 ? '+' : '';
  return `${sign}${value.toFixed(decimals)} m`;
}

export function fmtPopEstimate(value: number | null | undefined, zeroOverlapLabel = false): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return 'Unavailable';
  if (zeroOverlapLabel && value === 0) return 'No overlap estimated';
  if (value > 0 && value < 1) return 'Less than 1';
  return `About ${Math.round(value).toLocaleString()}`;
}

export function fmtTimestampIST(ts: string | null | undefined): string {
  if (!ts) return 'Unavailable';
  return ts.replace(/\.\d+/, '').replace('T', ' ').replace('+05:30', ' IST');
}

export function getArchivedGaugeSummary(telemetry: CwcTelemetry | null | undefined, alertStatus: string | null | undefined) {
  if (!telemetry || telemetry.latest_level_m == null) {
    return { levelText: '—', badgeLabel: 'Unavailable', tone: 'neutral' as const, timestampText: 'Unavailable' };
  }
  const normalizedAlert = (alertStatus || 'NORMAL').toUpperCase();
  const tone =
    normalizedAlert.includes('DANGER') || normalizedAlert.includes('HFL')
      ? ('danger' as const)
      : normalizedAlert.includes('WARN')
      ? ('warn' as const)
      : ('neutral' as const);
  return {
    levelText: `${telemetry.latest_level_m.toFixed(2)} m MSL`,
    badgeLabel: `Archived snapshot · ${normalizedAlert.toLowerCase().replace(/_/g, ' ')}`,
    tone,
    timestampText: fmtTimestampIST(telemetry.latest_timestamp_ist),
  };
}
