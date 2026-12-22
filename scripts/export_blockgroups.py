"""Block-group layer for the DFW core counties (after run_all.py):
python scripts/export_blockgroups.py
  -> results/tables/blockgroups_dfw.csv, results/web/blockgroups_dfw.geojson

ACS housing characteristics with margins of error (withheld where too
uncertain), the tract's LEAD burden labelled as the tract's, and, in Tarrant
County, appraisal-district apartment complexes summed to block groups. See
src/tx_energy_burden_screen/blockgroups.py for the rules.
"""
import json
import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from tx_energy_burden_screen import areal, blockgroups, sources  # noqa: E402

TRACT_COLS = {"burden_all": "tract_burden_all", "burden_low_income": "tract_burden_low_income",
              "payoff_weatherization_per_low_income_household": "tract_weatherization_savings_per_year",
              "payoff_heat_pump_per_low_income_household": "tract_heat_pump_savings_per_year",
              **{c: f"tract_{c}" for c in [*sources.SVI_THEMES.values(), *sources.NRI_FIELDS.values()]}}
FLOOD = {"sfha": "homes_in_floodplain_share", "floodway": "homes_in_floodway_share",
         "x500": "homes_in_500yr_floodplain_share"}


def flood_shares(cfg: dict, shapes: gpd.GeoDataFrame) -> pd.DataFrame:
    """Share of each block group's homes in FEMA flood zones: each block's
    area share in the zone, weighted by its 2020 housing units (homes are
    assumed spread evenly over a block)."""
    bbox = tuple(round(float(v), 4) for v in shapes.to_crs(4326).total_bounds)
    z = sources.flood_zones(cfg, bbox)
    bp = sources.block_polygons(cfg).set_index("GEOID20")
    out = pd.DataFrame(index=pd.Index(sorted(bp.index.str[:12].unique()), name="block_group"))
    for cls, col in FLOOD.items():
        s = areal.share_in(bp, z[z[cls]])
        out[col] = areal.weighted_share(s.share, bp.HOUSING20, bp.index.str[:12])
    return out.reset_index()


def main() -> None:
    cfg = yaml.safe_load(open(ROOT / "config.yaml"))
    bgc = cfg["block_groups"]
    acs_dir = ROOT / bgc["acs_dir"]
    for t in bgc["acs_tables"]:
        sources._download(f"{bgc['acs_url']}acsdt5y2024-{t}.dat", acs_dir / f"acsdt5y2024-{t}.dat")
    counties = cfg["blocks"]["counties"]
    d = blockgroups.acs_blockgroups(acs_dir, cfg["state_fips"], counties, bgc)
    d["tract"] = d.block_group.str[:11]
    t = pd.read_csv(ROOT / "results" / "tables" / "tracts.csv", dtype={"tract": str})
    d = d.merge(t[["tract", "county"] + list(TRACT_COLS)].rename(columns=TRACT_COLS), on="tract", how="left")

    shapes = sources.blockgroup_shapes(cfg)
    g = shapes.merge(d, on="block_group", how="inner")
    g = g.merge(flood_shares(cfg, shapes), on="block_group", how="left")
    g[list(FLOOD.values())] = g[list(FLOOD.values())].fillna(0)   # no homes in a mapped zone

    # appraisal-district apartments, by county where a source is configured
    parts, notes = [], {}
    for name, spec in cfg["apartment_parcels"].items():
        a = sources.apartments(spec)
        j = gpd.sjoin(a, shapes[["block_group", "geometry"]].to_crs(4326), how="left", predicate="within")
        parts.append(blockgroups.apartments_by_blockgroup(a, j.block_group))
        notes[name] = {"county_fips": spec["county"], "credit": spec["credit"], "parcels": int(len(a)),
                       "complexes": int((a.kind == "complex").sum()),
                       "complexes_with_units": int(a.get("units", pd.Series(dtype=float)).notna().sum()),
                       "outside_block_groups": int(j.block_group.isna().sum()),
                       "unmatched_to_polygon": a.attrs.get("unmatched")}
        print(name, notes[name])
    apt = pd.concat(parts, ignore_index=True)
    g = g.merge(apt, on="block_group", how="left")
    covered = g.block_group.str[2:5].isin([s["county"] for s in cfg["apartment_parcels"].values()])
    for c in apt.columns.drop("block_group"):
        if c.endswith("_complexes") or c.endswith("_properties") or c == "apartment_complexes_before_1980":
            g.loc[covered, c] = g.loc[covered, c].fillna(0)      # covered county, none found = 0, not unknown
    g["apartment_data"] = covered

    tab = pd.DataFrame(g.drop(columns="geometry"))
    tab.round(4).to_csv(ROOT / "results" / "tables" / "blockgroups_dfw.csv", index=False)

    w = g.to_crs(4326).copy()
    w["geometry"] = w.geometry.simplify(0.0002, preserve_topology=True)
    for c in w.columns:
        if c.endswith("_share") or c.endswith("_share_moe") or c.startswith(("tract_burden", "tract_svi")):
            w[c] = w[c].round(3)
        elif c.startswith("tract_nri") and c.endswith("_score"):
            w[c] = w[c].round(1)
    for c in ["households", "households_moe", "median_household_income", "median_household_income_moe",
              "tract_weatherization_savings_per_year", "tract_heat_pump_savings_per_year",
              "apartment_building_sqft", "apartment_median_year_built"]:
        w[c] = w[c].round(-1 if "savings" in c or "income" in c else 0)
    code = {"reliable": 2, "use with caution": 1, "too uncertain": 0, "no data": None}
    for c in [c for c in w.columns if c.endswith("_reliability")]:
        w[c] = w[c].map(code)                                       # short codes keep the file small
    w = w.drop(columns=["land_m2", "county"])
    out = ROOT / "results" / "web" / "blockgroups_dfw.geojson"
    w.to_file(out, driver="GeoJSON", COORDINATE_PRECISION=5)
    meta = {
        "block_groups": int(len(w)), "counties": counties, "acs": bgc["vintage"],
        "burden": "LEAD 2022 is tract-level: block groups show their tract's burden (tract_*), not their own",
        "reliability": (f"shares withheld when the 90% margin of error exceeds {100 * bgc['share_moe_caution']:.0f} "
                        f"percentage points, 'use with caution' above {100 * bgc['share_moe_reliable']:.0f}; median "
                        f"income withheld when its coefficient of variation exceeds {bgc['cv_caution']:.0%}, caution "
                        f"above {bgc['cv_reliable']:.0%}"),
        "reliability_codes": {"2": "reliable", "1": "use with caution", "0": "too uncertain (value withheld)",
                              "null": "no data"},
        "withheld": {c.replace("_reliability", ""): int((w[c] == 0).sum())
                     for c in w.columns if c.endswith("_reliability")},
        "flood": ("Share of the block group's homes in FEMA NFHL zones: the 1% annual-chance floodplain (SFHA), "
                  "its floodway, and the 0.2% annual-chance zone. Each 2020 block's area share in the zone, weighted "
                  "by its housing units; zone X without a subtype is minimal hazard, not safe."),
        "svi": "CDC/ATSDR SVI 2022, tract percentile among Texas tracts (0-1, higher is more vulnerable); the tract's, not the block group's",
        "nri": "FEMA National Risk Index, the tract's: scores are national percentiles (0-100), ratings FEMA's",
        "apartments": notes,
        "apartment_note": ("Appraisal-district apartment complexes (state use code BC) and duplex-to-fourplex "
                           "properties, summed by block group, in Tarrant, Dallas and Johnson counties (TEIF's three). "
                           "apartment_units is known only in Dallas (DCAD lists units); Tarrant and Johnson exports "
                           "carry none, so use apartment_5plus_share (ACS) there."),
    }
    (ROOT / "results" / "web" / "blockgroups_dfw_meta.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps(meta, indent=2), out.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
