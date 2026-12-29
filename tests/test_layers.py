"""Flood, areal and ArcGIS-paging tests on made-up geometry (no network).
The geometry tests are ported from the Sand Branch profile (2026-12-22)."""
from __future__ import annotations

import json

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import box

from tx_energy_burden_screen import arcgis, areal, blockgroups, flood
from tx_energy_burden_screen.areal import ALBERS


def test_share_in_unions_overlapping_zones():
    units = gpd.GeoDataFrame({"hu": [10, 30]}, geometry=[box(0, 0, 100, 100), box(100, 0, 200, 100)], crs=ALBERS)
    zones = gpd.GeoDataFrame(geometry=[box(50, 0, 150, 100), box(60, 0, 150, 100)], crs=ALBERS)   # overlapping
    s = areal.share_in(units, zones)
    assert s.share.tolist() == pytest.approx([0.5, 0.5])
    w = areal.weighted_share(s.share, units.hu, pd.Series(["bg", "bg"], index=units.index))
    assert w["bg"] == pytest.approx((10 * 0.5 + 30 * 0.5) / 40)


def test_share_in_refuses_a_repeated_unit():
    units = gpd.GeoDataFrame(geometry=[box(0, 0, 1, 1)] * 2, index=["a", "a"], crs=ALBERS)
    with pytest.raises(ValueError):
        areal.share_in(units, units)


def test_weighted_share_skips_groups_without_homes():
    w = areal.weighted_share(pd.Series([1.0, 0.0]), pd.Series([0, 0]), pd.Series(["x", "x"]))
    assert w.isna().all()


def test_classify_flood_zones():
    z = gpd.GeoDataFrame({"FLD_ZONE": ["AE", "X", "X"],
                          "ZONE_SUBTY": ["FLOODWAY", "0.2 PCT ANNUAL CHANCE FLOOD HAZARD", None],
                          "SFHA_TF": ["T", "F", "F"]}, geometry=[box(0, 0, 1, 1)] * 3, crs=ALBERS)
    with pytest.raises(ValueError):
        flood.classify(z)                       # plain zone X is outside the classes queried
    c = flood.classify(z.iloc[:2])
    assert c.sfha.tolist() == [True, False] and c.floodway.tolist() == [True, False]
    assert c.x500.tolist() == [False, True]


def _fake_fetch(tmp_path, n, alter=lambda ids: ids):
    """An ArcGIS layer with object IDs 1..n and one field, V; it returns only the fields asked for.
    `alter` changes which IDs a page returns."""
    def fetch(url, name, params):
        p = tmp_path / name.replace("/", "_")
        if params.get("returnIdsOnly"):
            body = {"objectIdFieldName": "OID", "objectIds": list(range(n, 0, -1))}
        else:
            ids = alter([int(i) for i in params["objectIds"].split(",")])
            asked = params["outFields"].split(",")
            rows = [{k: v for k, v in {"OID": i, "V": i * 10}.items() if k in asked or asked == ["*"]} for i in ids]
            if params["f"] == "geojson":
                body = {"type": "FeatureCollection", "features": [
                    {"type": "Feature", "properties": r, "geometry": {"type": "Point", "coordinates": [0, 0]}} for r in rows]}
            else:
                body = {"features": [{"attributes": r} for r in rows]}
        p.write_text(json.dumps(body))
        return p
    return fetch


@pytest.mark.parametrize("geometry", [False, True])
@pytest.mark.parametrize("out_fields", ["*", "V"])
def test_arcgis_returns_every_object_id(tmp_path, geometry, out_fields):
    d = arcgis.query("https://x/FeatureServer/0", _fake_fetch(tmp_path, 450), "t", out_fields=out_fields,
                     geometry=geometry, chunk=200)
    assert sorted(d.OID) == list(range(1, 451)) and (d.V == d.OID * 10).all()


@pytest.mark.parametrize("alter", [lambda ids: ids[1:],                    # one missing
                                   lambda ids: [*ids[1:], ids[-1]],        # one missing, one repeated: count still right
                                   lambda ids: [*ids, ids[-1]]])           # one repeated
def test_arcgis_raises_on_missing_or_repeated_features(tmp_path, alter):
    with pytest.raises(RuntimeError, match="missing"):
        arcgis.query("https://x/FeatureServer/0", _fake_fetch(tmp_path, 450, alter), "u", out_fields="V",
                     geometry=False, chunk=200)


def test_arcgis_refuses_pages_saved_without_ids(tmp_path):
    fetch = _fake_fetch(tmp_path, 5)

    def old_pages(url, name, params):       # a page cached before the ID was always asked for
        return fetch(url, name, {**params, "outFields": "V"} if "outFields" in params else params)
    with pytest.raises(RuntimeError, match="carry no OID"):
        arcgis.query("https://x/FeatureServer/0", old_pages, "v", out_fields="V", geometry=False)


def test_new_acs_measures_use_the_published_lines():
    assert blockgroups.MEASURES["no_vehicle_share"] == ("b25044", [3, 10], 1)
    assert blockgroups.MEASURES["no_internet_subscription_share"] == ("b28002", [12, 13], 1)
