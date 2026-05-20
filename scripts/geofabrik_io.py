"""Read Geofabrik OSM shapefile zips, discover layer paths, clip to WGS84 bbox."""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Iterable

import geopandas as gpd
from shapely.geometry import box


def _shp_members(zip_path: Path) -> list[str]:
    with zipfile.ZipFile(zip_path) as zf:
        return [n for n in zf.namelist() if n.lower().endswith(".shp")]


def pick_shapefile(members: Iterable[str], keyword: str) -> str | None:
    kw = keyword.lower()
    hits = [m for m in members if kw in m.lower()]
    if not hits:
        return None
    hits.sort(key=len)
    return hits[0]


def read_layer_from_zip(zip_path: Path, inner_shp: str) -> gpd.GeoDataFrame:
    """Read a .shp member inside a zip (Geofabrik layout)."""
    inner = inner_shp.replace("\\", "/").lstrip("/")
    zp = zip_path.expanduser().resolve().as_posix()
    zip_url = f"zip://{zp}!{inner}"
    try:
        return gpd.read_file(zip_url)
    except Exception:
        url = f"/vsizip/{zp}/{inner}"
        return gpd.read_file(url)


def pick_water_polygon_shp(members: Iterable[str]) -> str | None:
    """Prefer polygon `water` layers over `waterways` (line strings)."""
    mlist = list(members)
    poly = [m for m in mlist if "water" in m.lower() and "waterway" not in m.lower()]
    if poly:
        return min(poly, key=len)
    return pick_shapefile(mlist, "waterways")


def load_osm_layers(
    zip_path: Path,
) -> dict[str, gpd.GeoDataFrame]:
    """Return clipped GeoDataFrames keyed by logical layer name (may be empty if missing)."""
    if not zip_path.is_file():
        raise FileNotFoundError(f"Geofabrik zip not found: {zip_path}")

    members = _shp_members(zip_path)
    if not members:
        raise ValueError(f"No .shp members inside zip: {zip_path}")

    mapping: dict[str, str | None] = {
        "buildings": pick_shapefile(members, "buildings"),
        "water": pick_water_polygon_shp(members),
        "landuse": pick_shapefile(members, "landuse"),
        "natural": pick_shapefile(members, "natural"),
    }

    out: dict[str, gpd.GeoDataFrame] = {}
    for key, inner in mapping.items():
        if not inner:
            continue
        try:
            gdf = read_layer_from_zip(zip_path, inner)
            out[key] = gdf
        except Exception:  # noqa: BLE001
            continue
    return out


def clip_to_bbox(
    gdf: gpd.GeoDataFrame,
    minx: float,
    miny: float,
    maxx: float,
    maxy: float,
) -> gpd.GeoDataFrame:
    if gdf.empty:
        return gdf
    if gdf.crs is None:
        gdf = gdf.set_crs(4326)
    else:
        gdf = gdf.to_crs(4326)
    bbox_poly = box(minx, miny, maxx, maxy)
    clipped = gdf[gdf.geometry.intersects(bbox_poly)].copy()
    if clipped.empty:
        return clipped
    clipped["geometry"] = clipped.geometry.intersection(bbox_poly)
    clipped = clipped[~clipped.geometry.is_empty & clipped.geometry.notna()]
    clipped["geometry"] = clipped.geometry.buffer(0)
    return clipped
