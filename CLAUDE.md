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

**Four-axes answers (standard Part 2c):** actively developed, one writer
for now, not in a syncing folder, published to `sear-labs` (private).
