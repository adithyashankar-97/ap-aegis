"""Load STAC pair manifests written by scripts/fetch_sentinel_scenes.py into DB-friendly rows."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _item_meta(item: dict[str, Any] | None) -> dict[str, Any] | None:
    if not item:
        return None
    props = item.get("properties") or {}
    dt = props.get("datetime") or props.get("start_datetime") or ""
    day = str(dt)[:10] if dt else None
    cc = props.get("eo:cloud_cover")
    if cc is None and "earthsearch:cloud_cover" in props:
        cc = props.get("earthsearch:cloud_cover")
    self_href = None
    for link in item.get("links") or []:
        if link.get("rel") == "self" and link.get("href"):
            self_href = link["href"]
            break
    geom = item.get("geometry")
    return {
        "product_id": item.get("id"),
        "granule_id": item.get("id"),
        "acquisition_date": day,
        "cloud_cover_pct": float(cc) if cc is not None else None,
        "uri": self_href,
        "geometry": geom,
    }


def load_stac_pair_for_district(repo_root: Path, district_code: str) -> tuple[dict | None, dict | None]:
    path = repo_root / "data" / "raw" / "sentinel" / district_code / "stac_pair.json"
    if not path.is_file():
        return None, None
    data = json.loads(path.read_text())
    newer = data.get("items_newest")
    older = data.get("items_older")
    return _item_meta(newer), _item_meta(older)
