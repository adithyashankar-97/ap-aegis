#!/usr/bin/env python3
"""Download Geofabrik India **southern zone** OSM shapefiles (free extract) into data/raw/geofabrik/.

The southern-zone extract includes Andhra Pradesh (and neighbouring states). Geofabrik does not
publish a working `andhra-pradesh-latest-free.shp.zip` URL anymore; use this zone zip and clip in seed.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import zipfile
from pathlib import Path
from urllib.request import Request, urlopen

DEFAULT_URL = (
    "https://download.geofabrik.de/asia/india/southern-zone-latest-free.shp.zip"
)

MIN_ZIP_BYTES = 1_000_000
USER_AGENT = "Mozilla/5.0 (compatible; ULB-AEGIS/0.1; +https://www.openstreetmap.org/copyright)"


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def download(url: str, dest: Path, chunk: int = 1 << 20) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    print(f"Downloading:\n  {url}\n→ {dest}", file=sys.stderr)
    req = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(req) as resp, tmp.open("wb") as out:
        h = hashlib.sha256()
        while True:
            buf = resp.read(chunk)
            if not buf:
                break
            out.write(buf)
            h.update(buf)
    size = tmp.stat().st_size
    if size < MIN_ZIP_BYTES:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(
            f"Download too small ({size} bytes) — likely an error page. Check the URL or try again later."
        )
    if not zipfile.is_zipfile(tmp):
        tmp.unlink(missing_ok=True)
        raise RuntimeError("Download is not a valid zip file.")
    tmp.replace(dest)
    print(f"Done. SHA256: {h.hexdigest()}  bytes={dest.stat().st_size}", file=sys.stderr)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--url",
        default=DEFAULT_URL,
        help="Geofabrik shapefile zip URL (default: India southern-zone latest free).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Directory for the zip (default: <repo>/data/raw/geofabrik).",
    )
    args = parser.parse_args()
    root = repo_root()
    out_dir = args.output_dir or (root / "data" / "raw" / "geofabrik")
    filename = args.url.rstrip("/").split("/")[-1] or "download.zip"
    dest = out_dir / filename
    download(args.url, dest)
    print(str(dest))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
