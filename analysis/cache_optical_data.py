"""Fetch the registered optical scenes and verify cached imagery against the audit."""
import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import requests

ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = ROOT / "reaches/hamirpur/optical_cache"
AUDIT = json.loads((ROOT / "regional/hamirpur_optical_audit.json").read_text())
SCENES = sorted(AUDIT["scl_sha256"])


def validate(scene, tif, metadata):
    item = json.loads(metadata.read_text(encoding="utf-8"))
    fields = dict(datetime=item["properties"]["datetime"], cloud_cover=item["properties"]["eo:cloud_cover"],
                  href=item["assets"]["scl"]["href"])
    if item["id"] != scene or fields != AUDIT["scene_metadata"][scene]:
        raise ValueError(f"Optical catalog metadata mismatch for {scene}")
    if hashlib.sha256(tif.read_bytes()).hexdigest() != AUDIT["scl_sha256"][scene]:
        raise ValueError(f"Optical raster checksum mismatch for {scene}")


def fetch_and_cache(s2_id, force_download=False):
    CACHE_DIR.mkdir(exist_ok=True)
    tif = CACHE_DIR / f"{s2_id}_scl.tif"
    metadata = CACHE_DIR / f"{s2_id}_meta.json"
    if not force_download and tif.exists() and metadata.exists():
        validate(s2_id, tif, metadata)
        return tif
    url = f"https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/{s2_id}"
    response = requests.get(url, timeout=30)
    response.raise_for_status()
    item = response.json()
    with TemporaryDirectory(dir=CACHE_DIR) as tmp:
        meta, image = Path(tmp) / metadata.name, Path(tmp) / tif.name
        meta.write_text(json.dumps(item, indent=2), encoding="utf-8")
        response = requests.get(item["assets"]["scl"]["href"], timeout=120)
        response.raise_for_status()
        image.write_bytes(response.content)
        validate(s2_id, image, meta)
        image.replace(tif)
        meta.replace(metadata)
    return tif


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    for scene in SCENES:
        fetch_and_cache(scene, args.refresh)
