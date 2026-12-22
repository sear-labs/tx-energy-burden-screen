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
        "income_total": g.income.sum(),
        "energy_cost_total": g.cost.sum(),
        "low_income_households": gl.UNITS.sum(),
        "low_income_income_total": gl.income.sum(),
        "low_income_energy_cost_total": gl.cost.sum(),
        "burden_all": g.cost.sum() / g.income.sum(),
        "burden_low_income": gl.cost.sum() / gl.income.sum(),
        "low_income_high_burden_households": li[li.cell_burden >= hb].groupby("FIP").UNITS.sum(),
        "low_income_energy_cost_per_household": gl.cost.sum() / gl.UNITS.sum(),
        "renter_share": d[d.renter].groupby("FIP").UNITS.sum() / g.UNITS.sum(),
        "multifamily_5plus_share": d[d.bld.isin(mf5)].groupby("FIP").UNITS.sum() / g.UNITS.sum(),
        "built_before_1980_share": d[d.built.isin(["BEFORE 1940", "1940-59", "1960-79"])].groupby("FIP").UNITS.sum()
        / g.UNITS.sum(),
        "electric_heat_share": d[d.fuel == "ELECTRICITY"].groupby("FIP").UNITS.sum() / g.UNITS.sum(),
    }).fillna({"low_income_households": 0.0, "low_income_income_total": 0.0, "low_income_energy_cost_total": 0.0, "low_income_high_burden_households": 0.0,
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


def group_savings(base: pd.DataFrame, upg: pd.DataFrame, min_samples: int = 30) -> pd.DataFrame:
    """Weighted mean baseline and post energy per county x housing type x
    heating fuel ("Natural Gas", "Electricity" and "all") among dwellings the
    upgrade applies to, falling back to the county's climate zone when the
    county has fewer than min_samples such dwellings. Vectorised equivalent of
    tx_home_energy_upgrades.engine.annual_savings over a whole state."""
    E = "out.electricity.total.energy_consumption..kwh"
    G = "out.natural_gas.total.energy_consumption..kwh"
    rtypes = {"Single-Family Detached": "single_family_detached", "Single-Family Attached": "single_family_attached",
              "Multi-Family with 2 - 4 Units": "multifamily_2_4", "Multi-Family with 5+ Units": "multifamily_5plus",
              "Mobile Home": "mobile_home"}
    m = base.merge(upg[["bldg_id", "applicability", E, G]], on="bldg_id", suffixes=("", "_post"))
    m = m[m["applicability_post"]].copy()
    m["housing_type"] = m["in.geometry_building_type_recs"].map(rtypes)
    m["county_fips"] = m["in.county"].str[4:7]
    m["zone"] = m["in.ashrae_iecc_climate_zone_2004"]
    fuel = m["in.heating_fuel"].where(m["in.heating_fuel"].isin(["Natural Gas", "Electricity"]))
    m = pd.concat([m.assign(heating_fuel=fuel).dropna(subset=["heating_fuel"]), m.assign(heating_fuel="all")])
    for c in [E, G, f"{E}_post", f"{G}_post"]:
        m[f"w_{c}"] = m[c] * m["weight"]

    def agg(keys):
        g = m.groupby(keys)
        out = pd.DataFrame({"n": g.size(), "w": g.weight.sum()})
        for c in [E, G, f"{E}_post", f"{G}_post"]:
            out[c] = g[f"w_{c}"].sum() / out.w
        return out.reset_index()

    county = agg(["county_fips", "housing_type", "heating_fuel"])
    zone = agg(["zone", "housing_type", "heating_fuel"])
    zone_of = base.groupby(base["in.county"].str[4:7])["in.ashrae_iecc_climate_zone_2004"].agg(
        lambda s: s.mode().iloc[0])
    grid = pd.MultiIndex.from_product([zone_of.index, list(rtypes.values()), ["Natural Gas", "Electricity", "all"]],
                                      names=["county_fips", "housing_type", "heating_fuel"]).to_frame(index=False)
    grid["zone"] = grid.county_fips.map(zone_of)
    t = grid.merge(county, on=["county_fips", "housing_type", "heating_fuel"], how="left")
    z = grid.merge(zone, on=["zone", "housing_type", "heating_fuel"], how="left")
    use_zone = t.n.fillna(0) < min_samples
    cols = ["n", E, G, f"{E}_post", f"{G}_post"]
    t.loc[use_zone, cols] = z.loc[use_zone, cols].values
    t["sample_scope"] = "county"
    t.loc[use_zone, "sample_scope"] = "climate zone " + t.loc[use_zone, "zone"].astype(str)
    t = t.dropna(subset=[E])
    t["elec_pct_saving"] = 1 - t[f"{E}_post"] / t[E]
    t["gas_pct_saving"] = (1 - t[f"{G}_post"] / t[G]).where(t[G] > 0, 0.0)
    return t.rename(columns={E: "elec_kwh_baseline", f"{E}_post": "elec_kwh_post", G: "gas_kwh_baseline",
                             f"{G}_post": "gas_kwh_post", "n": "n_samples"})


def tract_payoff(mix: pd.DataFrame, per_dwelling: pd.DataFrame, measure: str) -> pd.DataFrame:
    """Annual $ saved per low-income household, and in total, per tract.

    Savings = each household group's own LEAD electricity and gas spending x
    ResStock's percentage saving for its county, housing type and heating fuel,
    so the dollars are scaled to what these households actually spend.

    per_dwelling: rows of (county_fips, housing_type, heating_fuel, measure,
    elec_pct_saving, gas_pct_saving) from tx-home-energy-upgrades."""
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


def pooled_burden(t: pd.DataFrame) -> float:
    """Low-income energy burden of a set of tracts: their summed energy
    spending over their summed income. The same definition areas.apportion
    uses for every other area, so a region's figure matches its parts
    (a mean of tract ratios weighted by households does not)."""
    return float(t.low_income_energy_cost_total.sum() / t.low_income_income_total.sum())


def pooled_transport(t: pd.DataFrame, profile: str, weight: str = "low_income_households") -> float:
    """Transportation share of a set of tracts on the burden's definition:
    summed cost over summed income, each tract counted once per low-income
    household. LAI models one household per tract, so its income is
    cost / share (80% or 50% of the area's median), not LEAD's income.
    Tracts without LAI are left out."""
    cost, share = t[f"transport_cost_{profile}"], t[f"transport_share_{profile}"]
    ok = cost.notna() & share.notna() & (share > 0)
    w = t.loc[ok, weight]
    return float((cost[ok] * w).sum() / (cost[ok] / share[ok] * w).sum())

