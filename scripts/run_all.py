"""One command: python scripts/run_all.py

Builds the statewide Texas tract screen and each configured region's view.
Writes results/tables/{tracts.csv, lihtc_properties.csv,
per_dwelling_savings.csv, summary.json}, results/tables/<region>/..., and
results/figures/{tract_maps_texas.png, tract_maps_<region>.png}.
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
os.environ.setdefault("TX_HOME_ENERGY_UPGRADES_CACHE", str(ROOT / "data" / "raw" / "external" / "resstock"))

from tx_energy_burden_screen import screen, sources, transport  # noqa: E402
from tx_home_energy_upgrades import sources as rs  # noqa: E402
from tx_home_energy_upgrades.measures import upgrade_id  # noqa: E402

TABLES = ROOT / "results" / "tables"
FIGS = ROOT / "results" / "figures"


def per_dwelling_savings(cfg: dict) -> pd.DataFrame:
    """ResStock 2025 R1 savings by county x housing type x heating fuel x measure."""
    base = rs.annual_results("TX", 0)
    parts = []
    for measure in cfg["payoff"]["measures"]:
        g = screen.group_savings(base, rs.annual_results("TX", upgrade_id(measure)))
        parts.append(g.assign(measure=measure, upgrade=upgrade_id(measure), resstock_release=rs.DATASET,
                              quality="simulated"))
    return pd.concat(parts, ignore_index=True)


def plot_maps(shapes: gpd.GeoDataFrame, t: pd.DataFrame, lihtc: gpd.GeoDataFrame, title: str, out: Path) -> None:
    g = shapes.merge(t, left_on="GEOID", right_on="tract", how="left")
    cols = [("burden_low_income", "Energy burden, low-income households\n(scale capped at 12%)", "OrRd", True),
            ("low_income_high_burden_households", "Low-income households above 6% burden\n"
             "(dots: tax-credit apartment properties)", "Purples", False),
            ("payoff_weatherization_per_low_income_household",
             "Weatherization payoff\n($/yr per low-income household)", "Greens", False)]
    fig, axes = plt.subplots(1, 3, figsize=(18, 7))
    for ax, (col, sub, cmap, pct) in zip(axes, cols):
        g.plot(ax=ax, column=col, cmap=cmap, linewidth=0, legend=True, missing_kwds={"color": "#eeeeee"},
               vmax=0.12 if pct else None,
               legend_kwds={"shrink": 0.6, "format": "{x:.0%}" if pct else "{x:,.0f}"})
        ax.set_title(sub, fontsize=11)
        ax.set_axis_off()
    lihtc.plot(ax=axes[1], color="#222222", markersize=2 if len(lihtc) > 1000 else 4, alpha=0.5)
    fig.suptitle(title, fontsize=13)
    fig.tight_layout()
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=150)
    plt.close(fig)


def summarize(t: pd.DataFrame, props: pd.DataFrame, cfg: dict, label: str) -> dict:
    li, hb = t.low_income_households.sum(), t.low_income_high_burden_households.sum()
    return {
        "area": label, "counties": int(t.county.nunique()), "tracts": int(len(t)),
        "households": round(float(t.households.sum())), "low_income_households": round(float(li)),
        "burden_all_households": round(float(t.energy_cost_total.sum() / t.income_total.sum()), 4),
        "low_income_high_burden_households": round(float(hb)),
        "burden_low_income": round(screen.pooled_burden(t), 4),
        "lihtc_properties": int(len(props)), "lihtc_low_income_units": int(props.LI_UNITS.sum()),
        **{f"transport_share_{p}_low_income": round(screen.pooled_transport(t, p), 4)
           for p in ("moderate_income_family", "single_parent")},
        "home_plus_transport_low_income": round(
            screen.pooled_burden(t) + screen.pooled_transport(t, "moderate_income_family"), 4),
        "tracts_without_transport": int(t.transport_share_moderate_income_family.isna().sum()),
        "payoff_per_low_income_household": {
            m: round(float(t[f"payoff_{m}_total"].sum() / li), 1) for m in cfg["payoff"]["measures"]},
        "top_counties_by_burdened_low_income_households": {
            c: round(float(v)) for c, v in
            t.groupby("county").low_income_high_burden_households.sum().nlargest(10).items()},
    }


def write_area(t, props, shapes, pts, cfg, label, folder, fig_name):
    folder.mkdir(parents=True, exist_ok=True)
    t.round(4).to_csv(folder / "tracts.csv", index=False)
    props.round(5).to_csv(folder / "lihtc_properties.csv", index=False)
    s = summarize(t, props, cfg, label)
    (folder / "summary.json").write_text(json.dumps(s, indent=2))
    plot_maps(shapes, t, pts, label, FIGS / fig_name)
    return s


def main() -> None:
    cfg = yaml.safe_load(open(ROOT / "config.yaml"))
    d = screen.prepare(sources.lead_tracts(cfg), cfg)
    t = screen.tract_table(d, cfg)
    mix = screen.low_income_mix(d, cfg)
    pdw = per_dwelling_savings(cfg)
    for measure in cfg["payoff"]["measures"]:
        t = t.merge(screen.tract_payoff(mix, pdw, measure), on="tract", how="left")

    shapes = sources.tract_shapes(cfg)
    names = shapes.drop_duplicates("COUNTYFP").set_index("COUNTYFP").county
    t.insert(1, "county", t.county_fips.map(names))
    lp = sources.lihtc_properties(cfg).dropna(subset=["LAT", "LON"])
    pts = gpd.GeoDataFrame(lp, geometry=gpd.points_from_xy(lp.LON, lp.LAT), crs="EPSG:4326").to_crs(shapes.crs)
    pts = gpd.sjoin(pts, shapes[["GEOID", "geometry"]], predicate="within", how="inner").rename(
        columns={"GEOID": "tract"})
    by_tract = pts.groupby("tract").agg(lihtc_properties=("HUD_ID", "count"), lihtc_units=("N_UNITS", "sum"),
                                        lihtc_low_income_units=("LI_UNITS", "sum"))
    t = t.merge(by_tract, on="tract", how="left").fillna({"lihtc_properties": 0, "lihtc_units": 0,
                                                         "lihtc_low_income_units": 0})
    tc = cfg["transport"]
    w = transport.tract_weights(sources.block_relationship(cfg), sources.block_housing(cfg))
    t = t.merge(transport.transport_table(sources.lai_tracts(cfg), w, tc["profiles"]), on="tract", how="left")
    t["home_plus_transport_low_income"] = t.burden_low_income + t[f"transport_share_{tc['combined_profile']}"]
    t = t.merge(sources.svi_tracts(cfg), on="tract", how="left").merge(sources.nri_tracts(cfg), on="tract", how="left")
    t = t.sort_values("low_income_high_burden_households", ascending=False)
    keep = [c for c in cfg["lihtc"]["fields"] if c not in ("LAT", "LON")] + ["LAT", "LON", "tract"]
    props = pts[keep].merge(t[["tract", "county", "burden_low_income", "low_income_high_burden_households",
                               "payoff_weatherization_per_low_income_household"]], on="tract", how="left")
    props = props.sort_values(["low_income_high_burden_households", "LI_UNITS"], ascending=False)

    TABLES.mkdir(parents=True, exist_ok=True)
    pdw.round(4).to_csv(TABLES / "per_dwelling_savings.csv", index=False)
    summary = {"texas": write_area(t, props, shapes, pts, cfg, "Texas", TABLES, "tract_maps_texas.png")}
    for region, counties in cfg["regions"].items():
        rt = t[t.county.isin(counties)]
        missing = set(counties) - set(rt.county)
        if missing:
            raise ValueError(f"region {region}: counties not found {sorted(missing)}")
        rp = props[props.county.isin(counties)]
        rshapes = shapes[shapes.county.isin(counties)]
        rpts = pts[pts.tract.isin(rt.tract)]
        summary[region] = write_area(rt, rp, rshapes, rpts, cfg, f"{region.upper()} ({len(counties)} counties)",
                                     TABLES / region, f"tract_maps_{region}.png")
    lc = cfg["lihtc"]
    summary["sources"] = {"lead": cfg["lead"]["url"], "lihtc": f"HUD LIHTC database {lc['database_year']} ({lc['page']})",
                          "savings": rs.DATASET,
                          "transport": cfg["transport"]["service"] + " (LAI v3, 2012-2016 ACS)"}
    (TABLES / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
