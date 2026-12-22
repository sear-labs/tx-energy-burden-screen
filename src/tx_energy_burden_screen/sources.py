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


# --- appraisal-district apartments (local files, never committed) -------------
# Only these roll columns are read: no owner name, mailing address or agent ever
# leaves the zip. Parcel polygons: TAXPIN only.
TAD_ROLL_COLUMNS = ["RP", "Account_Num", "State_Use_Code", "Property_Class", "Year_Built", "Living_Area",
                    "Gross_Building_Area", "GIS_Link"]


def tad_apartments(spec: dict) -> gpd.GeoDataFrame:
    """Tarrant Appraisal District multifamily properties as points (parcel
    representative points), one row per parcel: kind "complex" (state use BC,
    apartment complexes) or "small" (B: duplex to fourplex), year built (the
    oldest account on the parcel) and building area. Accounts sharing a parcel
    (condominium units) are merged on TAXPIN first."""
    import pyogrio

    with zipfile.ZipFile(ROOT / spec["roll"]) as z:
        (name,) = [n for n in z.namelist() if n.lower().endswith(".txt")]
        with z.open(name) as fh:
            r = pd.read_csv(fh, sep="|", usecols=TAD_ROLL_COLUMNS, dtype=str, encoding="latin-1",
                            keep_default_na=False)
    r = r.apply(lambda c: c.str.strip())
    r = r[r.RP.isin(["R", "C"]) & r.State_Use_Code.isin(["B", "BC"])].drop_duplicates("Account_Num")
    for c in ["Year_Built", "Living_Area", "Gross_Building_Area"]:
        r[c] = pd.to_numeric(r[c].replace("", None), errors="coerce")
    r["sqft"] = r.Gross_Building_Area.where(r.Gross_Building_Area > 0, r.Living_Area)
    r["year_built"] = r.Year_Built.where(r.Year_Built > 1800)
    p = r.groupby("GIS_Link").agg(kind=("State_Use_Code", lambda s: "complex" if (s == "BC").any() else "small"),
                                  year_built=("year_built", "min"), building_sqft=("sqft", "sum"),
                                  accounts=("Account_Num", "size")).reset_index()
    with zipfile.ZipFile(ROOT / spec["parcels"]) as z:
        (shp,) = [n for n in z.namelist() if n.lower().endswith(".shp")]
    g = pyogrio.read_dataframe(f"/vsizip/{(ROOT / spec['parcels']).as_posix()}/{shp}", columns=["TAXPIN"])
    g["TAXPIN"] = g.TAXPIN.fillna("").str.strip()
    g = g[g.TAXPIN.isin(set(p.GIS_Link))]
    g = g.dissolve("TAXPIN").reset_index()
    g["geometry"] = g.representative_point()
    out = gpd.GeoDataFrame(p.merge(g, left_on="GIS_Link", right_on="TAXPIN"), geometry="geometry", crs=g.crs)
    out.attrs["unmatched"] = int(len(p) - len(out))
    return out.drop(columns=["GIS_Link"]).to_crs(4326)


def blockgroup_shapes(cfg: dict) -> gpd.GeoDataFrame:
    """2020 block groups in the configured counties, dissolved from the 2020
    TIGER blocks already used for apportioning (no separate download)."""
    out = CACHE / "census" / "blockgroups_dfw.parquet"
    if out.exists():
        return gpd.read_parquet(out)
    import pyogrio
    path = census_zip(cfg["blocks"]["url"])
    b = pyogrio.read_dataframe(f"/vsizip/{path.as_posix()}", columns=["GEOID20", "COUNTYFP20", "ALAND20"])
    b = b[b.COUNTYFP20.isin(cfg["blocks"]["counties"])]      # an OGR where clause on this zip returned 0 rows
    b["block_group"] = b.GEOID20.str[:12]
    g = b.dissolve("block_group", aggfunc={"ALAND20": "sum"}).reset_index()
    g = g.rename(columns={"ALAND20": "land_m2"})[["block_group", "land_m2", "geometry"]]
    g.to_parquet(out)
    return g


def _points_for(keys: pd.DataFrame, key: str, shp: Path, inner: str, field: str) -> gpd.GeoDataFrame:
    """Representative points of the parcels whose `field` is in keys[key]
    (one point per key; split polygons dissolved), in EPSG:4326."""
    import pyogrio
    g = pyogrio.read_dataframe(f"/vsizip/{shp.as_posix()}/{inner}", columns=[field])
    g[field] = g[field].astype(str).str.strip()
    g = g[g[field].isin(set(keys[key]))].dissolve(field).reset_index()
    g["geometry"] = g.representative_point()
    out = gpd.GeoDataFrame(keys.merge(g, left_on=key, right_on=field), geometry="geometry", crs=g.crs)
    out.attrs["unmatched"] = int(len(keys) - len(out))
    return out.to_crs(4326)


DCAD_ACCOUNT_COLUMNS = ["ACCOUNT_NUM", "GIS_PARCEL_ID", "SPTD_CODE"]
DCAD_COM_COLUMNS = ["ACCOUNT_NUM", "YEAR_BUILT", "GROSS_BLDG_AREA", "NUM_UNITS"]


def dcad_apartments(spec: dict) -> gpd.GeoDataFrame:
    """Dallas Central Appraisal District multifamily parcels: SPTD B11
    (apartments, "complex") and B12 (duplex to fourplex, "small"). Units, year
    built and building area of complexes from COM_DETAIL (summed over an
    account's buildings; oldest year). Owner files (ACCOUNT_INFO, MULTI_OWNER,
    APPLIED_STD_EXEMPT) are never opened."""
    with zipfile.ZipFile(ROOT / spec["roll"]) as z:
        with z.open("ACCOUNT_APPRL_YEAR.CSV") as fh:
            a = pd.read_csv(fh, usecols=DCAD_ACCOUNT_COLUMNS, dtype=str)
        with z.open("COM_DETAIL.CSV") as fh:
            c = pd.read_csv(fh, usecols=DCAD_COM_COLUMNS, dtype={"ACCOUNT_NUM": str})
    a = a.apply(lambda s: s.str.strip())
    a = a[a.SPTD_CODE.isin(["B11", "B12"])].drop_duplicates("ACCOUNT_NUM")
    c = c[c.ACCOUNT_NUM.str.strip().isin(set(a.ACCOUNT_NUM))].assign(ACCOUNT_NUM=lambda d: d.ACCOUNT_NUM.str.strip())
    c["YEAR_BUILT"] = c.YEAR_BUILT.where(c.YEAR_BUILT > 1800)
    c = c.groupby("ACCOUNT_NUM").agg(year_built=("YEAR_BUILT", "min"), building_sqft=("GROSS_BLDG_AREA", "sum"),
                                     units=("NUM_UNITS", "sum")).reset_index()
    a = a.merge(c, on="ACCOUNT_NUM", how="left")
    p = a.groupby("GIS_PARCEL_ID").agg(kind=("SPTD_CODE", lambda s: "complex" if (s == "B11").any() else "small"),
                                       year_built=("year_built", "min"), building_sqft=("building_sqft", "sum"),
                                       units=("units", lambda u: u.sum(min_count=1)),
                                       accounts=("ACCOUNT_NUM", "size")).reset_index()
    return _points_for(p, "GIS_PARCEL_ID", ROOT / spec["parcels"], spec["parcels_member"], "Acct")


JCAD_NAL_COLUMNS = ["ACCOUNT", "GEO ACCOUNT NUM", "BUILDING PTD", "BLDG HEAT AREA", "YEAR_BUILT"]


def jcad_apartments(spec: dict) -> gpd.GeoDataFrame:
    """Johnson Central Appraisal District multifamily parcels: building state
    code B1 ("complex") and B2-B4 ("small"), from externalnal.tab read by named
    columns (its owner, mailing and agent columns are never loaded). No unit
    counts in this export."""
    with zipfile.ZipFile(ROOT / spec["roll"]) as z:
        with z.open("externalnal.tab") as fh:
            n = pd.read_csv(fh, sep="\t", usecols=JCAD_NAL_COLUMNS, dtype=str, encoding="latin-1")
    n = n.apply(lambda s: s.str.strip())
    n = n[n["BUILDING PTD"].fillna("").str.match(r"B[1-4]")].drop_duplicates("ACCOUNT")
    n["year_built"] = pd.to_numeric(n.YEAR_BUILT, errors="coerce").where(lambda y: y > 1800)
    n["sqft"] = pd.to_numeric(n["BLDG HEAT AREA"], errors="coerce")
    p = n.groupby("GEO ACCOUNT NUM").agg(
        kind=("BUILDING PTD", lambda s: "complex" if s.str.startswith("B1").any() else "small"),
        year_built=("year_built", "min"), building_sqft=("sqft", "sum"),
        accounts=("ACCOUNT", "size")).reset_index()
    return _points_for(p, "GEO ACCOUNT NUM", ROOT / spec["parcels"], spec["parcels_member"], "GIS")


def apartments(spec: dict) -> gpd.GeoDataFrame:
    return {"tad": tad_apartments, "dcad": dcad_apartments, "jcad": jcad_apartments}[spec["reader"]](spec)


SVI_THEMES = {"RPL_THEMES": "svi_overall", "RPL_THEME1": "svi_socioeconomic", "RPL_THEME2": "svi_household",
              "RPL_THEME3": "svi_minority_language", "RPL_THEME4": "svi_housing_transport"}


def svi_tracts(cfg: dict) -> pd.DataFrame:
    """CDC/ATSDR Social Vulnerability Index 2022, Texas tracts ranked within
    Texas: percentiles 0-1, higher is more vulnerable. -999 (no estimate) is
    NaN. A percentile rank of ACS 2018-2022, not a measured quantity."""
    from . import fetch
    path = fetch.fetch(cfg["svi"]["url"], cfg["svi"]["file"])
    d = pd.read_csv(path, dtype={"FIPS": str}, encoding="utf-8-sig", usecols=["FIPS", *SVI_THEMES])
    d = d.rename(columns={"FIPS": "tract", **SVI_THEMES})
    num = list(SVI_THEMES.values())
    d[num] = d[num].mask(d[num] < 0)
    return d


NRI_FIELDS = {"RISK_RATNG": "nri_risk_rating", "RISK_SCORE": "nri_risk_score",
              "HWAV_RISKR": "nri_heat_wave_rating", "HWAV_RISKS": "nri_heat_wave_score",
              "IFLD_RISKR": "nri_inland_flood_rating", "IFLD_RISKS": "nri_inland_flood_score",
              "RESL_RATNG": "nri_resilience_rating", "RESL_SCORE": "nri_resilience_score"}


def nri_tracts(cfg: dict) -> pd.DataFrame:
    """FEMA National Risk Index, Texas tracts: composite risk, heat wave and
    inland flooding (renamed from riverine, IFLD_*), and community resilience.
    Scores are national percentiles 0-100; ratings are FEMA's five words."""
    from . import arcgis, fetch
    out = CACHE / "fema" / f"nri_tracts_{cfg['state_fips']}.parquet"
    if out.exists():
        return pd.read_parquet(out)
    d = arcgis.query(cfg["nri"]["url"], fetch.fetch, f"fema/nri_tracts_{cfg['state_fips']}",
                     where=f"STCOFIPS LIKE '{cfg['state_fips']}%'",
                     out_fields=",".join(["TRACTFIPS", "NRI_VER", *NRI_FIELDS]), geometry=False, chunk=200)
    d = d.rename(columns={"TRACTFIPS": "tract", "NRI_VER": "nri_version", **NRI_FIELDS})
    d = d[["tract", "nri_version", *NRI_FIELDS.values()]]       # cached pages may carry more fields
    if d.tract.duplicated().any():
        raise RuntimeError("NRI returned a tract twice")
    d.to_parquet(out, index=False)
    return d


def flood_zones(cfg: dict, bbox4326: tuple[float, float, float, float]) -> gpd.GeoDataFrame:
    """FEMA NFHL 1% and 0.2% annual-chance zones intersecting a lon/lat box,
    classified (flood.classify). Geometry is generalised to about 1 m by the
    server to keep pages small."""
    from . import arcgis, fetch, flood
    out = CACHE / "fema" / "nfhl_zones_dfw.parquet"
    if out.exists():
        return gpd.read_parquet(out)
    z = arcgis.query(flood.NFHL_ZONES, fetch.fetch, "fema/nfhl_zones_dfw", where=flood.WHERE,
                     out_fields=flood.FIELDS, bbox4326=bbox4326, max_offset_deg=1e-5)
    z = flood.classify(z)
    z.to_parquet(out)
    return z


def block_polygons(cfg: dict) -> gpd.GeoDataFrame:
    """2020 census blocks with housing units, as polygons, in the configured
    counties (from the TIGER blocks already cached)."""
    out = CACHE / "census" / "block_polygons_dfw.parquet"
    if out.exists():
        return gpd.read_parquet(out)
    import pyogrio
    path = census_zip(cfg["blocks"]["url"])
    b = pyogrio.read_dataframe(f"/vsizip/{path.as_posix()}", columns=["GEOID20", "COUNTYFP20", "HOUSING20"])
    b = b[b.COUNTYFP20.isin(cfg["blocks"]["counties"]) & (b.HOUSING20 > 0)][["GEOID20", "HOUSING20", "geometry"]]
    b.to_parquet(out)
    return b

