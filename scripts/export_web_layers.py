"""Extra web layers for the demo (after run_all.py):
- results/web/lihtc_texas.json: each tax-credit property as a point with its
  units and its tract's low-income burden and savings (labelled as the
  neighbourhood's, not the property's own);
- results/web/search_texas.json: cities, towns and ZIP codes with a centre
  and bounding box, for a search box;
- results/web/neighborhoods_dfw.geojson: Fort Worth, Dallas and Arlington
  neighbourhood-association areas with apportioned values;
- results/tables/neighborhoods_dfw.csv: the same values as a table.
"""
import json
import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from tx_energy_burden_screen import areas, sources  # noqa: E402

WEB = ROOT / "results" / "web"


def lihtc(t: pd.DataFrame) -> None:
    p = pd.read_csv(ROOT / "results" / "tables" / "lihtc_properties.csv", dtype={"tract": str, "PROJ_ZIP": str})
    p = p.merge(t[["tract", "payoff_heat_pump_per_low_income_household"]], on="tract", how="left")
    recs = [{"id": r.HUD_ID, "name": str(r.PROJECT).title(), "city": str(r.PROJ_CTY).title(), "zip": r.PROJ_ZIP,
             "county": r.county, "lat": round(r.LAT, 5), "lon": round(r.LON, 5),
             "units": None if pd.isna(r.N_UNITS) else int(r.N_UNITS),
             "low_income_units": None if pd.isna(r.LI_UNITS) else int(r.LI_UNITS),
             "year_placed_in_service": None if pd.isna(r.YR_PIS) or r.YR_PIS > 3000 else int(r.YR_PIS),
             "seniors": r.TRGT_ELD == 1,
             "no_longer_monitored": r.NONPROG == 1,     # out of LIHTC compliance monitoring; may still be affordable
             "tract": r.tract,
             "tract_burden_low_income": None if pd.isna(r.burden_low_income) else round(r.burden_low_income, 3),
             "tract_weatherization_savings_per_year": None if pd.isna(r.payoff_weatherization_per_low_income_household)
             else round(r.payoff_weatherization_per_low_income_household, -1),
             "tract_heat_pump_savings_per_year": None if pd.isna(r.payoff_heat_pump_per_low_income_household)
             else round(r.payoff_heat_pump_per_low_income_household, -1)}
            for r in p.itertuples()]
    (WEB / "lihtc_texas.json").write_text(json.dumps(recs, separators=(",", ":")))
    print("lihtc", len(recs))


def search(cfg: dict) -> None:
    pl = gpd.read_file(f"zip://{sources.census_zip(cfg['search']['places'])}").to_crs(4326)
    z = gpd.read_file(f"zip://{sources.census_zip(cfg['search']['zctas'])}").to_crs(4326)
    tx = sources.tract_shapes(cfg)
    z = z[z.ZCTA5CE20.str[:2].isin(["75", "76", "77", "78", "79", "88"])]
    z = z[z.intersects(tx.to_crs(4326).union_all().buffer(0.01))]
    rows = []
    for g, kind, name in ((pl, "city", pl.NAME), (z, "zip", z.ZCTA5CE20)):
        b = g.bounds
        c = g.representative_point()
        for i in range(len(g)):
            rows.append({"name": str(name.iloc[i]), "kind": kind, "lat": round(c.iloc[i].y, 4), "lon": round(c.iloc[i].x, 4),
                         "bbox": [round(v, 4) for v in b.iloc[i].tolist()]})
    (WEB / "search_texas.json").write_text(json.dumps(rows, separators=(",", ":")))
    print("search", sum(r["kind"] == "city" for r in rows), "places,", sum(r["kind"] == "zip" for r in rows), "zips")


def neighborhoods(cfg: dict, t: pd.DataFrame) -> None:
    n = sources.neighborhoods(cfg)
    n = n[n.geometry.notna() & ~n.geometry.is_empty].reset_index(drop=True)
    n["area_id"] = n.city.str.lower().str.replace(" ", "_") + ":" + n.index.astype(str)
    a = areas.apportion(n.to_crs(3083), sources.blocks(cfg), t, cfg["blocks"]["single_tract_share"])
    n = n.merge(a, on="area_id", how="left")
    keep = ["area_id", "city", "name", "type", "credit", "housing_units_2020", "tracts", "single_tract",
            "households", "low_income_households", "burden_all", "burden_low_income",
            "low_income_high_burden_households", "payoff_weatherization_per_low_income_household",
            "payoff_heat_pump_per_low_income_household", "transport_share_moderate_income_family",
            "transport_share_single_parent", "home_plus_transport_low_income"]
    tab = pd.DataFrame(n[keep])
    tab.round(4).to_csv(ROOT / "results" / "tables" / "neighborhoods_dfw.csv", index=False)
    g = n[keep + ["geometry"]].copy()
    g["geometry"] = g.geometry.simplify(0.0002, preserve_topology=True)
    for c in ["households", "low_income_households", "low_income_high_burden_households", "housing_units_2020"]:
        g[c] = g[c].round()
    for c in ["burden_all", "burden_low_income", "transport_share_moderate_income_family",
              "transport_share_single_parent", "home_plus_transport_low_income"]:
        g[c] = g[c].round(3)
    for c in ["payoff_weatherization_per_low_income_household", "payoff_heat_pump_per_low_income_household"]:
        g[c] = g[c].round(-1)
    g.to_file(WEB / "neighborhoods_dfw.geojson", driver="GeoJSON", COORDINATE_PRECISION=5)
    print("neighborhoods", len(g), g.groupby("city").size().to_dict(), "no homes:", int(g.housing_units_2020.isna().sum()),
          "single-tract:", int(g.single_tract.notna().sum()))


def main() -> None:
    cfg = yaml.safe_load(open(ROOT / "config.yaml"))
    t = pd.read_csv(ROOT / "results" / "tables" / "tracts.csv", dtype={"tract": str})
    WEB.mkdir(parents=True, exist_ok=True)
    lihtc(t)
    search(cfg)
    neighborhoods(cfg, t)


if __name__ == "__main__":
    main()
