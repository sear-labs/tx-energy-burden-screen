"""FEMA National Flood Hazard Layer (NFHL): which zones count as floodplain.

Layer 28 of hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer is
"Flood Hazard Zones". Definitions (FEMA NFHL data dictionary):

- Special Flood Hazard Area (SFHA, the "100-year floodplain", 1% annual
  chance): SFHA_TF == "T" (zones A, AE, AH, AO, AR, A99, V, VE). Flood
  insurance is required for federally backed mortgages there.
- Floodway: ZONE_SUBTY contains "FLOODWAY" (inside the SFHA).
- 0.2% annual chance ("500-year"): FLD_ZONE == "X" and ZONE_SUBTY starts
  "0.2 PCT ANNUAL CHANCE".

Zone X with no subtype is minimal hazard, not "safe": FEMA maps riverine and
coastal flooding, not every street that floods. Ported from the Sand Branch
profile (2026-12-22).
"""
from __future__ import annotations

import geopandas as gpd

NFHL_ZONES = "https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer/28"
# Only the zones classified here, so the download stays small
WHERE = "SFHA_TF = 'T' OR ZONE_SUBTY LIKE '0.2 PCT ANNUAL CHANCE%'"
FIELDS = "FLD_ZONE,ZONE_SUBTY,SFHA_TF,DFIRM_ID,VERSION_ID"


def classify(z: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    z = z.copy()
    sub = z.ZONE_SUBTY.fillna("").str.upper()
    z["sfha"] = z.SFHA_TF.eq("T")
    z["floodway"] = z.sfha & sub.str.contains("FLOODWAY")
    z["x500"] = ~z.sfha & z.FLD_ZONE.eq("X") & sub.str.startswith("0.2 PCT ANNUAL CHANCE")
    if not (z.sfha | z.x500).all():
        raise ValueError("flood zones outside the classes queried for")
    return z
