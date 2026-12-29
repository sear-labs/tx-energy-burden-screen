"""Every feature of an ArcGIS REST layer (MapServer or FeatureServer) that
matches a where clause, optionally inside a lon/lat bounding box.

Pages by object ID rather than resultOffset, so it works on servers without
pagination support, and checks that every ID came back. Each page is saved
through `fetch`, so it is a file on disk with a manifest row. Ported from the
Sand Branch profile (2026-12-22); checks raise rather than assert.
"""
from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import geopandas as gpd
import pandas as pd

Fetch = Callable[..., Path]


def query(url: str, fetch: Fetch, name: str, where: str = "1=1", out_fields: str = "*",
          bbox4326: tuple[float, float, float, float] | None = None, geometry: bool = True,
          chunk: int = 400, max_offset_deg: float | None = None) -> pd.DataFrame:
    """`url` is the layer (…/MapServer/28); `name` the file stem for its pages
    (<name>_ids.json, <name>_000.geojson, …). Returns a GeoDataFrame in
    EPSG:4326 when `geometry`, otherwise a DataFrame of attributes."""
    q = {"where": where}
    if bbox4326 is not None:
        q |= {"geometry": ",".join(str(v) for v in bbox4326), "geometryType": "esriGeometryEnvelope",
              "inSR": "4326", "spatialRel": "esriSpatialRelIntersects"}
    ids = json.loads(fetch(f"{url}/query", f"{name}_ids.json",
                           {**q, "returnIdsOnly": "true", "f": "json"}).read_text(encoding="utf-8"))
    oid_field, oids = ids.get("objectIdFieldName"), sorted(ids.get("objectIds") or [])
    if not oids:
        return gpd.GeoDataFrame(geometry=[], crs=4326) if geometry else pd.DataFrame()
    if out_fields != "*" and oid_field not in out_fields.split(","):
        out_fields = f"{oid_field},{out_fields}"        # always asked for: the check below needs it
    parts = []
    for i in range(0, len(oids), chunk):
        p = {"objectIds": ",".join(map(str, oids[i:i + chunk])), "outFields": out_fields}
        if geometry:
            p |= {"outSR": "4326", "returnGeometry": "true", "f": "geojson"}
            if max_offset_deg:
                p["maxAllowableOffset"] = str(max_offset_deg)
            parts.append(gpd.read_file(fetch(f"{url}/query", f"{name}_{i // chunk:03d}.geojson", p)))
        else:
            p |= {"returnGeometry": "false", "f": "json"}
            body = json.loads(fetch(f"{url}/query", f"{name}_{i // chunk:03d}.json", p).read_text(encoding="utf-8"))
            parts.append(pd.DataFrame([f["attributes"] for f in body["features"]]))
    out = pd.concat(parts, ignore_index=True)
    out = gpd.GeoDataFrame(out, crs=4326) if geometry else out
    if oid_field not in out:
        raise RuntimeError(f"{name}: pages carry no {oid_field}, so completeness cannot be checked; "
                           "if they were saved before 2026-12-29, delete them and download again")
    missing, extra = set(oids) - set(out[oid_field]), len(out) - out[oid_field].nunique()
    if missing or extra:
        raise RuntimeError(f"{name}: {len(missing)} of {len(oids)} features missing, {extra} repeated")
    return out
