"""Block-group layer for the DFW core counties (Jones, 2026-12-08: "Cant we do
the neighborhood thing now").

Energy burden is NOT estimated here. DOE LEAD publishes burden by tract only, so
a block group carries its tract's burden, labelled as the tract's. What block
groups add is housing characteristics from the ACS 5-year tables-based summary
file, each with its 90% margin of error:

- households (B25003), renter share (B25003);
- share of housing units in buildings of 5+ units (B25024);
- share built before 1980 (B25034);
- share of occupied homes heated with electricity (B25040);
- share of people below 200% of the poverty line (C17002);
- share of households with no vehicle (B25044, owners and renters);
- share of households without an internet subscription (B28002: access
  without a subscription, or no access);
- median household income (B19013).

A value whose margin of error is too wide is withheld (null), not shown with a
warning; `*_reliability` says which. Shares are judged by their MOE in
percentage points (CVs of small shares blow up); income by its coefficient of
variation. Share MOEs use the Census Bureau's formula for a proportion (ACS
General Handbook 2020, ch. 8): sqrt(MOE_num^2 - p^2 MOE_den^2) / den, with
the plus sign when the radicand is negative; MOEs of sums are root-sum-square.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

# (numerator cells, denominator cell) by measure; cell numbers are the table's line numbers
MEASURES = {
    "renter_share": ("b25003", [3], 1),
    "apartment_5plus_share": ("b25024", [6, 7, 8, 9], 1),          # 5-9, 10-19, 20-49, 50+ units
    "built_before_1980_share": ("b25034", [7, 8, 9, 10, 11], 1),   # 1970-79 back to 1939 or earlier
    "electric_heat_share": ("b25040", [4], 1),
    "below_200pct_poverty_share": ("c17002", [2, 3, 4, 5, 6, 7], 1),
    "no_vehicle_share": ("b25044", [3, 10], 1),                    # owner and renter, no vehicle
    "no_internet_subscription_share": ("b28002", [12, 13], 1),     # access without subscription, no access
}


def read_table(path: Path, state_fips: str) -> pd.DataFrame:
    """One tables-based summary file, block groups of one state, indexed by
    12-digit GEOID. Census annotation codes (large negative numbers: not
    computable, open-ended median, controlled) become NaN."""
    t = pd.read_csv(path, sep="|", dtype={"GEO_ID": str})
    t = t[t.GEO_ID.str.startswith(f"1500000US{state_fips}")].copy()
    t.index = t.pop("GEO_ID").str[9:]
    t = t.apply(pd.to_numeric, errors="coerce")
    return t.mask(t < -99999)


def share(num_e: pd.Series, num_m: pd.Series, den_e: pd.Series, den_m: pd.Series) -> tuple[pd.Series, pd.Series]:
    p = num_e / den_e.where(den_e > 0)
    rad = num_m ** 2 - p ** 2 * den_m ** 2
    rad = rad.where(rad >= 0, num_m ** 2 + p ** 2 * den_m ** 2)
    return p, np.sqrt(rad) / den_e.where(den_e > 0)


def acs_blockgroups(acs_dir: Path, state_fips: str, counties: list[str], rules: dict) -> pd.DataFrame:
    tables = {k: read_table(next(acs_dir.glob(f"acsdt5y*-{k}.dat")), state_fips)
              for k in {m[0] for m in MEASURES.values()} | {"b19013"}}
    hh = tables["b25003"]
    d = pd.DataFrame(index=hh.index[hh.index.str[2:5].isin(counties)])
    d["households"] = hh["B25003_E001"]
    d["households_moe"] = hh["B25003_M001"]
    for name, (tab, cells, den) in MEASURES.items():
        t = tables[tab.lower()].reindex(d.index)
        T = tab.upper()
        num_e = sum(t[f"{T}_E{c:03d}"] for c in cells)
        num_m = np.sqrt(sum(t[f"{T}_M{c:03d}"] ** 2 for c in cells))
        p, m = share(num_e, num_m, t[f"{T}_E{den:03d}"], t[f"{T}_M{den:03d}"])
        rel = np.select([m <= rules["share_moe_reliable"], m <= rules["share_moe_caution"]],
                        ["reliable", "use with caution"], "too uncertain")
        rel = np.where(p.isna(), "no data", rel)
        d[name] = p.where(np.isin(rel, ["reliable", "use with caution"]))
        d[f"{name}_moe"] = m.where(d[name].notna())
        d[f"{name}_reliability"] = rel
    inc = tables["b19013"].reindex(d.index)
    e, m = inc["B19013_E001"], inc["B19013_M001"]
    cv = m / 1.645 / e
    rel = np.select([cv <= rules["cv_reliable"], cv <= rules["cv_caution"]], ["reliable", "use with caution"],
                    "too uncertain")
    rel = np.where(e.isna(), "no data", np.where(m.isna(), "too uncertain", rel))   # open-ended or no MOE
    d["median_household_income"] = e.where(np.isin(rel, ["reliable", "use with caution"]))
    d["median_household_income_moe"] = m.where(d.median_household_income.notna())
    d["median_household_income_reliability"] = rel
    return d.rename_axis("block_group").reset_index()


def apartments_by_blockgroup(apts: pd.DataFrame, bg_of_point: pd.Series) -> pd.DataFrame:
    """Appraisal-district apartment properties summed to block groups (no
    property-level output). `apts` has one row per property with kind
    ("complex" or "small"), year_built and building_sqft; `bg_of_point` maps
    its index to a block group."""
    a = apts.assign(block_group=bg_of_point).dropna(subset=["block_group"])
    cx = a[a.kind == "complex"]
    out = pd.DataFrame({
        "apartment_complexes": cx.groupby("block_group").size(),
        "apartment_complexes_before_1980": cx[cx.year_built.between(1800, 1979)].groupby("block_group").size(),
        "apartment_building_sqft": cx.groupby("block_group").building_sqft.sum(),
        "apartment_median_year_built": cx[cx.year_built > 1800].groupby("block_group").year_built.median(),
        "small_multifamily_properties": a[a.kind == "small"].groupby("block_group").size(),
    })
    if "units" in a and a.units.notna().any():           # only where the district lists units (Dallas)
        out["apartment_units"] = cx.groupby("block_group").units.sum(min_count=1)
    for c in ["apartment_complexes", "apartment_complexes_before_1980", "small_multifamily_properties"]:
        out[c] = out[c].fillna(0).astype(int)
    return out.rename_axis("block_group").reset_index()
