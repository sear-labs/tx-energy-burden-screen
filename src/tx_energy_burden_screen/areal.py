"""How much of each unit (e.g. a census block) lies inside a set of zones,
and housing-weighted roll-ups to larger areas.

A housing-weighted share assumes homes are spread evenly over a block: fine
for urban blocks, coarse for large rural ones. Ported from the Sand Branch
profile (2026-12-22); checks raise rather than assert, and a repeated unit
index is refused.
"""
from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd

ALBERS = 5070  # CONUS Albers equal area, metres


def polygons(gs: gpd.GeoSeries) -> gpd.GeoSeries:
    """Repair invalid polygons (e.g. self-intersections left by server-side
    simplification)."""
    bad = ~gs.is_valid
    if bad.any():
        gs = gs.copy()
        gs[bad] = gs[bad].make_valid().buffer(0)
    return gs


def share_in(units: gpd.GeoDataFrame, zones: gpd.GeoDataFrame) -> pd.DataFrame:
    """Per unit: area (m2), area inside the union of `zones` (m2), and the
    share. Units keep their index. Overlapping zones are not double counted."""
    if units.index.has_duplicates:
        raise ValueError("units index repeats; areas would be summed twice")
    g = polygons(units.to_crs(ALBERS).geometry)
    z = zones.to_crs(ALBERS).reset_index(drop=True)
    z = z.set_geometry(polygons(z.geometry))
    out = pd.DataFrame({"area_m2": g.area, "in_m2": 0.0}, index=units.index)
    if not z.empty:
        hit = gpd.sjoin(gpd.GeoDataFrame(geometry=g), z[["geometry"]], predicate="intersects")
        for idx, rows in hit.groupby(level=0):
            out.loc[idx, "in_m2"] = g.loc[idx].intersection(z.geometry.iloc[rows.index_right.values].union_all()).area
    out["share"] = np.where(out.area_m2 > 0, out.in_m2 / out.area_m2, np.nan)
    if not (out.in_m2 <= out.area_m2 * (1 + 1e-6) + 1).all():
        raise RuntimeError("zone area exceeds unit area")
    return out


def weighted_share(share: pd.Series, weight: pd.Series, group: pd.Series) -> pd.Series:
    """sum(weight x share) / sum(weight) by group: e.g. the share of a block
    group's homes in the floodplain from its blocks' shares and housing units."""
    w = weight.fillna(0)
    return (w * share.fillna(0)).groupby(group).sum() / w.groupby(group).sum().where(lambda s: s > 0)
