"""One command: python scripts/run_all.py

Builds the tract screen for the configured counties and writes
results/tables/{tracts.csv, lihtc_properties.csv, per_dwelling_savings.csv,
summary.json} and results/figures/*.png.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import geopandas as gpd  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
import yaml  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("TX_MEASURE_SAVINGS_CACHE", str(ROOT / "data" / "raw" / "external" / "resstock"))

from tx_energy_burden_screen import screen, sources  # noqa: E402
from tx_measure_savings import engine  # noqa: E402
from tx_measure_savings import sources as rs  # noqa: E402
from tx_measure_savings.measures import upgrade_id  # noqa: E402

TABLES = ROOT / "results" / "tables"
FIGS = ROOT / "results" / "figures"


def per_dwelling_savings(cfg: dict, mix: pd.DataFrame) -> pd.DataFrame:
    """Annual kWh and therm savings per dwelling, by county x housing type x
    heating fuel x measure, from tx-measure-savings (ResStock 2025 R1)."""
    base = rs.annual_results("TX", 0)
    rows = []
    for measure in cfg["payoff"]["measures"]:
        upg = rs.annual_results("TX", upgrade_id(measure))
        for county, fips in cfg["counties"].items():
            g = engine.county_gisjoin(f"48{fips}")
            for (ht, fuel), _ in mix[mix.FIP.str[2:5] == fips].groupby(["housing_type", "heating_fuel"]):
                a = engine.annual_savings(base, upg, g, ht, None if fuel == "all" else fuel)
                rows.append({"county": county, "county_fips": fips, "housing_type": ht, "heating_fuel": fuel,
                             "measure": measure, "resstock_release": rs.DATASET, "upgrade": upgrade_id(measure),
                             "elec_kwh_baseline": a["elec_kwh_baseline"], "elec_kwh_post": a["elec_kwh_post"],
                             "gas_therm_baseline": a["gas_therm_baseline"], "gas_therm_post": a["gas_therm_post"],
                             "elec_pct_saving": 1 - a["elec_kwh_post"] / a["elec_kwh_baseline"],
                             "gas_pct_saving": (1 - a["gas_therm_post"] / a["gas_therm_baseline"])
                             if a["gas_therm_baseline"] > 0 else 0.0,
                             "n_samples": a["n_samples"], "sample_scope": a["sample_scope"], "quality": "simulated"})
    return pd.DataFrame(rows)


def plot_maps(shapes: gpd.GeoDataFrame, t: pd.DataFrame, lihtc: gpd.GeoDataFrame) -> None:
    g = shapes.merge(t, left_on="GEOID", right_on="tract", how="left")
    cols = [("burden_low_income", "Energy burden, low-income households (scale capped at 12%)", "OrRd", True),
            ("low_income_high_burden_households", "Low-income households above 6% burden", "Purples", False),
            ("payoff_weatherization_per_low_income_household", "Weatherization payoff ($/yr per low-income household)",
             "Greens", False)]
    fig, axes = plt.subplots(1, 3, figsize=(18, 7))
    for ax, (col, title, cmap, pct) in zip(axes, cols):
        # cap the burden scale so a few small, extreme tracts do not wash out the map
        vmax = 0.12 if pct else None
        g.plot(ax=ax, column=col, cmap=cmap, linewidth=0, legend=True, missing_kwds={"color": "#eeeeee"}, vmax=vmax,
               legend_kwds={"shrink": 0.6, "format": "{x:.0%}" if pct else "{x:,.0f}"})
        ax.set_title(title, fontsize=11)
        ax.set_axis_off()
    lihtc.plot(ax=axes[1], color="#222222", markersize=4, alpha=0.6)
    axes[1].set_title(axes[1].get_title() + "\n(dots: tax-credit apartment properties)", fontsize=11)
    fig.tight_layout()
    FIGS.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGS / "tract_maps.png", dpi=150)
    plt.close(fig)


def main() -> None:
    cfg = yaml.safe_load(open(ROOT / "config.yaml"))
    d = screen.prepare(sources.lead_tracts(cfg), cfg)
    t = screen.tract_table(d, cfg)
    mix = screen.low_income_mix(d, cfg)
    pdw = per_dwelling_savings(cfg, mix)
    for measure in cfg["payoff"]["measures"]:
        t = t.merge(screen.tract_payoff(mix, pdw, measure), on="tract", how="left")

    shapes = sources.tract_shapes(cfg)
    lp = sources.lihtc_properties(cfg).dropna(subset=["LAT", "LON"])
    pts = gpd.GeoDataFrame(lp, geometry=gpd.points_from_xy(lp.LON, lp.LAT), crs="EPSG:4326").to_crs(shapes.crs)
    pts = gpd.sjoin(pts, shapes[["GEOID", "geometry"]], predicate="within", how="inner").rename(
        columns={"GEOID": "tract"})
    by_tract = pts.groupby("tract").agg(lihtc_properties=("HUD_ID", "count"), lihtc_units=("N_UNITS", "sum"),
                                        lihtc_low_income_units=("LI_UNITS", "sum"))
    t = t.merge(by_tract, on="tract", how="left").fillna({"lihtc_properties": 0, "lihtc_units": 0,
                                                         "lihtc_low_income_units": 0})
    names = {v: k for k, v in cfg["counties"].items()}
    t.insert(1, "county", t.county_fips.map(names))
    t = t.sort_values("low_income_high_burden_households", ascending=False)

    keep = [c for c in cfg["lihtc"]["fields"] if c not in ("LAT", "LON")] + ["LAT", "LON", "tract"]
    props = pts[keep].merge(t[["tract", "county", "burden_low_income", "low_income_high_burden_households",
                               "payoff_weatherization_per_low_income_household"]], on="tract", how="left")
    props = props.sort_values(["low_income_high_burden_households", "LI_UNITS"], ascending=False)

    TABLES.mkdir(parents=True, exist_ok=True)
    t.round(4).to_csv(TABLES / "tracts.csv", index=False)
    props.round(5).to_csv(TABLES / "lihtc_properties.csv", index=False)
    pdw.round(2).to_csv(TABLES / "per_dwelling_savings.csv", index=False)
    plot_maps(shapes, t, pts)

    li, hb = t.low_income_households.sum(), t.low_income_high_burden_households.sum()
    summary = {
        "counties": list(cfg["counties"]), "tracts": int(len(t)), "households": round(float(t.households.sum())),
        "low_income_households": round(float(li)), "low_income_high_burden_households": round(float(hb)),
        "burden_all": round(float((d.cost.sum() / d.income.sum())), 4),
        "burden_low_income": round(float(d[d.low_income].cost.sum() / d[d.low_income].income.sum()), 4),
        "lihtc_properties": int(len(props)), "lihtc_low_income_units": int(props.LI_UNITS.sum()),
        "payoff_per_low_income_household": {
            m: round(float(t[f"payoff_{m}_total"].sum() / li), 1) for m in cfg["payoff"]["measures"]},
        "by_county": {c: {"low_income_households": round(float(x.low_income_households.sum())),
                          "low_income_high_burden_households": round(float(x.low_income_high_burden_households.sum())),
                          "lihtc_properties": int((props.county == c).sum())}
                      for c, x in t.groupby("county")},
        "sources": {"lead": cfg["lead"]["url"], "lihtc": cfg["lihtc"]["service"], "savings": rs.DATASET},
    }
    (TABLES / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
