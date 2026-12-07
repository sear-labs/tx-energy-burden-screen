"""Download and cache the public inputs. Downloads go to data/raw/external/
(gitignored) and are never modified."""
from __future__ import annotations

import zipfile
from pathlib import Path

import geopandas as gpd
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "data" / "raw" / "external"

LEAD_COLS = ["FIP", "AMI150", "TEN-YBL6", "TEN-BLD", "TEN-HFL", "UNITS", "HINCP*UNITS", "ELEP*UNITS",
             "GASP*UNITS", "FULP*UNITS", "TEN"]


def _download(url: str, dest: Path) -> Path:
    if dest.exists():
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with requests.get(url, stream=True, timeout=600, headers={"User-Agent": "Mozilla/5.0"}) as r:
        r.raise_for_status()
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    tmp.replace(dest)
    return dest


def lead_tracts(cfg: dict) -> pd.DataFrame:
    """LEAD 2022 AMI-bin rows for the configured counties' tracts."""
    fips = [f"48{c}" for c in cfg["counties"].values()]
    tag = "_".join(sorted(cfg["counties"].values()))
    out = CACHE / f"lead2022_ami_tracts_{tag}.parquet"
    if out.exists():
        return pd.read_parquet(out)
    z = zipfile.ZipFile(_download(cfg["lead"]["url"], CACHE / Path(cfg["lead"]["url"]).name))
    parts = []
    for ch in pd.read_csv(z.open(cfg["lead"]["member"]), usecols=LEAD_COLS, dtype={"FIP": str}, chunksize=500_000):
        parts.append(ch[ch.FIP.str[:5].isin(fips)])
    d = pd.concat(parts, ignore_index=True)
    d.to_parquet(out, index=False)
    return d


def lihtc_properties(cfg: dict) -> pd.DataFrame:
    """HUD LIHTC properties in Texas with the configured fields only."""
    out = CACHE / "hud_lihtc_tx.parquet"
    if out.exists():
        return pd.read_parquet(out)
    url, fields, rows, offset = cfg["lihtc"]["service"] + "/query", ",".join(cfg["lihtc"]["fields"]), [], 0
    while True:
        r = requests.get(url, params={"where": "PROJ_ST='TX'", "outFields": fields, "f": "json",
                                      "resultOffset": offset, "resultRecordCount": 1000}, timeout=120)
        r.raise_for_status()
        js = r.json()
        if "error" in js:
            raise RuntimeError(js["error"])
        feats = [f["attributes"] for f in js.get("features", [])]
        rows += feats
        if not js.get("exceededTransferLimit") and len(feats) < 1000:
            break
        offset += len(feats)
    d = pd.DataFrame(rows)
    d.to_parquet(out, index=False)
    return d


def tract_shapes(cfg: dict) -> gpd.GeoDataFrame:
    """2020-geography census tracts for the configured counties."""
    path = _download(cfg["tracts"]["url"], CACHE / Path(cfg["tracts"]["url"]).name)
    g = gpd.read_file(f"zip://{path}")
    return g[g.COUNTYFP.isin(cfg["counties"].values())][["GEOID", "COUNTYFP", "geometry"]].reset_index(drop=True)
