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
    with requests.get(url, stream=True, timeout=600) as r:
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


def _xlsx_rows(data: bytes, sheet: str):
    """Rows of one worksheet as tuples. HUD's LIHTCPUB.xlsx spells a sheet
    property `synchVertical`, which openpyxl rejects; the attribute is renamed
    in memory (the downloaded file is not modified)."""
    import io

    import openpyxl
    src, buf = zipfile.ZipFile(io.BytesIO(data)), io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as dst:
        for name in src.namelist():
            b = src.read(name)
            if name.startswith("xl/worksheets/"):
                b = b.replace(b"synchVertical", b"syncVertical").replace(b"synchHorizontal", b"syncHorizontal")
            dst.writestr(name, b)
    buf.seek(0)
    return openpyxl.load_workbook(buf, read_only=True)[sheet].iter_rows(values_only=True)


def lihtc_properties(cfg: dict) -> pd.DataFrame:
    """HUD LIHTC database properties in Texas, the configured fields only
    (renamed to upper case; latitude/longitude become LAT/LON).

    huduser.gov does not serve LIHTCPUB.ZIP to scripts, so it is downloaded
    by hand from cfg["lihtc"]["page"] to cfg["lihtc"]["zip"]."""
    c = cfg["lihtc"]
    out = CACHE / f"hud_lihtcpub_{c['database_year']}_tx.parquet"
    if out.exists():
        return pd.read_parquet(out)
    path = ROOT / c["zip"]
    if not path.exists():
        raise FileNotFoundError(f"{path}: download LIHTCPUB.ZIP by hand from {c['page']}")
    rows = _xlsx_rows(zipfile.ZipFile(path).read(c["member"]), c["sheet"])
    header = [str(h).strip().lower() for h in next(rows)]
    want = {f.lower(): f for f in c["fields"] if f not in ("LAT", "LON")}
    want.update({"latitude": "LAT", "longitude": "LON", "proj_st": "PROJ_ST"})
    idx = [(header.index(k), v) for k, v in want.items()]        # KeyError-like ValueError if HUD renames a field
    st = header.index("proj_st")
    d = pd.DataFrame([{v: r[i] for i, v in idx} for r in rows if r[st] == cfg["state_abbr"]])
    for col in ("N_UNITS", "LI_UNITS", "YR_PIS", "YR_ALLOC", "NON_PROF", "QCT", "DDA", "TRGT_POP", "TRGT_FAM",
                "TRGT_ELD", "NONPROG", "LAT", "LON"):
        if col in d:
            d[col] = pd.to_numeric(d[col], errors="coerce")
    d["PROJ_ZIP"] = d.PROJ_ZIP.astype("string").str.zfill(5)
    d = d.drop(columns="PROJ_ST")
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


def block_housing(cfg: dict) -> pd.DataFrame:
    """2020 housing units for every block in the state (GEOID20, HOUSING20), no geometry."""
    out = CACHE / "census" / f"block_housing_{cfg['state_fips']}.parquet"
    if out.exists():
        return pd.read_parquet(out)
    b = gpd.read_file(f"zip://{census_zip(cfg['blocks']['url'])}", columns=["GEOID20", "HOUSING20"],
                      ignore_geometry=True)
    b = pd.DataFrame(b)
    b.to_parquet(out, index=False)
    return b


def block_relationship(cfg: dict) -> pd.DataFrame:
    """Census 2010-2020 tabulation block relationship file for the state: one row
    per piece where a 2010 block and a 2020 block overlap, with land areas."""
    out = CACHE / "census" / f"block_rel_2010_2020_{cfg['state_fips']}.parquet"
    if out.exists():
        return pd.read_parquet(out)
    z = zipfile.ZipFile(census_zip(cfg["transport"]["crosswalk"]))
    cols = ["STATE_2010", "COUNTY_2010", "TRACT_2010", "STATE_2020", "COUNTY_2020", "TRACT_2020", "BLK_2020",
            "AREALAND_2020", "AREALAND_INT"]
    d = pd.read_csv(z.open(z.namelist()[0]), sep="|", usecols=cols, dtype=str, encoding="utf-8-sig")
    d = d[d.STATE_2020 == cfg["state_fips"]]
    d["tract_2010"] = d.STATE_2010 + d.COUNTY_2010 + d.TRACT_2010
    d["GEOID20"] = d.STATE_2020 + d.COUNTY_2020 + d.TRACT_2020 + d.BLK_2020
    d["land_2020"] = d.AREALAND_2020.astype(float)
    d["land_int"] = d.AREALAND_INT.astype(float)
    d = d[["tract_2010", "GEOID20", "land_2020", "land_int"]]
    d.to_parquet(out, index=False)
    return d


def lai_tracts(cfg: dict) -> pd.DataFrame:
    """HUD/DOT Location Affordability Index v3 (2012-2016 ACS, 2010 tracts) for
    the state: the configured tract fields and, for each configured household
    profile, its transportation cost ($/yr) and share of income (%)."""
    out = CACHE / f"lai_v3_tracts_{cfg['state_fips']}.parquet"
    if out.exists():
        return pd.read_parquet(out)
    s = cfg["transport"]
    fields = ["GEOID"] + s["fields"] + [f"{h}_{v}" for h in s["profiles"].values() for v in ("t_cost", "t")]
    rows, offset = [], 0
    while True:
        r = requests.get(s["service"] + "/query", params={
            "where": f"STATE='{cfg['state_fips']}'", "outFields": ",".join(fields), "returnGeometry": "false",
            "f": "json", "resultOffset": offset, "resultRecordCount": 2000, "orderByFields": "OBJECTID"},
            timeout=180)
        r.raise_for_status()
        js = r.json()
        if "error" in js:
            raise RuntimeError(js["error"])
        feats = [f["attributes"] for f in js.get("features", [])]
        rows += feats
        if not feats or (not js.get("exceededTransferLimit") and len(feats) < 2000):
            break
        offset += len(feats)
    d = pd.DataFrame(rows).drop_duplicates("GEOID")
    d.to_parquet(out, index=False)
    return d
