#!/usr/bin/env python3
"""Seed PostGIS: districts from YAML, optional Geofabrik OSM buildings + GIS layers (clipped), STAC imagery manifests, synthetic T1/T2 deltas for change detection demos.

Requires DATABASE_URL (postgresql+psycopg://...) and applied Alembic migrations.

Usage (synthetic grid only — no zip):
  DATABASE_URL=... .venv/bin/python scripts/seed_demo.py --reset --config config/districts.example.yaml

Usage (real OSM from Geofabrik **southern-zone** zip — download with scripts/download_geofabrik_ap.py):
  DATABASE_URL=... .venv/bin/python scripts/seed_demo.py --reset --config config/districts.example.yaml \\
    --geofabrik-zip data/raw/geofabrik/southern-zone-latest-free.shp.zip --max-buildings 1500

Optional Sentinel-2 metadata: run scripts/fetch_sentinel_scenes.py first so
data/raw/sentinel/<district_code>/stac_pair.json exists; otherwise placeholder imagery rows are used.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path
from typing import Any
from uuid import UUID

import geopandas as gpd
import pandas as pd
import yaml
from shapely import from_wkt as shp_from_wkt
from shapely import to_wkt as shp_to_wkt
from sqlalchemy import create_engine, text

from geofabrik_io import clip_to_bbox, load_osm_layers
from stac_manifest import load_stac_pair_for_district


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def load_config(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text())


def map_land_use_from_osm(fclass: str | None) -> str:
    if not fclass:
        return "built_residential"
    fc = str(fclass).lower()
    if "indust" in fc:
        return "built_industrial"
    if any(x in fc for x in ("retail", "commercial", "shop", "mall", "office")):
        return "built_commercial"
    return "built_residential"


def map_gis_layer_type(logical: str) -> str:
    if logical == "water":
        return "water_body"
    if logical == "landuse":
        return "landuse"
    if logical == "natural":
        return "natural"
    return "other"


def row_props_json(row: Any) -> str:
    d = row.drop(labels=["geometry"]).to_dict()
    out: dict[str, Any] = {}
    for k, v in d.items():
        if v is None:
            out[k] = None
            continue
        if isinstance(v, float) and not math.isfinite(v):
            out[k] = None
            continue
        try:
            if pd.isna(v):
                out[k] = None
                continue
        except (TypeError, ValueError):
            pass
        if isinstance(v, (bool, int, str, float)):
            out[k] = v
        else:
            out[k] = str(v)
    return json.dumps(out, allow_nan=False)


def _insert_one_imagery(
    conn,
    district_id: UUID,
    meta: dict[str, Any] | None,
    fallback_product: str,
    fallback_date: str,
    minx: float,
    miny: float,
    maxx: float,
    maxy: float,
) -> UUID:
    if meta and meta.get("product_id"):
        gj = meta.get("geometry")
        if gj:
            row = conn.execute(
                text(
                    """
                    INSERT INTO imagery_catalogue (
                      district_id, acquisition_date, sensor, product_id, granule_id,
                      resolution_m, uri, footprint, cloud_cover_pct
                    )
                    VALUES (
                      :district_id,
                      CAST(:acq AS date),
                      'Sentinel-2',
                      :product_id,
                      :granule_id,
                      10.0,
                      :uri,
                      ST_Envelope(ST_SetSRID(ST_GeomFromGeoJSON(CAST(:gj_text AS json)), 4326)),
                      :cc
                    )
                    RETURNING id
                    """
                ),
                {
                    "district_id": district_id,
                    "acq": meta.get("acquisition_date") or fallback_date,
                    "product_id": meta.get("product_id"),
                    "granule_id": meta.get("granule_id"),
                    "uri": meta.get("uri") or f"stac://{meta.get('product_id')}",
                    "gj_text": json.dumps(gj),
                    "cc": meta.get("cloud_cover_pct"),
                },
            ).one()
        else:
            row = conn.execute(
                text(
                    """
                    INSERT INTO imagery_catalogue (
                      district_id, acquisition_date, sensor, product_id, granule_id,
                      resolution_m, uri, footprint, cloud_cover_pct
                    )
                    VALUES (
                      :district_id,
                      CAST(:acq AS date),
                      'Sentinel-2',
                      :product_id,
                      :granule_id,
                      10.0,
                      :uri,
                      ST_SetSRID(ST_MakeEnvelope(:minx,:miny,:maxx,:maxy),4326),
                      :cc
                    )
                    RETURNING id
                    """
                ),
                {
                    "district_id": district_id,
                    "acq": meta.get("acquisition_date") or fallback_date,
                    "product_id": meta.get("product_id"),
                    "granule_id": meta.get("granule_id"),
                    "uri": meta.get("uri") or f"stac://{meta.get('product_id')}",
                    "minx": minx,
                    "miny": miny,
                    "maxx": maxx,
                    "maxy": maxy,
                    "cc": meta.get("cloud_cover_pct"),
                },
            ).one()
        return row[0]

    row = conn.execute(
        text(
            """
            INSERT INTO imagery_catalogue (
              district_id, acquisition_date, sensor, product_id, granule_id,
              resolution_m, uri, footprint, cloud_cover_pct
            )
            VALUES (
              :district_id,
              CAST(:acq AS date),
              'Sentinel-2',
              :product_id,
              :granule_id,
              10.0,
              :uri,
              ST_SetSRID(ST_MakeEnvelope(:minx,:miny,:maxx,:maxy),4326),
              :cc
            )
            RETURNING id
            """
        ),
        {
            "district_id": district_id,
            "acq": fallback_date,
            "product_id": fallback_product,
            "granule_id": fallback_product,
            "uri": f"placeholder://sentinel-2/{fallback_product}",
            "minx": minx,
            "miny": miny,
            "maxx": maxx,
            "maxy": maxy,
            "cc": 15.0,
        },
    ).one()
    return row[0]


def insert_imagery_pair(
    conn,
    district_id: UUID,
    district_code: str,
    minx: float,
    miny: float,
    maxx: float,
    maxy: float,
    repo: Path,
) -> UUID:
    newer, older = load_stac_pair_for_district(repo, district_code)
    # baseline_image_id: use newer scene first (matches “T1” placeholder convention)
    id_newer = _insert_one_imagery(
        conn,
        district_id,
        newer,
        f"{district_code}-S2-newer",
        "2024-01-15",
        minx,
        miny,
        maxx,
        maxy,
    )
    _insert_one_imagery(
        conn,
        district_id,
        older,
        f"{district_code}-S2-older",
        "2024-07-20",
        minx,
        miny,
        maxx,
        maxy,
    )
    return id_newer


def insert_master_plan_zone(
    conn,
    district_id: UUID,
    minx: float,
    miny: float,
    maxx: float,
    maxy: float,
) -> None:
    conn.execute(
        text(
            """
            INSERT INTO gis_layer_feature (district_id, layer_type, properties, geom)
            VALUES (
              :district_id,
              'master_plan_zone',
              CAST(:props AS jsonb),
              ST_SetSRID(ST_MakeEnvelope(:ix, :iy, :ax, :ay), 4326)
            )
            """
        ),
        {
            "district_id": district_id,
            "props": json.dumps({"zone_code": "RES-A", "label": "Demo residential zone"}),
            "ix": minx + (maxx - minx) * 0.25,
            "iy": miny + (maxy - miny) * 0.25,
            "ax": minx + (maxx - minx) * 0.75,
            "ay": miny + (maxy - miny) * 0.75,
        },
    )


def insert_osm_gis_layers(
    conn,
    district_id: UUID,
    layers: dict[str, gpd.GeoDataFrame],
    minx: float,
    miny: float,
    maxx: float,
    maxy: float,
    max_per_layer: int,
) -> dict[str, int]:
    counts: dict[str, int] = {}
    for logical, gdf in layers.items():
        if logical == "buildings":
            continue
        clipped = clip_to_bbox(gdf, minx, miny, maxx, maxy)
        if clipped.empty:
            continue
        lt = map_gis_layer_type(logical)
        n = 0
        for _, row in clipped.head(max_per_layer).iterrows():
            geom = row.geometry
            if geom is None or geom.is_empty:
                continue
            wkt = geom.wkt
            conn.execute(
                text(
                    """
                    INSERT INTO gis_layer_feature (district_id, layer_type, properties, geom)
                    VALUES (
                      :district_id,
                      CAST(:layer_type AS gis_layer_type),
                      CAST(:props AS jsonb),
                      ST_SetSRID(ST_GeomFromText(:wkt, 4326), 4326)
                    )
                    """
                ),
                {
                    "district_id": district_id,
                    "layer_type": lt,
                    "props": row_props_json(row),
                    "wkt": wkt,
                },
            )
            n += 1
        counts[logical] = n
    return counts


def insert_osm_buildings(
    conn,
    district_id: UUID,
    ulb_id: UUID,
    baseline_id: UUID,
    buildings: gpd.GeoDataFrame,
    minx: float,
    miny: float,
    maxx: float,
    maxy: float,
    max_buildings: int,
) -> list[UUID]:
    clipped = clip_to_bbox(buildings, minx, miny, maxx, maxy)
    if clipped.empty:
        return []
    if "geometry" not in clipped.columns:
        return []
    g2 = clipped.assign(_a=clipped.geometry.area).sort_values("_a", ascending=False).head(max_buildings)
    ordered: list[UUID] = []
    fclass_col = "fclass" if "fclass" in g2.columns else ("type" if "type" in g2.columns else None)
    for _, row in g2.iterrows():
        geom = row.geometry
        if geom is None or geom.is_empty:
            continue
        wkt = geom.wkt
        fc = row.get(fclass_col) if fclass_col else None
        lu = map_land_use_from_osm(str(fc) if fc is not None else None)
        pid_row = conn.execute(
            text(
                """
                INSERT INTO property_record (
                  district_id, ulb_boundary_id, geom, land_use_type,
                  built_up_area_sqm, confidence_score, verification_status, baseline_image_id
                )
                VALUES (
                  :district_id, :ulb_id,
                  ST_SetSRID(ST_GeomFromText(:wkt, 4326), 4326),
                  CAST(:lu AS land_use_type),
                  ST_Area(ST_Transform(ST_SetSRID(ST_GeomFromText(:wkt, 4326), 4326), 32644)),
                  0.75,
                  'auto_verified',
                  :baseline_id
                )
                RETURNING property_id
                """
            ),
            {
                "district_id": district_id,
                "ulb_id": ulb_id,
                "wkt": wkt,
                "lu": lu,
                "baseline_id": baseline_id,
            },
        ).one()
        pid: UUID = pid_row[0]
        ordered.append(pid)
        conn.execute(
            text(
                """
                INSERT INTO property_snapshot (district_id, property_id, label, geom)
                VALUES (:district_id, :pid, 'T1', ST_SetSRID(ST_GeomFromText(:wkt, 4326), 4326))
                """
            ),
            {"district_id": district_id, "pid": pid, "wkt": wkt},
        )
    return ordered


def _t2_expansion_osm(g: Any, outward_m: float = 2.0) -> Any:
    """Grow footprint slightly in **meters** (local CRS), then back to WGS84.

    The previous demo used ``g.buffer(k * degree)`` on EPSG:4326. Shapely treats that as
    **degrees**, so a small numeric factor can mean hundreds of metres — bloated T2
    footprints unrelated to the OSM building outline.
    """
    if g is None or g.is_empty:
        return g
    ser = gpd.GeoSeries([g], crs="EPSG:4326")
    try:
        utm = ser.estimate_utm_crs()
    except Exception:
        from shapely.affinity import scale

        c = g.centroid
        return scale(g, xfact=1.035, yfact=1.035, origin=(c.x, c.y))
    grown = ser.to_crs(utm).buffer(float(outward_m)).to_crs(4326).iloc[0]
    return grown if grown.is_valid else grown.buffer(0)


def apply_synthetic_snapshot_deltas(
    conn,
    district_id: UUID,
    ordered_pids: list[UUID],
    minx: float,
    miny: float,
    maxx: float,
    maxy: float,
) -> UUID | None:
    """Add T2 snapshots (expansion / unchanged / missing) + one new-construction footprint. Returns new property id if created."""
    if not ordered_pids:
        return None
    for idx, pid in enumerate(ordered_pids):
        wkt_row = conn.execute(
            text("SELECT ST_AsText(geom) FROM property_snapshot WHERE district_id=:d AND property_id=:p AND label='T1'"),
            {"d": district_id, "p": pid},
        ).scalar_one()
        if idx < 5:
            g = shp_from_wkt(wkt_row)
            wkt2 = shp_to_wkt(_t2_expansion_osm(g, outward_m=2.0))
        elif len(ordered_pids) > 10 and idx == 10:
            continue
        else:
            wkt2 = wkt_row
        conn.execute(
            text(
                """
                INSERT INTO property_snapshot (district_id, property_id, label, geom)
                VALUES (:district_id, :pid, 'T2', ST_SetSRID(ST_GeomFromText(:wkt, 4326), 4326))
                """
            ),
            {"district_id": district_id, "pid": pid, "wkt": wkt2},
        )

    cx0 = minx + (maxx - minx) * 0.55
    cy0 = miny + (maxy - miny) * 0.62
    cx1 = cx0 + (maxx - minx) * 0.06
    cy1 = cy0 + (maxy - miny) * 0.05
    new_wkt = f"POLYGON(({cx0} {cy0},{cx1} {cy0},{cx1} {cy1},{cx0} {cy1},{cx0} {cy0}))"
    new_row = conn.execute(
        text(
            """
            INSERT INTO property_record (
              district_id, ulb_boundary_id, geom, land_use_type,
              built_up_area_sqm, confidence_score, verification_status, baseline_image_id
            )
            VALUES (
              :district_id, :ulb_id,
              ST_SetSRID(ST_GeomFromText(:wkt, 4326), 4326),
              'built_residential',
              ST_Area(ST_Transform(ST_SetSRID(ST_GeomFromText(:wkt, 4326), 4326), 32644)),
              0.6,
              'needs_review',
              (SELECT id FROM imagery_catalogue WHERE district_id=:district_id ORDER BY acquisition_date DESC LIMIT 1)
            )
            RETURNING property_id
            """
        ),
        {"district_id": district_id, "ulb_id": None, "wkt": new_wkt},
    ).one()
    new_property_id: UUID = new_row[0]
    conn.execute(
        text(
            """
            INSERT INTO property_snapshot (district_id, property_id, label, geom)
            VALUES (:district_id, :pid, 'T2', ST_SetSRID(ST_GeomFromText(:wkt, 4326), 4326))
            """
        ),
        {"district_id": district_id, "pid": new_property_id, "wkt": new_wkt},
    )
    return new_property_id


def seed_synthetic_grid(
    conn,
    district_id: UUID,
    ulb_id: UUID,
    baseline_id: UUID,
    minx: float,
    miny: float,
    maxx: float,
    maxy: float,
) -> UUID:
    # Finer grid + smaller footprints so Reviews maps read as parcel-scale, not district-scale.
    cols, rows, max_properties = 10, 5, 30
    dx = (maxx - minx) / cols
    dy = (maxy - miny) / rows
    n_inserted = 0
    for r in range(rows):
        for c in range(cols):
            if n_inserted >= max_properties:
                break
            cx0 = minx + c * dx
            cy0 = miny + r * dy
            cx1 = cx0 + dx * 0.52
            cy1 = cy0 + dy * 0.52
            wkt = f"POLYGON(({cx0} {cy0},{cx1} {cy0},{cx1} {cy1},{cx0} {cy1},{cx0} {cy0}))"
            pid_row = conn.execute(
                text(
                    """
                    INSERT INTO property_record (
                      district_id, ulb_boundary_id, geom, land_use_type,
                      built_up_area_sqm, confidence_score, verification_status, baseline_image_id
                    )
                    VALUES (
                      :district_id, :ulb_id,
                      ST_SetSRID(ST_GeomFromText(:wkt, 4326), 4326),
                      'built_residential',
                      ST_Area(ST_Transform(ST_SetSRID(ST_GeomFromText(:wkt, 4326), 4326), 32644)),
                      0.85,
                      'auto_verified',
                      :baseline_id
                    )
                    RETURNING property_id
                    """
                ),
                {
                    "district_id": district_id,
                    "ulb_id": ulb_id,
                    "wkt": wkt,
                    "baseline_id": baseline_id,
                },
            ).one()
            pid: UUID = pid_row[0]
            conn.execute(
                text(
                    """
                    INSERT INTO property_snapshot (district_id, property_id, label, geom)
                    VALUES (:district_id, :pid, 'T1', ST_SetSRID(ST_GeomFromText(:wkt, 4326), 4326))
                    """
                ),
                {"district_id": district_id, "pid": pid, "wkt": wkt},
            )
            idx = n_inserted
            if idx < 5:
                cx1b = cx1 + dx * 0.06
                cy1b = cy1 + dy * 0.06
                wkt2 = f"POLYGON(({cx0} {cy0},{cx1b} {cy0},{cx1b} {cy1b},{cx0} {cy1b},{cx0} {cy0}))"
            elif idx == 10:
                wkt2 = None
            else:
                wkt2 = wkt
            if wkt2 is not None:
                conn.execute(
                    text(
                        """
                        INSERT INTO property_snapshot (district_id, property_id, label, geom)
                        VALUES (:district_id, :pid, 'T2', ST_SetSRID(ST_GeomFromText(:wkt, 4326), 4326))
                        """
                    ),
                    {"district_id": district_id, "pid": pid, "wkt": wkt2},
                )
            n_inserted += 1
        if n_inserted >= max_properties:
            break
    cx0 = minx + dx * 4.2
    cy0 = miny + dy * 2.1
    cx1 = cx0 + dx * 0.42
    cy1 = cy0 + dy * 0.38
    new_wkt = f"POLYGON(({cx0} {cy0},{cx1} {cy0},{cx1} {cy1},{cx0} {cy1},{cx0} {cy0}))"
    new_row = conn.execute(
        text(
            """
            INSERT INTO property_record (
              district_id, ulb_boundary_id, geom, land_use_type,
              built_up_area_sqm, confidence_score, verification_status, baseline_image_id
            )
            VALUES (
              :district_id, :ulb_id,
              ST_SetSRID(ST_GeomFromText(:wkt, 4326), 4326),
              'built_residential',
              ST_Area(ST_Transform(ST_SetSRID(ST_GeomFromText(:wkt, 4326), 4326), 32644)),
              0.6,
              'needs_review',
              :baseline_id
            )
            RETURNING property_id
            """
        ),
        {
            "district_id": district_id,
            "ulb_id": ulb_id,
            "wkt": new_wkt,
            "baseline_id": baseline_id,
        },
    ).one()
    return new_row[0]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=repo_root() / "config" / "districts.example.yaml")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="TRUNCATE district CASCADE before loading (required to avoid duplicate rows).",
    )
    parser.add_argument(
        "--geofabrik-zip",
        type=Path,
        default=None,
        help="Path to Geofabrik Andhra Pradesh *-latest-free.shp.zip (buildings + optional GIS layers).",
    )
    parser.add_argument("--max-buildings", type=int, default=2000, help="Max building footprints per district bbox.")
    parser.add_argument(
        "--max-gis-per-layer",
        type=int,
        default=2500,
        help="Max features per OSM GIS layer (water/landuse/natural) after clip.",
    )
    args = parser.parse_args()

    if not args.reset:
        print("Refusing to run without --reset (prevents duplicate rows).", file=sys.stderr)
        print("Run:  .venv/bin/python scripts/seed_demo.py --reset --config ...", file=sys.stderr)
        return 1

    url = os.environ.get("DATABASE_URL")
    if not url:
        print("DATABASE_URL is required", file=sys.stderr)
        return 1

    repo = repo_root()
    cfg = load_config(args.config)
    defaults = cfg.get("defaults") or {}
    state_code = defaults.get("state_code", "AP")
    districts = cfg.get("districts") or []

    osm_layers_cache: dict[str, gpd.GeoDataFrame] | None = None
    if args.geofabrik_zip:
        zp = args.geofabrik_zip if args.geofabrik_zip.is_absolute() else repo / args.geofabrik_zip
        if not zp.is_file():
            print(f"--geofabrik-zip not found: {zp}", file=sys.stderr)
            print("Download with:  .venv/bin/python scripts/download_geofabrik_ap.py", file=sys.stderr)
            return 1
        print(f"Loading OSM layers from {zp} …", file=sys.stderr)
        osm_layers_cache = load_osm_layers(zp)
        if "buildings" not in osm_layers_cache or osm_layers_cache["buildings"].empty:
            print("No buildings layer found inside zip (expected a *buildings*.shp member).", file=sys.stderr)
            return 1

    engine = create_engine(url, future=True)
    summary: list[dict[str, Any]] = []

    with engine.begin() as conn:
        conn.execute(text("TRUNCATE TABLE district CASCADE"))
        print("Seeding districts…", file=sys.stderr)

        for d in districts:
            code = d["district_code"]
            name = d["district_name"]
            bbox = d["bbox"]
            ulb_name = d.get("ulb_clip_name") or f"Demo clip — {name}"
            minx, miny, maxx, maxy = bbox

            row = conn.execute(
                text(
                    """
                    INSERT INTO district (state_code, district_code, district_name, boundary_geom)
                    VALUES (
                      :state_code,
                      :district_code,
                      :district_name,
                      ST_Multi(ST_SetSRID(ST_MakeEnvelope(:minx, :miny, :maxx, :maxy), 4326))
                    )
                    RETURNING id
                    """
                ),
                {
                    "state_code": state_code,
                    "district_code": code,
                    "district_name": name,
                    "minx": minx,
                    "miny": miny,
                    "maxx": maxx,
                    "maxy": maxy,
                },
            ).one()
            district_id: UUID = row[0]

            ulb = conn.execute(
                text(
                    """
                    INSERT INTO ulb_boundary (district_id, name, geom)
                    VALUES (
                      :district_id,
                      :name,
                      ST_Multi(ST_SetSRID(ST_MakeEnvelope(:minx, :miny, :maxx, :maxy), 4326))
                    )
                    RETURNING id
                    """
                ),
                {
                    "district_id": district_id,
                    "name": ulb_name,
                    "minx": minx,
                    "miny": miny,
                    "maxx": maxx,
                    "maxy": maxy,
                },
            ).one()
            ulb_id: UUID = ulb[0]

            baseline_id = insert_imagery_pair(conn, district_id, code, minx, miny, maxx, maxy, repo)
            insert_master_plan_zone(conn, district_id, minx, miny, maxx, maxy)

            new_property_id: UUID | None = None
            gis_counts: dict[str, int] = {}
            building_count = 0

            if osm_layers_cache is not None:
                gis_counts = insert_osm_gis_layers(
                    conn,
                    district_id,
                    osm_layers_cache,
                    minx,
                    miny,
                    maxx,
                    maxy,
                    args.max_gis_per_layer,
                )
                ordered = insert_osm_buildings(
                    conn,
                    district_id,
                    ulb_id,
                    baseline_id,
                    osm_layers_cache["buildings"],
                    minx,
                    miny,
                    maxx,
                    maxy,
                    args.max_buildings,
                )
                building_count = len(ordered)
                new_property_id = apply_synthetic_snapshot_deltas(conn, district_id, ordered, minx, miny, maxx, maxy)
            else:
                new_property_id = seed_synthetic_grid(
                    conn, district_id, ulb_id, baseline_id, minx, miny, maxx, maxy
                )
                building_count = 30

            summary.append(
                {
                    "district_code": code,
                    "district_id": str(district_id),
                    "ulb_boundary_id": str(ulb_id),
                    "new_property_id": str(new_property_id) if new_property_id else None,
                    "mode": "osm" if osm_layers_cache else "synthetic",
                    "buildings_seeded": building_count,
                    "gis_layer_counts": gis_counts,
                }
            )

    print(json.dumps({"seeded": summary}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
