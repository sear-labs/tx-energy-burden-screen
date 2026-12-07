"""Compact tract results for a web map: results/web/tracts_texas.geojson
(simplified geometry, plain-language fields, rounded values). Run after
run_all.py."""
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parent.parent
import sys  # noqa: E402

sys.path.insert(0, str(ROOT / "src"))
from tx_energy_burden_screen import sources  # noqa: E402

FIELDS = {"tract": "tract", "county": "county", "households": "households",
          "low_income_households": "low_income_households",
          "burden_low_income": "energy_burden_low_income",
          "low_income_high_burden_households": "low_income_households_above_6pct",
          "payoff_weatherization_per_low_income_household": "weatherization_savings_per_year",
          "payoff_heat_pump_per_low_income_household": "heat_pump_savings_per_year",
          "lihtc_properties": "tax_credit_properties",
          # Separate layer (LAI v3, 2012-2016 ACS): share of income for a modelled household
          "transport_share_moderate_income_family": "transport_share_family_80pct_ami",
          "transport_share_single_parent": "transport_share_single_parent_50pct_ami",
          "transport_cost_moderate_income_family": "transport_cost_family_80pct_ami",
          # Labelled view: low-income home energy burden + the 80% AMI family's transportation share
          "home_plus_transport_low_income": "home_energy_plus_transport_share"}


def main() -> None:
    cfg = yaml.safe_load(open(ROOT / "config.yaml"))
    t = pd.read_csv(ROOT / "results" / "tables" / "tracts.csv", dtype={"tract": str})[list(FIELDS)].rename(
        columns=FIELDS)
    g = sources.tract_shapes(cfg)[["GEOID", "geometry"]].rename(columns={"GEOID": "tract"}).merge(t, on="tract")
    g = g.to_crs(4326)
    g["geometry"] = g.geometry.simplify(0.0015, preserve_topology=True)
    for c in ["households", "low_income_households", "low_income_households_above_6pct", "tax_credit_properties"]:
        g[c] = g[c].round().astype("Int64")
    for c in ["energy_burden_low_income", "transport_share_family_80pct_ami", "transport_share_single_parent_50pct_ami",
              "home_energy_plus_transport_share"]:
        g[c] = g[c].round(3)
    g["transport_cost_family_80pct_ami"] = g["transport_cost_family_80pct_ami"].round(-1)
    for c in ["weatherization_savings_per_year", "heat_pump_savings_per_year"]:
        g[c] = g[c].round(-1)
    g["nctcog"] = g.county.isin(cfg["regions"]["nctcog"])
    out = ROOT / "results" / "web"
    out.mkdir(parents=True, exist_ok=True)
    g.to_file(out / "tracts_texas.geojson", driver="GeoJSON", COORDINATE_PRECISION=4)
    print(out / "tracts_texas.geojson", (out / "tracts_texas.geojson").stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
