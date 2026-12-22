"""Screen tests on small synthetic LEAD-shaped data: no downloads."""
import pandas as pd
import pytest
import yaml
from pathlib import Path

from tx_energy_burden_screen import screen

CFG = yaml.safe_load(open(Path(__file__).resolve().parents[1] / "config.yaml"))


def _lead():
    # two tracts; tract A has a burdened low-income gas single-family cell and an
    # unburdened high-income electric apartment cell
    rows = [
        ("48113000100", "0-30%", "OWNER 1960-79", "OWNER 1 DETACHED", "OWNER UTILITY GAS", "OWN", 10, 200000, 15000, 5000),
        ("48113000100", "150%+", "RENTER 2000-19", "RENTER 50+ UNIT", "RENTER ELECTRICITY", "REN", 30, 3000000, 30000, 0),
        ("48439000200", "30-60%", "RENTER 1980-99", "RENTER 5-9 UNIT", "RENTER ELECTRICITY", "REN", 20, 600000, 24000, 0),
    ]
    d = pd.DataFrame(rows, columns=["FIP", "AMI150", "TEN-YBL6", "TEN-BLD", "TEN-HFL", "TEN", "UNITS", "HINCP*UNITS",
                                    "ELEP*UNITS", "GASP*UNITS"])
    d["FULP*UNITS"] = 0.0
    return d


def test_tract_table_burden_and_shares():
    d = screen.prepare(_lead(), CFG)
    t = screen.tract_table(d, CFG).set_index("tract")
    a = t.loc["48113000100"]
    assert a.households == 40 and a.low_income_households == 10
    assert a.burden_low_income == pytest.approx(20000 / 200000)
    assert a.burden_all == pytest.approx(50000 / 3200000)
    assert a.low_income_high_burden_households == 10          # 10% >= 6%
    assert a.renter_share == pytest.approx(0.75) and a.multifamily_5plus_share == pytest.approx(0.75)
    assert a.built_before_1980_share == pytest.approx(0.25) and a.electric_heat_share == pytest.approx(0.75)
    b = t.loc["48439000200"]
    assert b.burden_low_income == pytest.approx(0.04) and b.low_income_high_burden_households == 0


def test_payoff_scales_own_spending_by_resstock_percentages():
    d = screen.prepare(_lead(), CFG)
    mix = screen.low_income_mix(d, CFG)
    assert set(mix.housing_type) == {"single_family_detached", "multifamily_5plus"}
    pdw = pd.DataFrame([
        {"county_fips": "113", "housing_type": "single_family_detached", "heating_fuel": "Natural Gas",
         "measure": "weatherization", "elec_pct_saving": 0.2, "gas_pct_saving": 0.4},
        {"county_fips": "439", "housing_type": "multifamily_5plus", "heating_fuel": "Electricity",
         "measure": "weatherization", "elec_pct_saving": 0.05, "gas_pct_saving": 0.0},
    ])
    p = screen.tract_payoff(mix, pdw, "weatherization").set_index("tract")
    # tract A: (15000 * 0.2 + 5000 * 0.4) / 10 households = 500 $/yr
    assert p.loc["48113000100", "payoff_weatherization_per_low_income_household"] == pytest.approx(500)
    assert p.loc["48439000200", "payoff_weatherization_total"] == pytest.approx(24000 * 0.05)


def _resstock(post=1.0):
    E, G = "out.electricity.total.energy_consumption..kwh", "out.natural_gas.total.energy_consumption..kwh"
    rows = []
    for i in range(40):
        big = i < 35                       # 35 dwellings in Dallas (113), 5 in Johnson (251)
        rows.append({"bldg_id": i, "weight": 10.0, "applicability": True,
                     "in.county": "G4801130" if big else "G4802510",
                     "in.geometry_building_type_recs": "Single-Family Detached",
                     "in.heating_fuel": "Natural Gas", "in.ashrae_iecc_climate_zone_2004": "3A",
                     E: 10000.0 * post, G: 5000.0 * post})
    return pd.DataFrame(rows)


def test_group_savings_county_code_and_fallback():
    g = screen.group_savings(_resstock(), _resstock(post=0.8), min_samples=30)
    sfd = g[(g.housing_type == "single_family_detached") & (g.heating_fuel == "Natural Gas")].set_index("county_fips")
    assert set(sfd.index) == {"113", "251"}                       # GISJOIN G4801130 -> county 113
    assert sfd.loc["113", "sample_scope"] == "county" and sfd.loc["113", "n_samples"] == 35
    assert sfd.loc["251", "sample_scope"] == "climate zone 3A"    # 5 < 30 -> zone
    assert sfd.loc["113", "elec_pct_saving"] == pytest.approx(0.2)
    assert sfd.loc["113", "gas_pct_saving"] == pytest.approx(0.2)


def test_apportion_splits_by_housing_units_and_flags_single_tract():
    import geopandas as gpd
    from shapely.geometry import Point, box

    from tx_energy_burden_screen import areas

    # tract A has 3 blocks (1, 1, 2 units); tract B has 1 block
    pts = [(0.5, 0.5, "A", 1), (1.5, 0.5, "A", 1), (2.5, 0.5, "A", 2), (5.5, 0.5, "B", 4)]
    b = gpd.GeoDataFrame({"tract": [p[2] for p in pts], "HOUSING20": [p[3] for p in pts]},
                         geometry=[Point(p[0], p[1]) for p in pts], crs=3083)
    t = pd.DataFrame({"tract": ["A", "B"], **{c: [100.0, 40.0] for c in areas.ADDITIVE}})
    t["low_income_income_total"] = [1000.0, 400.0]
    t["low_income_energy_cost_total"] = [80.0, 20.0]
    a = gpd.GeoDataFrame({"area_id": ["west", "both"]}, geometry=[box(0, 0, 2, 1), box(0, 0, 6, 1)], crs=3083)
    r = areas.apportion(a, b, t).set_index("area_id")
    assert r.loc["west", "households"] == pytest.approx(50.0)          # 2 of tract A's 4 units
    assert r.loc["west", "single_tract"] == "A"
    assert r.loc["both", "households"] == pytest.approx(140.0)
    assert pd.isna(r.loc["both", "single_tract"])
    assert r.loc["both", "burden_low_income"] == pytest.approx(100.0 / 1400.0)
    # the region summary and the area roll-up use one definition
    assert screen.pooled_burden(t) == pytest.approx(r.loc["both", "burden_low_income"])


def test_transport_pools_modelled_cost_over_modelled_income():
    import geopandas as gpd
    from shapely.geometry import Point, box

    from tx_energy_burden_screen import areas

    pts = [(0.5, 0.5, "A", 1), (5.5, 0.5, "B", 1)]
    b = gpd.GeoDataFrame({"tract": [p[2] for p in pts], "HOUSING20": [p[3] for p in pts]},
                         geometry=[Point(p[0], p[1]) for p in pts], crs=3083)
    t = pd.DataFrame({"tract": ["A", "B"], **{c: [100.0, 40.0] for c in areas.ADDITIVE}})
    t["low_income_households"] = [10.0, 30.0]
    t["low_income_income_total"] = [1000.0, 400.0]
    t["low_income_energy_cost_total"] = [80.0, 20.0]
    # modelled incomes 40,000 and 60,000
    t["transport_cost_moderate_income_family"] = [10_000.0, 12_000.0]
    t["transport_share_moderate_income_family"] = [0.25, 0.20]
    t["transport_cost_single_parent"] = [None, 9_000.0]
    t["transport_share_single_parent"] = [None, 0.30]
    want = (10_000 * 10 + 12_000 * 30) / (40_000 * 10 + 60_000 * 30)
    assert screen.pooled_transport(t, "moderate_income_family") == pytest.approx(want)
    assert screen.pooled_transport(t, "single_parent") == pytest.approx(0.30)   # tract A has no LAI
    a = gpd.GeoDataFrame({"area_id": ["both"]}, geometry=[box(0, 0, 6, 1)], crs=3083)
    r = areas.apportion(a, b, t).set_index("area_id")
    assert r.loc["both", "transport_share_moderate_income_family"] == pytest.approx(want)
    assert r.loc["both", "home_plus_transport_low_income"] == pytest.approx(
        screen.pooled_burden(t) + screen.pooled_transport(t, "moderate_income_family"))


def test_pooled_burden_is_summed_spending_over_summed_income():
    t = screen.tract_table(screen.prepare(_lead(), CFG), CFG)
    assert screen.pooled_burden(t) == pytest.approx((20000 + 24000) / (200000 + 600000))
    weighted_mean = (t.burden_low_income * t.low_income_households).sum() / t.low_income_households.sum()
    assert weighted_mean == pytest.approx(0.06)          # the old summary figure differs
