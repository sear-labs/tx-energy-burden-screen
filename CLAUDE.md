# tx-energy-burden-screen conventions

The portable standard governs this repo. Read it before working here:
https://github.com/sear-labs/code-standard    canonical - same from any machine

# Part 11 - This project specifically

**Archetype A** (batch pipeline). Tool #5 of the North Texas screening tools
(Jones, 2026-12-07): neighbourhood and multifamily targeting for TEPRI's Texas
Energy Innovation Fund (Dallas, Tarrant, Johnson; rolling to 2027-03-19).
**Statewide (all 254 counties, tract level) with an NCTCOG 16-county section**
(Jones, 2026-12-07); the appraisal-parcel apartment layer goes county by
county, NCTCOG first. Demo on erickjonesphd.com planned for 2026-12-10 with
the Website erickjonesphd.com chat.
Imports `tx-home-energy-upgrades` (#3) for percentage savings.

**Decisions:**

- Payoff = LEAD spending of each low-income household group x ResStock
  percentage saving; no price assumption (ResStock average-home kWh at average
  prices overstated low-income payoff by about 40%).
- Rank by the number of low-income households above 6% burden, with payoff as
  its own column. No weighted composite score (the retired DFW v1 priority
  score is the cautionary example).
- Never read or write LIHTC contact names or phone numbers. Appraisal parcel
  data, when added, stays local and is published only as aggregates.
- The public demo (erickjonesphd.com, planned with that chat) shows tract
  aggregates only.

**Upgrades (Jones, 2026-12-07: no freeze; "update with the new stuff as it
comes in". Send each data change to the website chat with the commit hash and
headline numbers; publishing needs Jones's "push and merge" there):**

- Tax-credit properties as points with their own numbers; city and ZIP search.
- Neighbourhood selections for Fort Worth (CFW Neighborhood Organizations,
  CC BY 4.0), Dallas (Neighborhood Associations and HOA_NA_Public; no licence
  stated) and Arlington (Neighborhoods). Jones: "use them with credit", no need
  to ask the cities; credit each city on the demo and in the sources. Arlington's
  layer has contact fields: read only the name and type columns. Overlapping
  boundaries stay separate selections. Apportion tract values by 2020 blocks
  (occupied housing units, PL 94-171); burden = summed spending / summed
  income; a neighbourhood inside one tract is labelled as that tract's numbers.
- Home energy burden stays the headline ("agree, keep home burden as the
  headline"). Transportation is a separate layer plus a labelled "home +
  transportation" view. **Source: HUD/DOT LAI v3** (Jones, 2026-12-07), not
  CNT H+T: H+T's licence bars redistribution. LAI v3 is 2012-2016 ACS on 2010
  tracts, crosswalked to 2020 tracts by block housing units; label the vintage.
  Cylinder propane goes in the #3 calculator as a user input, not here.
- **Block groups** (Jones, 2026-12-08, moved up from the week of Dec 14):
  10 DFW core counties. No block-group burden (LEAD is tract-level): a block
  group shows its tract's, labelled so. ACS 2020-2024 housing shares carry
  MOEs and are withheld above 20 points (caution above 10). Appraisal
  apartments are block-group totals only, never property rows: Tarrant (TAD),
  Dallas (DCAD) and Johnson (JCAD), the last two downloaded 2026-12-08 with
  Jones's OK. Owner files (DCAD ACCOUNT_INFO, MULTI_OWNER, APPLIED_STD_EXEMPT;
  JCAD externalnal's name/mail/agent columns) are never read. TAD's export has
  the NoOfUnits label but no value: do not try to derive units from it.

**Four-axes answers (standard Part 2c):** actively developed, one writer
for now, not in a syncing folder, published to `sear-labs` (public since 2026-12-07, Jones: "push the tools public"; full history checked first).
