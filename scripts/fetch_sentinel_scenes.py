#!/usr/bin/env python3
"""Query a STAC API for Sentinel-2 scenes per district bbox and save JSON manifests.

Default catalogue: Earth Search (Element 84) — collection `sentinel-2-l2a`.
Does not download full COG assets unless --download-preview is passed (small JP2/PNG
may still be large; use with care).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
import yaml

DEFAULT_STAC = "https://earth-search.aws.element84.com/v1"


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def stac_search(
    client: httpx.Client,
    catalog_url: str,
    collection: str,
    bbox: list[float],
    datetime_range: str,
    max_cloud: float,
    limit: int,
) -> dict[str, Any]:
    url = f"{catalog_url.rstrip('/')}/search"
    body: dict[str, Any] = {
        "collections": [collection],
        "bbox": bbox,
        "datetime": datetime_range,
        "limit": limit,
        "sortby": [{"field": "properties.datetime", "direction": "desc"}],
        "query": {
            "eo:cloud_cover": {
                "lt": max_cloud,
            }
        },
    }
    r = client.post(url, json=body, headers={"Content-Type": "application/json"})
    r.raise_for_status()
    return r.json()


def pick_pair(features: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Pick two items with distinct acquisition dates (newest + next distinct)."""
    if not features:
        return None, None
    by_date: dict[str, dict[str, Any]] = {}
    for f in features:
        dt = (f.get("properties") or {}).get("datetime")
        if not dt or not isinstance(dt, str):
            continue
        day = dt[:10]
        if day not in by_date:
            by_date[day] = f
    sorted_days = sorted(by_date.keys(), reverse=True)
    if len(sorted_days) >= 2:
        return by_date[sorted_days[0]], by_date[sorted_days[1]]
    if len(sorted_days) == 1:
        return by_date[sorted_days[0]], None
    return features[0], features[1] if len(features) > 1 else None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Path to districts YAML (default: config/districts.yaml if present else districts.example).",
    )
    parser.add_argument(
        "--stac-url",
        default=None,
        help=f"STAC catalogue root URL (default: env STAC_CATALOG_URL or {DEFAULT_STAC}).",
    )
    parser.add_argument(
        "--months",
        type=int,
        default=18,
        help="Look back this many months from today for the datetime filter.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=30,
        help="Max STAC items per district search.",
    )
    args = parser.parse_args()
    root = repo_root()
    cfg_path = args.config
    if cfg_path is None:
        preferred = root / "config" / "districts.yaml"
        example = root / "config" / "districts.example.yaml"
        cfg_path = preferred if preferred.exists() else example
    if not cfg_path.exists():
        print(f"Config not found: {cfg_path}", file=sys.stderr)
        return 1

    stac_url = args.stac_url or os.environ.get("STAC_CATALOG_URL") or DEFAULT_STAC

    raw = yaml.safe_load(cfg_path.read_text())
    defaults = raw.get("defaults") or {}
    collection = defaults.get("stac_collection", "sentinel-2-l2a")
    max_cloud = float(defaults.get("max_cloud_cover_pct", 30))
    districts = raw.get("districts") or []

    end = datetime.now(timezone.utc)
    start = end - timedelta(days=30 * args.months)
    dt_range = f"{start.isoformat().replace('+00:00', 'Z')}/{end.isoformat().replace('+00:00', 'Z')}"

    out_root = root / "data" / "raw" / "sentinel"
    out_root.mkdir(parents=True, exist_ok=True)

    catalog_meta = {
        "stac_catalog_url": stac_url,
        "collection": collection,
        "datetime_range": dt_range,
        "max_cloud_cover_pct": max_cloud,
        "generated_at": end.isoformat(),
        "config": str(cfg_path),
    }
    (out_root / "_catalog_run.json").write_text(json.dumps(catalog_meta, indent=2))

    with httpx.Client(timeout=120.0) as client:
        for d in districts:
            code = d["district_code"]
            bbox = d["bbox"]
            print(f"STAC search: {code} bbox={bbox}", file=sys.stderr)
            fc = stac_search(
                client,
                stac_url,
                collection,
                bbox=bbox,
                datetime_range=dt_range,
                max_cloud=max_cloud + 0.01,
                limit=args.limit,
            )
            features = fc.get("features") or []
            newer, older = pick_pair(features)
            block = {
                "district": {k: v for k, v in d.items() if k != "bbox"},
                "bbox": bbox,
                "stac_context": fc.get("context"),
                "items_newest": newer,
                "items_older": older,
                "items_sample": features[:5],
            }
            dest_dir = out_root / code
            dest_dir.mkdir(parents=True, exist_ok=True)
            (dest_dir / "stac_pair.json").write_text(json.dumps(block, indent=2))
            (dest_dir / "stac_page.json").write_text(json.dumps(fc, indent=2))
            print(f"  wrote {dest_dir / 'stac_pair.json'} ({len(features)} features)", file=sys.stderr)

    print(str(out_root))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
