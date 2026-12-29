"""Download once, record where every file came from.

`fetch` saves a URL (with query parameters) under data/raw/external/ the first
time it is asked for, and appends its name, full URL, date, SHA-256 and size to
data/raw/external/manifest.tsv. Later calls return the cached file. Error pages
are refused rather than cached: an HTML page where data was expected, and the
HTTP-200 `{"error": ...}` bodies ArcGIS services send. Ported from the Sand
Branch profile's common.py (2026-12-22).
"""
from __future__ import annotations

import hashlib
import time
from datetime import date
from pathlib import Path

import requests

CACHE = Path(__file__).resolve().parents[2] / "data" / "raw" / "external"
MANIFEST = CACHE / "manifest.tsv"
UA = "tx-energy-burden-screen (sear-labs research tool)"


def _record(name: str, url: str, digest: str, n: int) -> None:
    new = not MANIFEST.exists()
    with MANIFEST.open("a", encoding="utf-8") as f:
        if new:
            f.write("name\turl\tdate\tsha256\tbytes\n")
        f.write(f"{name}\t{url}\t{date.today().isoformat()}\t{digest}\t{n}\n")


def record(path: Path, url: str) -> None:
    """Add a manifest row for a file downloaded some other way, once."""
    name = path.relative_to(CACHE).as_posix()
    if MANIFEST.exists() and any(line.split("\t", 1)[0] == name for line in MANIFEST.read_text(encoding="utf-8").splitlines()):
        return
    h = hashlib.sha256(path.read_bytes()).hexdigest()
    _record(name, url, h, path.stat().st_size)


def fetch(url: str, name: str, params: dict | None = None, timeout: int = 300) -> Path:
    """`name` is the path under data/raw/external/, e.g. "fema/nri_tracts_48_000.json"."""
    dest = CACHE / name
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    for attempt in range(5):
        try:
            h, n = hashlib.sha256(), 0
            with requests.get(url, params=params, timeout=timeout, headers={"User-Agent": UA}, stream=True) as r:
                r.raise_for_status()
                ctype = r.headers.get("Content-Type", "")
                with part.open("wb") as f:
                    for chunk in r.iter_content(1 << 20):
                        f.write(chunk)
                        h.update(chunk)
                        n += len(chunk)
            break
        except requests.RequestException:
            if attempt == 4:
                raise
            time.sleep(10 * (attempt + 1))
    full = requests.Request("GET", url, params=params).prepare().url
    if "text/html" in ctype and not name.endswith((".html", ".htm")):
        part.unlink()
        raise RuntimeError(f"{full} returned HTML, not data")
    if name.endswith((".json", ".geojson")) and n < 5000:
        body = part.read_text(encoding="utf-8", errors="replace")
        if body.lstrip().startswith('{"error"'):
            part.unlink()
            raise RuntimeError(f"{full} returned an error: {body[:300]}")
    part.replace(dest)
    _record(name, full, h.hexdigest(), n)
    return dest
