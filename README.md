# tx-energy-burden-screen

Where in Dallas, Tarrant and Johnson counties home energy upgrades would help low-income households most. For every census tract and tax-credit apartment property, it reports energy burden and the dollar payoff of weatherization or a heat pump. Built for TEPRI's Texas Energy Innovation Fund (multifamily a priority; Dallas, Tarrant and Johnson eligible) and similar programs.

Tool #5 of the North Texas screening tools. Status: **0.1.0, first version.**

## Run

    pip install -e ".[pipeline,dev]"    # the pipeline extra installs the private sear-labs/tx-measure-savings
    python scripts/run_all.py

Counties, thresholds and measures are in `config.yaml`.

## What it reports

`results/tables/` (committed deliberately, standard Part 1 rule 5):
- **`tracts.csv`:** one row per tract (1,129), sorted by the number of low-income households above 6% energy burden. Columns:
  - households and low-income households (at or below 80% of Area Median Income);
  - energy burden for all and for low-income households;
  - low-income households above 6%;
  - low-income energy cost per household;
  - renter, 5+-unit apartment, pre-1980 and electric-heat shares;
  - payoff per low-income household and in total, for each measure;
  - tax-credit properties and units in the tract.
- **`lihtc_properties.csv`:** each HUD tax-credit property in the three counties (444) with units, low-income units, year placed in service, targeting fields, its tract, and the tract's burden and payoff. Contact names and phone numbers are never read.
- **`per_dwelling_savings.csv`:** ResStock percentage savings by county, housing type, heating fuel and measure, from `tx-measure-savings`.
- **`summary.json`:** headline numbers.

`results/figures/tract_maps.png`: low-income energy burden, low-income households above 6% (with tax-credit properties as dots), and weatherization payoff.

## Method

- **Burden:** DOE LEAD 2022 (Ma 2024, doi:10.25984/2504170). LEAD gives each tract's households in cells of income band × tenure × building age × building type × heating fuel, with summed income and energy spending. A tract's burden is summed energy spending over summed income. "Above 6%" counts low-income cells whose average burden is at or above 6%. LEAD reports cell averages, so this count is approximate.
- **Payoff:** each low-income household group's own LEAD electricity and gas spending, times ResStock's percentage saving for its county, housing type and heating fuel. The dollars therefore scale to what these households actually spend, and no price assumption is needed.
  - Where a county has fewer than 30 matching ResStock dwellings, the climate zone is used, and `sample_scope` in `per_dwelling_savings.csv` says so.
  - Percentage savings applied to spending that includes fixed charges slightly overstate bill savings.
- **Apartment properties:** HUD's Low-Income Housing Tax Credit database (HUD eGIS service), placed in 2020 census tracts by location.

## First results (central case)

- **Low-income households:** 752,000 of 1.78 million households (42%). Their average energy burden is 5.7%, against 2.3% for all households.
- **Above 6% burden:** about 326,000 low-income households: 185,000 in Dallas County, 130,000 in Tarrant, 12,000 in Johnson.
- **Payoff per low-income household:** weatherization about $320 a year on average, a heat pump about $294.
- **Tax-credit properties:** 444, with 57,000 low-income units.

## Limits

- Tracts, not block groups. Block groups, and an apartment-complex layer from appraisal-district parcels, are next.
- ResStock percentage savings are for average dwellings. The Green Warriors pilot shows measured savings can differ by season (see `tx-measure-savings`).
- No upgrade costs yet, so no payback period.

## Licence

MIT. Data: DOE LEAD (CC BY 4.0), HUD LIHTC (public), Census TIGER (public), NREL ResStock (via `tx-measure-savings`).
