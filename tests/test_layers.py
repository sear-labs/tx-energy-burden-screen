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


def _fake_fetch(tmp_path, n, drop=0):
    """An ArcGIS layer with object IDs 1..n that loses `drop` of them."""
    def fetch(url, name, params):
        p = tmp_path / name.replace("/", "_")
        if params.get("returnIdsOnly"):
            body = {"objectIdFieldName": "OID", "objectIds": list(range(n, 0, -1))}
        else:
            ids = [int(i) for i in params["objectIds"].split(",")]
            body = {"features": [{"attributes": {"OID": i, "v": i * 10}} for i in ids[drop:]]}
        p.write_text(json.dumps(body))
        return p
    return fetch


def test_arcgis_pages_by_object_id_and_checks_the_count(tmp_path):
    d = arcgis.query("https://x/FeatureServer/0", _fake_fetch(tmp_path, 450), "t", geometry=False, chunk=200)
    assert len(d) == 450 and d.OID.is_unique and sorted(d.OID) == list(range(1, 451))
    with pytest.raises(RuntimeError):
        arcgis.query("https://x/FeatureServer/0", _fake_fetch(tmp_path, 450, drop=1), "u", geometry=False, chunk=200)


def test_new_acs_measures_use_the_published_lines():
    assert blockgroups.MEASURES["no_vehicle_share"] == ("b25044", [3, 10], 1)
    assert blockgroups.MEASURES["no_internet_subscription_share"] == ("b28002", [12, 13], 1)
