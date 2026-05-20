# Data layout

All large binaries stay **out of git**. Use the scripts in [`scripts/`](../scripts/) to populate `raw/` and small JSON manifests here.

## Directory conventions

| Path | Purpose |
|------|---------|
| `raw/geofabrik/` | **Southern zone** OSM shapefile zip from Geofabrik (`southern-zone-latest-free.shp.zip`). Covers Andhra Pradesh among other states; seed clips to each district bbox in YAML. |
| `raw/gadm/` | Optional GADM Level 2 polygons for India (district boundaries). |
| `raw/sentinel/` | Per-district STAC search JSON responses and downloaded COGs (optional). |
| `processed/` | Clipped GeoJSON or other derived artefacts produced by future seed pipelines. |

## Sources (Indian / AP context)

1. **OSM / Geofabrik — India southern zone (includes Andhra Pradesh)**  
   - Overview: https://download.geofabrik.de/asia/india/southern-zone.html  
   - Script: `.venv/bin/python scripts/download_geofabrik_ap.py` (defaults to `southern-zone-latest-free.shp.zip`).

2. **District boundaries (optional)**  
   - GADM India: https://gadm.org/download_country.html (license: GADM — review before redistribution).  
   - Or derive names from Geofabrik + manual bbox in `config/districts.example.yaml`.

3. **Sentinel-2 (STAC)**  
   - Default catalogue: [Earth Search (Element 84)](https://earth-search.aws.element84.com/v1) — collection `sentinel-2-l2a`.  
   - Script: `.venv/bin/python scripts/fetch_sentinel_scenes.py --config config/districts.example.yaml`  
   - Writes STAC item metadata to `data/raw/sentinel/<district_code>/` (does not bulk-download COGs unless you pass `--download-cogs`).

## District blocks

Each logical **district block** in the MVP has:

- A row in `district` + `ulb_boundary` (study clip from YAML bbox).
- Rows in `imagery_catalogue` from **STAC manifests** in `raw/sentinel/<district_code>/stac_pair.json` when present, else placeholders.
- **PostGIS seeding** is done by [`scripts/seed_demo.py`](../scripts/seed_demo.py): either a synthetic grid or **real OSM** footprints + water/landuse/natural layers clipped from the Geofabrik zip (`--geofabrik-zip`).
