# Assignment acceptance contract

Latest sidebar-only file: `reports/NYCYellowTaxi_SidebarCompact_Final_20261207.pbix`. All twelve page/question mappings are retained; navigation now occupies y=198..590 and clears the reserved artwork zone y=620..900. See evidence/sidebar_compact for all-page screenshots, source/embedded-content preservation checks and final clean-PBIX SQL-DAX parity (13/13 passed).

Latest refinement delivery is `reports/NYCYellowTaxi_Refined_20261207.pbix`. Twelve assignment pages and all measures remain; Overview's table shows Date plus KPIs, with Year/Quarter/Month/Date retained on the chart hierarchy. Passenger definitions now live in native table-header help; fixed column widths, readable headers and documented category/warning/signed-change formatting are inventoried in `evidence/ui_refinement2/table_widths.json`. All thirteen SQL-DAX cases passed on the clean-reopened refined PBIX. See FINAL_HANDOVER.md for exact business definitions, formatting thresholds and evidence.

Editable source: `../project/NYCYellowTaxi/NYCYellowTaxi.pbip`. Report resources, geometry and semantic-model definitions are included in the project. See `../README.md` for the latest PBIX path.

Visual revision 2026-12-07: the same twelve pages and question mappings below remain in force. No pages were consolidated because separate monthly, daily/hourly, event-role, route and independent comparison filters remain useful; sparse layouts were reflowed instead. All existing visual queries and semantic-model definition files are unchanged. The revised Desktop delivery is `reports/NYCYellowTaxi_UIRevision_20261207.pbix`; the prior final file is preserved. `evidence/ui_revision/` contains the before/after inventory, geometry checks, page screenshots, filter/reset and navigation state evidence, and clean-reopen evidence. Header slicers use a common right anchor at x=1558; body starts at y=108, with fixed 100px KPI cards and data below at y=224 on card pages. Essential coverage, recorded-tip and missing-fee caveats now appear in contextual titles or the Coverage & Audit indicator instead of footer strips.

All eight basic and five advanced questions have the following visual mapping. SQL analysis is retained in `analysis.sql`. The final pre-cleanup SQL-DAX run passed all 13 cases; generated test scripts, case outputs and screenshots were removed from this delivery at the user's request.

| Question | Working report page / visual | SQL–DAX acceptance case |
|---|---|---|
| B1 Trips and passengers by day, month, year | 01 Overview, native Calendar hierarchy and daily detail | B1_B8; Desktop monthly-to-daily drill tested |
| B2 Revenue by borough/vendor/date/hour/month/year | 02 Revenue & Payment and 03 Hourly Revenue; separate supported slicers | B2 filters May 15, 08:00, Manhattan, vendor 1; B6_A5b monthly geography |
| B3 Payment method trips by borough/month | 02 Payment trips by borough and month | B3, all 80 populated combinations |
| B4 Pickup/dropoff by hour/weekday/month/time band | 04 Pickup & Dropoff, four visuals and role slicer | B4, 672 combinations; role slicer tested and reset |
| B5 Passenger groups × rate × distance | 05 Passenger Profile, group/rate/distance detail, time bands, sourced definitions | B5, 115 group/rate/distance combinations |
| B6 Borough activity dashboard | 02/03/04/07 | B6_A5b and A5a; spatial borough filter tested |
| B7 Top N directed routes | 06 Directed Routes, N=1–50 (effective default 10), trips and revenue | B7 Top 10; Desktop N=5 and reset tested |
| B8 Total revenue | 01 Gross Accepted Revenue; 02 monthly revenue | B1_B8 and cross-aggregate SQL reconciliation |
| A1 Recorded tip rate and speed by rate | 10 Tip & Speed, two charts and eligible-population table | A1, eight rate members, including zero eligible tip denominator |
| A2 May versus June revenue and explanation | 09 Compare Two Months, arbitrary A/B selectors, volume/RPT identity and revenue/day | A2_A3; actual May–June selectors tested, then cleared |
| A3 Revenue/trips/RPT drivers | 09 decomposition, 02 vendor/rate filtering and 12 Money Diagnostics | A2_A3 and Money; no claim that trips are unchanged |
| A4 MoM/YoY | 08 Period Comparison; exact calendar shifts with coverage checks | A4 and Unloaded_period; missing prior periods return BLANK |
| A5 Spatial pickup/dropoff, borough-month revenue and hourly trend | 07 Spatial Activity, 02 borough-month detail, 03 hourly trend | A5a, B6_A5b and B2; polygon matching verified in Desktop |

## Filter and grain contract

| Page | Supported filters | Semantic restrictions |
|---|---|---|
| 01 | Full 2024–2025 Calendar | Daily aggregate supports no vendor/zone/payment filters |
| 02 | Pickup month, pickup borough, vendor, payment | Monthly Zone aggregate; rate available in model/diagnostics |
| 03 | Pickup date, pickup borough, vendor, hour time band | Hourly Revenue; no payment/passenger filter |
| 04 | Event month, event borough, event role, time band | Each role uses its own timestamp; never add roles as unique trips |
| 05 | Pickup month, rate, passenger group, distance band | No vendor/payment/zone filtering at this grain |
| 06 | Pickup month, pickup borough, dropoff borough, N | Directed pickup → dropoff; ties resolved by ordered zone keys |
| 07 | Event month, event borough | Separate pickup and dropoff choropleths; nonpolygon counters included |
| 08 | Calendar year/month | Every selected month and its shifted comparison month must have complete daily coverage. Totals with only some eligible pairs stay blank. |
| 09 | One baseline month and one comparison month | Independent selectors; unloaded periods stay BLANK; no saved demo selections |
| 10 | Pickup month, rate, pickup borough, vendor | Ratio of eligible sums; cash tips are incompletely recorded |
| 11 | Publication/file-version metadata | No unsupported ETL slicers or fabricated step-duration values |
| 12 | Pickup month, rate, vendor, payment | Money components retain observed counts and differences |

## Definitions and interpretation

Trips use SUM(trip_count), not COUNTROWS of aggregates. Revenue is Gross Accepted Revenue under the source DDS eligibility policy. Passenger totals sum eligible passenger_count and expose coverage in Overview detail. Tip rate is recorded_tip_amount / eligible_fare_amount. Speed is 3600 × speed_distance_miles / speed_duration_seconds. Ratios use sums, not averages of precomputed ratios.

For A→B, volume contribution = (N_B−N_A)×RPT_A; RPT contribution = N_B×(RPT_B−RPT_A). Their sum equals revenue change within floating-point tolerance. June versus May 2024: revenue fell $6,786,232.98 (6.35%), trips fell 5.09%, volume contribution −$5,439,092.80 and RPT contribution −$1,347,140.18. Revenue/day also fell, from $3,447,186.80 to $3,335,885.26. These are observed accounting contributions, not externally identified causal effects. The assignment's hypothetical unchanged-trip scenario is not asserted for this sample.

The model preserves Unknown/Not Applicable, TLC 264/265 and directed route keys. Geometry includes all 263 Taxi Zones in EPSG:4326; pickup 26,497 and dropoff 62,875 in-calendar events lack polygons and remain in totals. File Fact population is 7,135,797; visual pickup population is 7,135,768; visual dropoff population is 7,135,007. File audit retains the 29 pickup and 790 dropoff events outside the visible reporting calendar.

Vendor names follow the actual published dimension: vendor 2 is Curb Mobility, LLC. The report does not substitute an assumed historical VTS label.

## Limits and follow-up

The 07 December PBIX contains May/June 2024. The editable PBIP uses the configured reporting snapshot. The demo4 scope supports matched YoY checks for May and June 2025 against the same months in 2024. For the two-year submission, select the coordinator's accepted full24 ReportingSchema and check publication status and loaded months after refresh. Server, Database and ReportingSchema are Power Query parameters. Credentials remain local to Desktop.

Publication and immutable file-version audit are supported. The sixteen-table reporting snapshot does not expose batch/step duration or source/quarantine reconciliation metadata, so those are explicitly marked unavailable on page 11. Any new reporting views belong to a separately approved backend task; none were created here.

Earlier UI observations were development-only measurements, not isolated visual-render benchmarks or full24 performance acceptance.

The original template was inadvertently saved during initial exploration. No byte-identical backup was recovered. See `../README.md` for the delivery scope and limitations.
