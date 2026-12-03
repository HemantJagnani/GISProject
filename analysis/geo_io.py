"""Pure-Python GeoTIFF I/O and EPSG:32644 (UTM 44N) <-> EPSG:4326 coordinate utilities.

Allows analysis and extension modules to run both in standard Python (NumPy + Pillow)
and inside QGIS Python environments without requiring GDAL bindings for core raster math.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Tuple

import numpy as np
from PIL import Image


def _parse_geokey_raster_type(tag_v2: dict) -> int:
    """Return GTRasterTypeGeoKey (1=PixelIsArea, 2=PixelIsPoint). Defaults to 1."""
    geokeys = tag_v2.get(34735)
    if not geokeys or len(geokeys) < 4:
        return 1
    num_keys = geokeys[3]
    for i in range(num_keys):
        idx = 4 + i * 4
        if idx + 3 >= len(geokeys):
            break
        key_id, _, _, value = geokeys[idx : idx + 4]
        if key_id == 1025:
            return int(value)
    return 1


def read_geotiff(path: str | Path, as_float: bool = True) -> dict:
    """Read a single-band GeoTIFF and return array, geotransform, nodata, and WGS84 bounds."""
    path = Path(path)
    with Image.open(path) as img:
        arr = np.array(img)
        tags = img.tag_v2

        scale = tags.get(33550, (30.0, 30.0, 0.0))
        tie = tags.get(33922, (0.0, 0.0, 0.0, 0.0, 0.0, 0.0))
        nodata_raw = tags.get(42113)
        raster_type = _parse_geokey_raster_type(tags)

    dx = float(scale[0])
    dy = -float(scale[1])
    x0 = float(tie[3]) - float(tie[0]) * dx
    y0 = float(tie[4]) - float(tie[1]) * dy
    if raster_type == 2:
        # GDAL converts PixelIsPoint tiepoints to corner-of-pixel coordinates
        x0 -= 0.5 * dx
        y0 -= 0.5 * dy

    nodata = None
    if nodata_raw is not None:
        try:
            nodata = float(str(nodata_raw).strip("\x00 "))
        except ValueError:
            nodata = None

    if as_float:
        out = arr.astype(np.float32)
        if nodata is not None:
            out[out == nodata] = np.nan
    else:
        out = arr

    h, w = out.shape[:2]
    gt = (x0, dx, 0.0, y0, 0.0, dy)
    bounds_utm = (x0, y0 + h * dy, x0 + w * dx, y0)
    outline_wgs84 = utm_outline_wgs84(gt, (h, w))
    lats = [pt[0] for pt in outline_wgs84[:-1]]
    lons = [pt[1] for pt in outline_wgs84[:-1]]
    bounds_wgs84 = [
        round(min(lats), 6),
        round(min(lons), 6),
        round(max(lats), 6),
        round(max(lons), 6),
    ]
    return {
        "array": out,
        "shape": (h, w),
        "geotransform": gt,
        "nodata": nodata,
        "pixel_area_km2": abs(dx * dy) / 1e6,
        "bounds_utm": bounds_utm,
        "bounds_wgs84": bounds_wgs84,
        "utm_outline_wgs84": outline_wgs84,
    }


def utm_outline_wgs84(gt: Tuple[float, ...], shape: Tuple[int, int]) -> list[list[float]]:
    """Return closed [lat, lon] quad of the true rotated EPSG:32644 raster footprint."""
    x0, dx, _, y0, _, dy = gt
    h, w = shape[:2]
    x1, y1 = x0 + w * dx, y0 + h * dy
    corners_utm = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
    return [
        [round(float(lat), 6), round(float(lon), 6)]
        for lon, lat in (utm44n_to_wgs84(cx, cy) for cx, cy in corners_utm)
    ]


def utm44n_to_wgs84(easting: np.ndarray | float, northing: np.ndarray | float) -> Tuple[np.ndarray | float, np.ndarray | float]:
    """Convert EPSG:32644 (WGS 84 / UTM Zone 44N) coordinates to (lon, lat) in degrees."""
    a = 6378137.0
    f = 1.0 / 298.257223563
    e2 = f * (2.0 - f)
    ep2 = e2 / (1.0 - e2)
    k0 = 0.9996
    lon0 = math.radians(81.0)  # Central meridian for UTM zone 44

    x = np.asarray(easting, dtype=np.float64) - 500000.0
    y = np.asarray(northing, dtype=np.float64)
    m = y / k0
    mu = m / (a * (1.0 - e2 / 4.0 - 3.0 * e2**2 / 64.0 - 5.0 * e2**3 / 256.0))

    e1 = (1.0 - math.sqrt(1.0 - e2)) / (1.0 + math.sqrt(1.0 - e2))
    j1 = 3.0 * e1 / 2.0 - 27.0 * e1**3 / 32.0
    j2 = 21.0 * e1**2 / 16.0 - 55.0 * e1**4 / 32.0
    j3 = 151.0 * e1**3 / 96.0
    j4 = 1097.0 * e1**4 / 512.0

    fp = mu + j1 * np.sin(2.0 * mu) + j2 * np.sin(4.0 * mu) + j3 * np.sin(6.0 * mu) + j4 * np.sin(8.0 * mu)
    sin_fp = np.sin(fp)
    cos_fp = np.cos(fp)
    tan_fp = np.tan(fp)

    c1 = ep2 * cos_fp**2
    t1 = tan_fp**2
    r1 = a * (1.0 - e2) / np.power(1.0 - e2 * sin_fp**2, 1.5)
    n1 = a / np.sqrt(1.0 - e2 * sin_fp**2)
    d = x / (n1 * k0)

    q1 = n1 * tan_fp / r1
    q2 = d**2 / 2.0
    q3 = (5.0 + 3.0 * t1 + 10.0 * c1 - 4.0 * c1**2 - 9.0 * ep2) * d**4 / 24.0
    q4 = (61.0 + 90.0 * t1 + 298.0 * c1 + 45.0 * t1**2 - 3.0 * c1**2 - 252.0 * ep2) * d**6 / 720.0
    lat = fp - q1 * (q2 - q3 + q4)

    q5 = d
    q6 = (1.0 + 2.0 * t1 + c1) * d**3 / 6.0
    q7 = (5.0 - 2.0 * c1 + 28.0 * t1 - 3.0 * c1**2 + 8.0 * ep2 + 24.0 * t1**2) * d**5 / 120.0
    lon = lon0 + (q5 - q6 + q7) / cos_fp

    lon_deg = np.degrees(lon)
    lat_deg = np.degrees(lat)
    if np.ndim(easting) == 0 and np.ndim(northing) == 0:
        return float(lon_deg), float(lat_deg)
    return lon_deg, lat_deg


def wgs84_to_utm44n(lon_deg: np.ndarray | float, lat_deg: np.ndarray | float) -> Tuple[np.ndarray | float, np.ndarray | float]:
    """Convert WGS84 (lon, lat) in degrees to EPSG:32644 (easting, northing) in metres."""
    a = 6378137.0
    f = 1.0 / 298.257223563
    e2 = f * (2.0 - f)
    ep2 = e2 / (1.0 - e2)
    k0 = 0.9996
    lon0 = math.radians(81.0)

    lat = np.radians(np.asarray(lat_deg, dtype=np.float64))
    lon = np.radians(np.asarray(lon_deg, dtype=np.float64))
    sin_lat = np.sin(lat)
    cos_lat = np.cos(lat)
    tan_lat = np.tan(lat)

    n = a / np.sqrt(1.0 - e2 * sin_lat**2)
    t = tan_lat**2
    c = ep2 * cos_lat**2
    a_term = cos_lat * (lon - lon0)

    m = a * (
        (1.0 - e2 / 4.0 - 3.0 * e2**2 / 64.0 - 5.0 * e2**3 / 256.0) * lat
        - (3.0 * e2 / 8.0 + 3.0 * e2**2 / 32.0 + 45.0 * e2**3 / 1024.0) * np.sin(2.0 * lat)
        + (15.0 * e2**2 / 256.0 + 45.0 * e2**3 / 1024.0) * np.sin(4.0 * lat)
        - (35.0 * e2**3 / 3072.0) * np.sin(6.0 * lat)
    )

    easting = 500000.0 + k0 * n * (
        a_term
        + (1.0 - t + c) * a_term**3 / 6.0
        + (5.0 - 18.0 * t + t**2 + 72.0 * c - 58.0 * ep2) * a_term**5 / 120.0
    )
    northing = k0 * (
        m
        + n
        * tan_lat
        * (
            a_term**2 / 2.0
            + (5.0 - t + 9.0 * c + 4.0 * c**2) * a_term**4 / 24.0
            + (61.0 - 58.0 * t + t**2 + 600.0 * c - 330.0 * ep2) * a_term**6 / 720.0
        )
    )
    if np.ndim(lon_deg) == 0 and np.ndim(lat_deg) == 0:
        return float(easting), float(northing)
    return easting, northing


def area_limited_recall(scores: np.ndarray, truth: np.ndarray, area_limits_km2: list[float], cell_area_km2: float) -> list[dict]:
    """Include the largest complete set of score-tied groups within each area budget."""
    levels, counts = np.unique(scores, return_counts=True)
    levels = levels[::-1]
    areas = np.cumsum(counts[::-1]) * cell_area_km2
    total_pos = int(truth.sum())
    rows = []
    for limit in area_limits_km2:
        groups = int(np.searchsorted(areas, limit, side="right"))
        threshold = float(levels[groups - 1]) if groups else None
        selected = (scores >= threshold) if groups else np.zeros(len(truth), dtype=bool)
        hits = int(truth[selected].sum())
        flagged = int(selected.sum())
        rows.append(
            {
                "area_limit_km2": limit,
                "threshold": threshold,
                "hits": hits,
                "missed": total_pos - hits,
                "flagged_cells": flagged,
                "flagged_km2": round(flagged * cell_area_km2, 4),
                "recall": round(hits / max(total_pos, 1), 4),
                "precision": round(hits / flagged, 4) if flagged > 0 else 0.0,
            }
        )
    return rows
