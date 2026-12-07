"""Tract values apportioned to other areas (neighbourhoods) by 2020 census
blocks weighted by housing units. Additive columns are split; burden is
recomputed as summed spending over summed income. Areas may overlap; each
is computed on its own."""
from __future__ import annotations

import geopandas as gpd
import pandas as pd

ADDITIVE = ["households", "income_total", "energy_cost_total", "low_income_households", "low_income_income_total",
            "low_income_energy_cost_total", "low_income_high_burden_households", "payoff_weatherization_total",
            "payoff_heat_pump_total"]
# Per-household rates averaged by housing units rather than split (transportation share of income)
MEAN = ["transport_share_moderate_income_family", "transport_share_single_parent",
        "transport_cost_moderate_income_family", "transport_cost_single_parent"]


def apportion(areas: gpd.GeoDataFrame, blocks: gpd.GeoDataFrame, tracts: pd.DataFrame,
              single_tract_share: float = 0.95) -> pd.DataFrame:
    """One row per area: apportioned totals, burden and per-household payoff,
    and `single_tract` (the GEOID) where one tract holds single_tract_share of
    the area's housing units, so its numbers are really that tract's."""
    b = blocks.to_crs(areas.crs).copy()
    b["share"] = b.HOUSING20 / b.groupby("tract").HOUSING20.transform("sum")
    j = gpd.sjoin(b[["tract", "HOUSING20", "share", "geometry"]], areas[["area_id", "geometry"]],
                  predicate="within", how="inner")
    mean = [c for c in MEAN if c in tracts.columns]
    j = j.merge(tracts[["tract"] + ADDITIVE + mean], on="tract", how="inner")
    for c in ADDITIVE:
        j[c] = j[c] * j.share
    s = j.groupby("area_id")[ADDITIVE + ["HOUSING20"]].sum()
    for c in mean:
        ok = j[c].notna()
        s[c] = (j.loc[ok, c] * j.loc[ok, "HOUSING20"]).groupby(j.loc[ok, "area_id"]).sum() /             j.loc[ok, "HOUSING20"].groupby(j.loc[ok, "area_id"]).sum()
    top = j.groupby(["area_id", "tract"]).HOUSING20.sum().reset_index().sort_values("HOUSING20", ascending=False)
    top = top.groupby("area_id").first()
    s["tracts"] = j.groupby("area_id").tract.nunique()
    s["main_tract"] = top.tract
    s["main_tract_share"] = top.HOUSING20 / s.HOUSING20
    s["single_tract"] = s.main_tract.where(s.main_tract_share >= single_tract_share)
    s["burden_all"] = s.energy_cost_total / s.income_total
    s["burden_low_income"] = s.low_income_energy_cost_total / s.low_income_income_total
    s["payoff_weatherization_per_low_income_household"] = s.payoff_weatherization_total / s.low_income_households
    s["payoff_heat_pump_per_low_income_household"] = s.payoff_heat_pump_total / s.low_income_households
    if "transport_share_moderate_income_family" in s:
        s["home_plus_transport_low_income"] = s.burden_low_income + s.transport_share_moderate_income_family
    return s.rename(columns={"HOUSING20": "housing_units_2020"}).reset_index()
