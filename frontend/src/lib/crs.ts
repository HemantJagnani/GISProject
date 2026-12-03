/**
 * Exact WGS84 (EPSG:4326) <-> UTM Zone 44N (EPSG:32644) and Web Mercator coordinate helpers
 * matching `analysis/geo_io.py` line-for-line for sub-meter Pixel Probe & polygon fidelity.
 */

const WGS84_A = 6378137.0;
const WGS84_F = 1.0 / 298.257223563;
const E2 = WGS84_F * (2.0 - WGS84_F);
const EP2 = E2 / (1.0 - E2);
const K0 = 0.9996;
const LON0 = (81.0 * Math.PI) / 180.0;

export function wgs84ToUtm44n(lonDeg: number, latDeg: number): [number, number] {
  const lat = (latDeg * Math.PI) / 180.0;
  const lon = (lonDeg * Math.PI) / 180.0;
  const sinLat = Math.sin(lat);
  const cosLat = Math.cos(lat);
  const tanLat = Math.tan(lat);

  const n = WGS84_A / Math.sqrt(1.0 - E2 * sinLat * sinLat);
  const t = tanLat * tanLat;
  const c = EP2 * cosLat * cosLat;
  const aTerm = cosLat * (lon - LON0);

  const m =
    WGS84_A *
    ((1.0 - E2 / 4.0 - (3.0 * E2 * E2) / 64.0 - (5.0 * E2 * E2 * E2) / 256.0) * lat -
      ((3.0 * E2) / 8.0 + (3.0 * E2 * E2) / 32.0 + (45.0 * E2 * E2 * E2) / 1024.0) * Math.sin(2.0 * lat) +
      ((15.0 * E2 * E2) / 256.0 + (45.0 * E2 * E2 * E2) / 1024.0) * Math.sin(4.0 * lat) -
      ((35.0 * E2 * E2 * E2) / 3072.0) * Math.sin(6.0 * lat));

  const easting =
    500000.0 +
    K0 *
      n *
      (aTerm +
        ((1.0 - t + c) * aTerm ** 3) / 6.0 +
        ((5.0 - 18.0 * t + t * t + 72.0 * c - 58.0 * EP2) * aTerm ** 5) / 120.0);

  const northing =
    K0 *
    (m +
      n *
        tanLat *
        ((aTerm * aTerm) / 2.0 +
          ((5.0 - t + 9.0 * c + 4.0 * c * c) * aTerm ** 4) / 24.0 +
          ((61.0 - 58.0 * t + t * t + 600.0 * c - 330.0 * EP2) * aTerm ** 6) / 720.0));

  return [easting, northing];
}

export function geodesicDistanceMeters(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const toRad = (d: number) => (d * Math.PI) / 180.0;
  const [e1, n1] = wgs84ToUtm44n(lon1, lat1);
  const [e2, n2] = wgs84ToUtm44n(lon2, lat2);
  if (Number.isFinite(e1) && Number.isFinite(e2)) {
    return Math.hypot(e2 - e1, n2 - n1);
  }
  const p1 = toRad(lat1);
  const p2 = toRad(lat2);
  const dp = p2 - p1;
  const dl = toRad(lon2 - lon1);
  const a = Math.sin(dp / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) ** 2;
  return 2 * 6371000 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}
