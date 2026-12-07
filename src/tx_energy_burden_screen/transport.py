"""Household transportation cost by tract: a separate layer beside home energy
burden, plus a labelled "home + transportation" view (Jones, 2026-12-07: home
burden stays the headline).

Source: HUD/DOT Location Affordability Index v3 (Jones, 2026-12-07; chosen over
CNT's H+T Index, whose licence bars redistribution). LAI v3 models
transportation cost (car ownership, driving, transit) for fixed household
profiles, so differences between tracts are the effect of place, not of who
lives there. Its inputs are 2012-2016 ACS on 2010 tracts; every output says so.

2010 tracts are carried to 2020 tracts through the Census 2010-2020 block
relationship file: each piece of a 2020 block takes the block's 2020 housing
units in proportion to its land area, and a 2020 tract's value is the
housing-unit-weighted mean of the 2010 tracts its pieces fall in.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def tract_weights(rel: pd.DataFrame, housing: pd.DataFrame) -> pd.DataFrame:
    """(tract_2020, tract_2010, housing_units): 2020 housing units in each
    2020-tract x 2010-tract overlap. Blocks with no land are split evenly
    among their pieces."""
    r = rel.merge(housing, on="GEOID20", how="inner")
    r = r[r.HOUSING20 > 0].copy()
    n = r.groupby("GEOID20").GEOID20.transform("size")
    frac = np.where(r.land_2020 > 0, r.land_int / r.land_2020.where(r.land_2020 > 0, 1), 1 / n)
    r["housing_units"] = r.HOUSING20 * frac
    r["tract_2020"] = r.GEOID20.str[:11]
    return r.groupby(["tract_2020", "tract_2010"], as_index=False).housing_units.sum()


def to_2020(values: pd.DataFrame, weights: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    """Housing-unit-weighted means of `cols` (indexed by 2010 GEOID in
    `values.GEOID`) for each 2020 tract, with `transport_coverage`: the share
    of the tract's housing units whose 2010 tract has a value."""
    w = weights.merge(values[["GEOID"] + cols], left_on="tract_2010", right_on="GEOID", how="left")
    total = w.groupby("tract_2020").housing_units.sum()
    out = {}
    for c in cols:
        ok = w[c].notna()
        num = (w.loc[ok, c] * w.loc[ok, "housing_units"]).groupby(w.loc[ok, "tract_2020"]).sum()
        den = w.loc[ok, "housing_units"].groupby(w.loc[ok, "tract_2020"]).sum()
        out[c] = num / den
    d = pd.DataFrame(out)
    has = w[w[cols[0]].notna()].groupby("tract_2020").housing_units.sum()
    d["transport_coverage"] = (has / total).reindex(d.index)
    return d.rename_axis("tract").reset_index()


def transport_table(lai: pd.DataFrame, weights: pd.DataFrame, profiles: dict[str, str]) -> pd.DataFrame:
    """Per 2020 tract, for each profile: transportation share of income
    (fraction) and cost ($/yr, LAI v3 dollars), plus autos per household."""
    cols, rename = [], {"autos_per_hh": "autos_per_household_2012_2016"}
    for name, h in profiles.items():
        cols += [f"{h}_t", f"{h}_t_cost"]
        rename[f"{h}_t"] = f"transport_share_{name}"
        rename[f"{h}_t_cost"] = f"transport_cost_{name}"
    cols.append("autos_per_hh")      # last: coverage is judged on the first profile's share
    d = to_2020(lai, weights, cols).rename(columns=rename)
    for name in profiles:
        d[f"transport_share_{name}"] = d[f"transport_share_{name}"] / 100.0     # LAI gives percent
    return d
