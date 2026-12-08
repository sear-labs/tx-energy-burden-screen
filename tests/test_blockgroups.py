import numpy as np
import pandas as pd

from tx_energy_burden_screen import blockgroups


def test_share_moe_uses_census_proportion_formula():
    p, m = blockgroups.share(pd.Series([50.0]), pd.Series([10.0]), pd.Series([200.0]), pd.Series([20.0]))
    assert p.iloc[0] == 0.25
    assert np.isclose(m.iloc[0], np.sqrt(10 ** 2 - 0.25 ** 2 * 20 ** 2) / 200)
    # negative radicand switches to the plus sign
    p, m = blockgroups.share(pd.Series([90.0]), pd.Series([5.0]), pd.Series([100.0]), pd.Series([30.0]))
    assert np.isclose(m.iloc[0], np.sqrt(5 ** 2 + 0.9 ** 2 * 30 ** 2) / 100)


def test_apartments_sum_by_block_group_without_property_rows():
    a = pd.DataFrame({"kind": ["complex", "complex", "small", "complex"],
                      "year_built": [1972, 2005, 1950, np.nan], "building_sqft": [1e5, 2e5, 2e3, 5e4]})
    bg = pd.Series(["A", "A", "A", "B"])
    out = blockgroups.apartments_by_blockgroup(a, bg).set_index("block_group")
    assert out.loc["A", "apartment_complexes"] == 2 and out.loc["A", "apartment_complexes_before_1980"] == 1
    assert out.loc["A", "small_multifamily_properties"] == 1 and out.loc["B", "apartment_complexes"] == 1
    assert out.loc["A", "apartment_building_sqft"] == 3e5 and np.isnan(out.loc["B", "apartment_median_year_built"])
    assert len(out) == 2
