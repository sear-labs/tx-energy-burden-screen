"""Tract-level energy burden, housing mix and upgrade payoff.

LEAD rows are cells of (tract x income bin x tenure x building age x building
type x heating fuel) with household counts and summed income and energy
spending. A tract's burden is its summed energy spending over its summed
income. "High-burden low-income households" counts low-income cells whose
average burden is at or above the threshold; LEAD reports cell averages, so
this is an approximation.
"""
from __future__ import annotations

import pandas as pd

COST = ["ELEP*UNITS", "GASP*UNITS", "FULP*UNITS"]


def _strip_tenure(s: pd.Series) -> pd.Series:
    return s.str.replace(r"^(OWNER|RENTER) ", "", regex=True)


def prepare(lead: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    d = lead.copy()
    d["cost"] = d[COST].sum(axis=1)
    d["income"] = d["HINCP*UNITS"]
    d["low_income"] = d["AMI150"].isin(cfg["lead"]["low_income_bins"])
    d["bld"] = _strip_tenure(d["TEN-BLD"])
    d["fuel"] = _strip_tenure(d["TEN-HFL"])
    d["built"] = _strip_tenure(d["TEN-YBL6"])
    d["renter"] = d["TEN"] == "REN"
    d["cell_burden"] = d["cost"] / d["income"].where(d["income"] > 0)
    return d


def tract_table(d: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    hb = cfg["lead"]["high_burden"]
    li = d[d.low_income]
    g = d.groupby("FIP")
    gl = li.groupby("FIP")
    mf5 = {"5-9 UNIT", "10-19 UNIT", "20-49 UNIT", "50+ UNIT"}
    t = pd.DataFrame({
        "households": g.UNITS.sum(),
        "low_income_households": gl.UNITS.sum(),
        "burden_all": g.cost.sum() / g.income.sum(),
        "burden_low_income": gl.cost.sum() / gl.income.sum(),
        "low_income_high_burden_households": li[li.cell_burden >= hb].groupby("FIP").UNITS.sum(),
        "low_income_energy_cost_per_household": gl.cost.sum() / gl.UNITS.sum(),
        "renter_share": d[d.renter].groupby("FIP").UNITS.sum() / g.UNITS.sum(),
        "multifamily_5plus_share": d[d.bld.isin(mf5)].groupby("FIP").UNITS.sum() / g.UNITS.sum(),
        "built_before_1980_share": d[d.built.isin(["BEFORE 1940", "1940-59", "1960-79"])].groupby("FIP").UNITS.sum()
        / g.UNITS.sum(),
        "electric_heat_share": d[d.fuel == "ELECTRICITY"].groupby("FIP").UNITS.sum() / g.UNITS.sum(),
    }).fillna({"low_income_households": 0.0, "low_income_high_burden_households": 0.0,
               "renter_share": 0.0, "multifamily_5plus_share": 0.0, "built_before_1980_share": 0.0,
               "electric_heat_share": 0.0})
    t.index.name = "tract"
    t["county_fips"] = t.index.str[2:5]
    return t.reset_index()


def low_income_mix(d: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Low-income households per tract by engine housing type and heating fuel,
    with their summed annual electricity and gas spending (LEAD, $)."""
    li = d[d.low_income].copy()
    li["housing_type"] = li.bld.map(cfg["payoff"]["housing_type"])
    li["heating_fuel"] = li.fuel.map(cfg["payoff"]["heating_fuel"]).fillna("all")
    li = li.dropna(subset=["housing_type"])
    return li.groupby(["FIP", "housing_type", "heating_fuel"], as_index=False)[
        ["UNITS", "ELEP*UNITS", "GASP*UNITS"]].sum()


def tract_payoff(mix: pd.DataFrame, per_dwelling: pd.DataFrame, measure: str) -> pd.DataFrame:
    """Annual $ saved per low-income household, and in total, per tract.

    Savings = each household group's own LEAD electricity and gas spending x
    ResStock's percentage saving for its county, housing type and heating fuel,
    so the dollars are scaled to what these households actually spend.

    per_dwelling: rows of (county_fips, housing_type, heating_fuel, measure,
    elec_pct_saving, gas_pct_saving) from tx-measure-savings."""
    pdw = per_dwelling[per_dwelling.measure == measure]
    m = mix.assign(county_fips=mix.FIP.str[2:5]).merge(
        pdw[["county_fips", "housing_type", "heating_fuel", "elec_pct_saving", "gas_pct_saving"]],
        on=["county_fips", "housing_type", "heating_fuel"], how="left")
    m["total"] = m["ELEP*UNITS"] * m.elec_pct_saving + m["GASP*UNITS"] * m.gas_pct_saving
    g = m.dropna(subset=["elec_pct_saving"]).groupby("FIP")
    out = pd.DataFrame({f"payoff_{measure}_per_low_income_household": g.total.sum() / g.UNITS.sum(),
                        f"payoff_{measure}_total": g.total.sum()})
    out.index.name = "tract"
    return out.reset_index()
