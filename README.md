# tx-energy-burden-screen

Where in Texas home energy upgrades would help low-income households most. For every census tract in all 254 counties, and every tax-credit apartment property, it reports energy burden and the dollar payoff of weatherization or a heat pump. A section covers the 16 NCTCOG counties. Built for TEPRI's Texas Energy Innovation Fund (multifamily a priority; Dallas, Tarrant and Johnson eligible) and similar programs.

Tool #5 of the North Texas screening tools. Status: **0.2.0, statewide with an NCTCOG section.**

## Run

    pip install -e ".[pipeline,dev]"    # the pipeline extra installs the private sear-labs/tx-home-energy-upgrades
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
  - tax-credit properties and units in the tract.
- **`lihtc_properties.csv`:** each HUD tax-credit property in Texas (2,824) with units, low-income units, year placed in service, targeting fields, its tract, and the tract's burden and payoff. Contact names and phone numbers are never read.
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

## Method

- **Burden:** DOE LEAD 2022 (Ma 2024, doi:10.25984/2504170). LEAD gives each tract's households in cells of income band × tenure × building age × building type × heating fuel, with summed income and energy spending. A tract's burden is summed energy spending over summed income. "Above 6%" counts low-income cells whose average burden is at or above 6%. LEAD reports cell averages, so this count is approximate.
- **Payoff:** each low-income household group's own LEAD electricity and gas spending, times ResStock's percentage saving for its county, housing type and heating fuel. The dollars therefore scale to what these households actually spend, and no price assumption is needed.
  - Where a county has fewer than 30 matching ResStock dwellings, the climate zone is used, and `sample_scope` in `per_dwelling_savings.csv` says so.
  - Percentage savings applied to spending that includes fixed charges slightly overstate bill savings.
- **Apartment properties:** HUD's Low-Income Housing Tax Credit database (HUD eGIS service), placed in 2020 census tracts by location.

## First results (central case)

| | Texas | NCTCOG (16 counties) |
|---|---:|---:|
| Households | 10.5 million | 2.83 million |
| Low-income households (≤ 80% AMI) | 4.17 million | 1.07 million |
| Their average energy burden | 6.3% | 5.9% |
| Low-income households above 6% burden | about 2.0 million | about 473,000 |
| Weatherization payoff per low-income household | about $273/yr | about $318/yr |
| Heat pump payoff per low-income household | about $259/yr | about $306/yr |
| Tax-credit properties (low-income units) | 2,824 (254,000) | 605 (71,000) |

- **Counties with the most burdened low-income households:** Harris (302,000), Dallas (185,000), Tarrant (130,000), Bexar (125,000) and Hidalgo (83,000).
- **Where burden is highest:** rural West and East Texas and the Panhandle. The burdened households, though, are concentrated in the metros.

## Limits

- Tracts, not block groups. Block groups, and an apartment-complex layer from appraisal-district parcels, are next.
- ResStock percentage savings are for average dwellings. The Green Warriors pilot shows measured savings can differ by season (see `tx-home-energy-upgrades`).
- No upgrade costs yet, so no payback period.

## Licence

MIT. Data: DOE LEAD (CC BY 4.0), HUD LIHTC (public), Census TIGER (public), NREL ResStock (via `tx-home-energy-upgrades`).
