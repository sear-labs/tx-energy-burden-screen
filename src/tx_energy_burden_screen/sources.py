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
    """LEAD 2022 AMI-bin rows for every tract in the state."""
    out = CACHE / f"lead2022_ami_tracts_{cfg['state_fips']}.parquet"
    if out.exists():
        return pd.read_parquet(out)
    z = zipfile.ZipFile(_download(cfg["lead"]["url"], CACHE / Path(cfg["lead"]["url"]).name))
    parts = [ch for ch in pd.read_csv(z.open(cfg["lead"]["member"]), usecols=LEAD_COLS, dtype={"FIP": str},
                                      chunksize=500_000)]
    d = pd.concat(parts, ignore_index=True)
    d = d[d.FIP.str[:2] == cfg["state_fips"]]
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
    """2020-geography census tracts for the state, with county names."""
    path = _download(cfg["tracts"]["url"], CACHE / Path(cfg["tracts"]["url"]).name)
    g = gpd.read_file(f"zip://{path}")
    g["county"] = g.NAMELSADCO.str.replace(" County", "", regex=False)
    return g[["GEOID", "COUNTYFP", "county", "geometry"]].reset_index(drop=True)


def census_zip(url: str) -> Path:
    return _download(url, CACHE / "census" / Path(url).name)


def blocks(cfg: dict) -> gpd.GeoDataFrame:
    """2020 census blocks (GEOID20, HOUSING20) in the configured counties, as points."""
    out = CACHE / "census" / "blocks_dfw.parquet"
    if out.exists():
        return gpd.read_parquet(out)
    path = census_zip(cfg["blocks"]["url"])
    b = gpd.read_file(f"zip://{path}", columns=["GEOID20", "COUNTYFP20", "HOUSING20", "INTPTLAT20", "INTPTLON20"],
                      ignore_geometry=True)
    b = b[b.COUNTYFP20.isin(cfg["blocks"]["counties"]) & (b.HOUSING20 > 0)]
    g = gpd.GeoDataFrame(b[["GEOID20", "HOUSING20"]], crs=4326,
                         geometry=gpd.points_from_xy(b.INTPTLON20.astype(float), b.INTPTLAT20.astype(float)))
    g["tract"] = g.GEOID20.str[:11]
    g.to_parquet(out)
    return g


def neighborhoods(cfg: dict) -> gpd.GeoDataFrame:
    """Public neighbourhood-association boundaries, name and type columns only."""
    parts = []
    for city, s in cfg["neighborhoods"].items():
        out = CACHE / "neighborhoods" / f"{city}.geojson"
        if not out.exists():
            r = requests.get(s["url"] + "/query", params={"where": "1=1", "outFields": f"{s['name']},{s['type']}",
                                                          "outSR": 4326, "f": "geojson"}, timeout=180)
            r.raise_for_status()
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(r.text, encoding="utf-8")
        g = gpd.read_file(out)
        g = g.rename(columns={s["name"]: "name", s["type"]: "type"})[["name", "type", "geometry"]]
        parts.append(g.assign(city=city.replace("_", " ").title(), credit=s["credit"]))
    g = pd.concat(parts, ignore_index=True)
    g["name"] = g["name"].astype(str).str.strip()     # as the city spells it (acronyms intact)
    return gpd.GeoDataFrame(g, crs=4326)
