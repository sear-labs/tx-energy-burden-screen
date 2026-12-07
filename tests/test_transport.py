import pandas as pd

from tx_energy_burden_screen import transport


def test_crosswalk_weights_by_housing_and_land():
    # 2020 block A (100 homes) is split 75/25 by land between 2010 tracts X and Y;
    # block B (50 homes) lies wholly in Y; block C has no homes.
    rel = pd.DataFrame({"tract_2010": ["X", "Y", "Y", "X"],
                        "GEOID20": ["480010001001000", "480010001001000", "480010001001001", "480010001001002"],
                        "land_2020": [400.0, 400.0, 10.0, 5.0], "land_int": [300.0, 100.0, 10.0, 5.0]})
    housing = pd.DataFrame({"GEOID20": ["480010001001000", "480010001001001", "480010001001002"],
                            "HOUSING20": [100, 50, 0]})
    w = transport.tract_weights(rel, housing).set_index("tract_2010").housing_units
    assert w["X"] == 75 and w["Y"] == 75
    lai = pd.DataFrame({"GEOID": ["X", "Y"], "hh7_t": [20.0, 30.0], "hh7_t_cost": [10_000.0, 12_000.0],
                        "autos_per_hh": [2.0, None]})
    d = transport.transport_table(lai, transport.tract_weights(rel, housing), {"family": "hh7"}).iloc[0]
    assert d.tract == "48001000100"
    assert abs(d.transport_share_family - 0.25) < 1e-9          # (20*75 + 30*75) / 150, percent -> fraction
    assert d.transport_cost_family == 11_000
    assert d.autos_per_household_2012_2016 == 2.0              # missing in Y: mean over X only
    assert d.transport_coverage == 1.0                         # judged on the share, which both have
