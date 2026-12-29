# tx-energy-burden-screen

Where in Texas home energy upgrades would help low-income households most. For every census tract in all 254 counties, and every tax-credit apartment property, it reports energy burden and the dollar payoff of weatherization or a heat pump. A section covers the 16 NCTCOG counties. Built for TEPRI's Texas Energy Innovation Fund (multifamily a priority; Dallas, Tarrant and Johnson eligible) and similar programs.

Tool #5 of the North Texas screening tools. Status: **0.2.0, statewide with an NCTCOG section.**

## Run

    pip install -e ".[pipeline,dev]"    # the pipeline extra installs sear-labs/tx-home-energy-upgrades (public)
    python scripts/run_all.py

Regions, thresholds and measures are in `config.yaml`. `python scripts/export_web.py` writes `results/web/tracts_texas.geojson` (simplified, plain-language fields) for a web map.

## What it reports

`results/tables/` (committed deliberately, standard Part 1 rule 5):
- **`tracts.csv`:** one row per Texas tract (6,832), sorted by the number of low-income households above 6% energy burden. Columns:
  - households and low-income households (at or below 80% of Area Median Income);
  - energy burden for all and for low-income households;
  - low-income households above 6%;
  - low-income energy cost per household;
  - renter, 5+-unit apartment, pre-1980 and electric-heat shares;
  - payoff per low-income household and in total, for each measure;
  - tax-credit properties and units in the tract;
  - transportation share of income and cost for two modelled households, and the "home + transportation" figure (see Method);
  - CDC/ATSDR Social Vulnerability Index 2022 (`svi_*`): overall and its four themes, as percentiles among Texas tracts (0-1, higher is more vulnerable). A rank of ACS 2018-2022 estimates, not a measured quantity; 53 tracts have none;
  - FEMA National Risk Index, December 2025 (`nri_*`): composite risk, heat wave, inland flooding (FEMA renamed riverine flooding `IFLD_*`) and community resilience, each as a national percentile score and FEMA's rating.
- **`lihtc_properties.csv`:** each HUD tax-credit property in Texas with coordinates (2,844 of 2,999) with units, low-income units, year placed in service, targeting fields, whether it is no longer monitored for LIHTC compliance, its tract, and the tract's burden and payoff. The public file carries no contact names or phone numbers, and the street address is not read.
- **`per_dwelling_savings.csv`:** ResStock percentage savings by county, housing type, heating fuel and measure, from `tx-home-energy-upgrades`.
- **`summary.json`:** headline numbers for Texas and each region.
- **`nctcog/`:** the same tables for the 16 NCTCOG counties (Collin, Dallas, Denton, Ellis, Erath, Hood, Hunt, Johnson, Kaufman, Navarro, Palo Pinto, Parker, Rockwall, Somervell, Tarrant, Wise).

`results/figures/tract_maps_texas.png` and `tract_maps_nctcog.png`: low-income energy burden, low-income households above 6% (with tax-credit properties as dots), and weatherization payoff.

`python scripts/export_web_layers.py` writes the demo's extra layers:
- **`results/web/lihtc_texas.json`:** each tax-credit property as a point, with its units and its tract's figures.
- **`results/web/search_texas.json`:** 1,862 Texas cities and towns and 2,015 ZIP codes, for search.
- **`results/web/neighborhoods_dfw.geojson`** and **`results/tables/neighborhoods_dfw.csv`:** 696 neighbourhood-association areas: Fort Worth 315, Dallas 301, Arlington 80.
  - **Apportioning:** tract values are split by 2020 census blocks, weighted by housing units. Burden is summed spending over summed income.
  - **Single-tract areas:** where 95% of an area's homes are in one tract (486 of 696), `single_tract` names that tract, and its numbers are that tract's. Associations can overlap; each is computed on its own.
  - **Boundaries:** City of Fort Worth (CC BY 4.0), City of Dallas, City of Arlington. Only the name and type columns are read.
  - **Transportation:** like the burden, summed cost over summed income: LAI's modelled cost and income (cost / share) for each tract, counted once per low-income household in the area.

`python scripts/export_blockgroups.py` writes the block-group layer for the 10 DFW core counties (Collin, Dallas, Denton, Ellis, Johnson, Kaufman, Parker, Rockwall, Tarrant, Wise):
- **`results/web/blockgroups_dfw.geojson`** (with `blockgroups_dfw_meta.json`) and **`results/tables/blockgroups_dfw.csv`:** 4,316 block groups.
  - **No block-group burden.** LEAD publishes energy burden by tract only, so each block group carries its tract's burden and payoff (`tract_*` fields), labelled as the tract's.
  - **Housing characteristics, ACS 2020-2024 5-year** (tables-based summary file, downloaded 2026-12-08): households, renter share, share of homes in buildings of 5+ units, built before 1980, heated with electricity, people below 200% of the poverty line, median household income, households with no vehicle (B25044) and households without an internet subscription (B28002; the last two added 2026-12-22). Each has its 90% margin of error. Share MOEs use the Census Bureau's proportion formula.
  - **Withheld where the data do not support it:** a share whose margin of error exceeds 20 percentage points is left blank, and one above 10 points is marked "use with caution". Median income is blank when its coefficient of variation exceeds 30% (caution above 15%). Between 670 (5+ units) and 1,239 (poverty) of the 4,316 block groups are blank for each measure; `*_reliability` says why.
  - **Flood zones, FEMA National Flood Hazard Layer:** the share of the block group's homes in the 1% annual-chance floodplain (Special Flood Hazard Area), in its floodway, and in the 0.2% annual-chance zone. Each 2020 census block's area share in the zone is weighted by its housing units, so homes are assumed spread evenly within a block, water included: a block partly under a lake or river can read high. If all water in every block were in the zone, the DFW share of homes in the 1% floodplain would be 4.44% rather than 4.55%, and 3 of the 4,269 block groups with homes would fall by more than 5 percentage points. FEMA maps river and coastal flooding, not every street that floods, so a zero is not "safe". The download holds only the mapped zones, so land FEMA has not mapped would also read zero; each of the 10 counties has a countywide FEMA map in the data, but coverage within them was not checked. FEMA's Johnson County map lists 81 zones twice; overlapping zones are merged before measuring, so this does not change the shares.
  - **The tract's SVI and National Risk Index** (`tract_svi_*`, `tract_nri_*`), labelled as the tract's.
  - **Apartment complexes from appraisal-district parcels, in TEIF's three counties:** complexes, how many were built before 1980, their building area and median year built, and duplex-to-fourplex properties, summed by block group. Read by named columns only (owner, mailing and agent fields are never loaded); no property-level row is published.

    | County (district, retrieved) | Complexes (built before 1980) | Duplex to fourplex | Units listed |
    |---|---:|---:|---|
    | Tarrant (TAD 2026 roll and parcels, 2026-09-26; state use BC / B) | 2,118 (682) | 7,971 | no |
    | Dallas (DCAD 2026 data and parcels, 2026-12-08; SPTD B11 / B12) | 4,567 (1,794) | 16,683 | yes, 427,000 units in 3,583 complexes |
    | Johnson (JCAD 2026 certified export and GIS parcels, 2026-12-08; B1 / B2-B4) | 212 (44) | 897 | no |

    Dallas's listed units come to 1.09 times the ACS count of Dallas County homes in 5+-unit buildings. Block groups with complexes average 35% of homes in 5+-unit buildings (ACS) against 2% without. TAD's and JCAD's exports carry no unit counts; the ACS 5+-unit share stands in. Download URLs and SHA-256 hashes: `data/raw/external/appraisal/manifest.tsv` (gitignored, with the files).

## Method

- **Burden:** DOE LEAD 2022 (Ma 2024, doi:10.25984/2504170). LEAD gives each tract's households in cells of income band × tenure × building age × building type × heating fuel, with summed income and energy spending. A tract's burden is summed energy spending over summed income. "Above 6%" counts low-income cells whose average burden is at or above 6%. LEAD reports cell averages, so this count is approximate.
- **Payoff:** each low-income household group's own LEAD electricity and gas spending, times ResStock's percentage saving for its county, housing type and heating fuel. The dollars therefore scale to what these households actually spend, and no price assumption is needed.
  - Where a county has fewer than 30 matching ResStock dwellings, the climate zone is used, and `sample_scope` in `per_dwelling_savings.csv` says so.
  - Percentage savings applied to spending that includes fixed charges slightly overstate bill savings.
- **Apartment properties:** HUD's Low-Income Housing Tax Credit database, 2024 release (revised 2026-05-28), placed in 2020 census tracts by location. Texas records run through properties placed in service in 2023 (9 that year; Texas reporting lags, while the national file reaches 2024). 155 Texas records have no coordinates and are left off the map; 558 are no longer monitored for LIHTC compliance, which does not say whether they are still affordable. huduser.gov does not serve the zip to scripts, so `LIHTCPUB.ZIP` is downloaded by hand to the path in `config.yaml` (gitignored); the pipeline reads `LIHTCPUB.xlsx` from it.
- **Transportation (a separate layer; home energy burden stays the headline):** HUD/DOT Location Affordability Index v3.
  - **What it is:** a model of household transportation cost (owning cars, driving, transit) for fixed household profiles, so tracts differ only by place. Two profiles are used: a family at 80% of Area Median Income (3 people, 1 commuter; 80% is LEAD's low-income line) and a single parent at 50% (3 people, 1 commuter).
  - **Vintage:** LAI v3's inputs are 2012-2016 ACS on 2010 tracts. They are carried to 2020 tracts through the Census 2010-2020 block relationship file, weighted by 2020 housing units. Every output names the vintage.
  - **Why not CNT's H+T Index:** it is current (2022 ACS), but its licence forbids redistribution, so it cannot go on a public map.
  - **"Home + transportation"** = low-income households' home energy burden (LEAD 2022) + the 80% AMI family's transportation share (LAI v3). The two parts describe different households and years; the figure is labelled that way wherever it appears.

## First results (central case)

| | Texas | NCTCOG (16 counties) |
|---|---:|---:|
| Households | 10.5 million | 2.83 million |
| Low-income households (≤ 80% AMI) | 4.17 million | 1.07 million |
| Their energy burden (summed spending over summed income) | 6.1% | 5.8% |
| Low-income households above 6% burden | about 2.0 million | about 473,000 |
| Weatherization payoff per low-income household | about $273/yr | about $318/yr |
| Heat pump payoff per low-income household | about $259/yr | about $306/yr |
| Tax-credit properties (low-income units) | 2,844 (259,000) | 616 (74,000) |
| Transportation share of income, family at 80% AMI (LAI v3, 2012-2016) | 25.2% | 22.6% |
| Same, single parent at 50% AMI | 37.4% | 33.1% |
| "Home + transportation", low-income households | 31.3% | 28.3% |

- **Counties with the most burdened low-income households:** Harris (302,000), Dallas (185,000), Tarrant (130,000), Bexar (125,000) and Hidalgo (83,000).
- **Where burden is highest:** rural West and East Texas and the Panhandle. The burdened households, though, are concentrated in the metros.
- **Transportation** is about four times home energy as a share of income. In NCTCOG it is lowest in Dallas County (20.9% for the 80% AMI family) and highest in Navarro, Erath and Palo Pinto (about 36%). Four Texas tracts with almost no homes have no LAI value.

## Limits

- Energy burden, SVI and the National Risk Index are by tract; block groups add housing characteristics and flood-zone shares, not burden. The apartment-complex layer covers Tarrant, Dallas and Johnson counties; unit counts only in Dallas.
- ResStock percentage savings are for average dwellings. The Green Warriors pilot shows measured savings can differ by season (see `tx-home-energy-upgrades`).
- No upgrade costs yet, so no payback period.

## Licence

MIT. Data: DOE LEAD (CC BY 4.0), HUD LIHTC and HUD/DOT Location Affordability Index v3 (public), Census TIGER and block relationship files (public), NREL ResStock (via `tx-home-energy-upgrades`).

## Contributions

Jones: Conceptualization, Methodology, Software, Formal analysis, Data curation, Validation, Resources, Visualization, Writing – original draft, Writing – review & editing, Supervision, Project administration.
AI tools: Claude Opus 5.5 (Anthropic) — wrote the code, gathered and checked the data sources, ran the analysis and drafted the documentation; directed and reviewed by Jones.
