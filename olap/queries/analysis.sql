\set ON_ERROR_STOP on
\if :{?snapshot}
\else
  \echo Supply the verified reporting schema with -v snapshot=olap_run_...
  \quit
\endif
\if :{?sample_month}
\else
  \set sample_month 202406
\endif
\if :{?top_n}
\else
  \set top_n 10
\endif
\if :{?stable_share}
\else
  \set stable_share 0.02
\endif

BEGIN READ ONLY;
SET LOCAL search_path TO :"snapshot", pg_catalog;

\echo '1 | Trips and passengers by pickup year, month and date (ROLLUP)'
SELECT d.calendar_year, d.calendar_month, d.full_date,
       grouping(d.calendar_year, d.calendar_month, d.full_date) AS subtotal_mask,
       sum(k.trip_count) AS trips,
       sum(k.passenger_count) AS passengers,
       sum(k.passenger_eligible_trip_count) AS eligible_trips
FROM olap_daily_kpi k
JOIN dim_date d ON d.date_key = k.pickup_date_key
GROUP BY ROLLUP(d.calendar_year, d.calendar_month, d.full_date)
ORDER BY d.calendar_year NULLS LAST, d.calendar_month NULLS LAST, d.full_date NULLS LAST;

\echo '2 | Revenue by pickup borough, vendor and hour in the selected month (dice)'
SELECT d.full_date, h.pickup_hour, z.borough, v.vendor_name,
       sum(h.total_revenue) AS revenue_usd
FROM olap_hourly_revenue h
JOIN dim_date d ON d.date_key = h.pickup_date_key
JOIN dim_zone z ON z.zone_key = h.pickup_zone_key
JOIN dim_vendor v ON v.vendor_key = h.vendor_key
WHERE h.pickup_date_key / 100 = :'sample_month'::integer
GROUP BY d.full_date, h.pickup_hour, z.borough, v.vendor_name
ORDER BY d.full_date, h.pickup_hour, z.borough, v.vendor_name;

\echo '2 | Borough and vendor CUBE example for a single month'
SELECT z.borough, v.vendor_name,
       grouping(z.borough, v.vendor_name) AS subtotal_mask, sum(k.total_revenue) AS revenue_usd
FROM olap_monthly_zone_kpi k
JOIN dim_zone z ON z.zone_key = k.pickup_zone_key
JOIN dim_vendor v ON v.vendor_key = k.vendor_key
WHERE k.pickup_month_key = :'sample_month'::integer
GROUP BY CUBE(z.borough, v.vendor_name)
ORDER BY subtotal_mask, z.borough, v.vendor_name;

\echo '3 | Payment mix by pickup borough and month'
SELECT k.pickup_month_key, z.borough, p.payment_type_name, sum(k.trip_count) AS trips
FROM olap_monthly_zone_kpi k
JOIN dim_zone z ON z.zone_key = k.pickup_zone_key
JOIN dim_payment_type p ON p.payment_type_key = k.payment_type_key
GROUP BY k.pickup_month_key, z.borough, p.payment_type_name
ORDER BY k.pickup_month_key, z.borough, p.payment_type_name;

\echo '4 | Pickup/dropoff activity by event hour, time band, weekday or month'
SELECT a.event_role, a.event_hour, h.time_band, d.iso_day_of_week, a.event_date_key / 100 AS event_month_key,
       grouping(a.event_hour, h.time_band, d.iso_day_of_week, a.event_date_key / 100) AS grouping_mask,
       sum(a.trip_count) AS events
FROM olap_event_activity a
JOIN dim_date d ON d.date_key = a.event_date_key
JOIN dim_hour h ON h.hour_of_day = a.event_hour
GROUP BY a.event_role,
         GROUPING SETS ((a.event_hour), (h.time_band), (d.iso_day_of_week), (a.event_date_key / 100))
ORDER BY a.event_role, grouping_mask, a.event_hour, h.time_band, d.iso_day_of_week, event_month_key;

\echo '5 | Passenger group by rate and distance'
SELECT k.pickup_month_key, r.rate_code_name, k.passenger_group, k.distance_band, sum(k.trip_count) AS trips
FROM olap_passenger_profile k
JOIN dim_rate_code r ON r.rate_code_key = k.rate_code_key
GROUP BY k.pickup_month_key, r.rate_code_name, k.passenger_group, k.distance_band
ORDER BY k.pickup_month_key, r.rate_code_name, k.passenger_group, k.distance_band;

\echo '6 | Activity by event borough and role'
SELECT a.event_date_key / 100 AS event_month_key, a.event_role, z.borough, sum(a.trip_count) AS events
FROM olap_event_activity a
JOIN dim_zone z ON z.zone_key = a.event_zone_key
GROUP BY a.event_date_key / 100, a.event_role, z.borough
ORDER BY event_month_key, a.event_role, z.borough;

\echo '7 | Top directed pickup-to-dropoff routes in the selected month'
WITH routes AS (
    SELECT pickup_zone_key, dropoff_zone_key, sum(trip_count) AS trips
    FROM olap_monthly_route_kpi
    WHERE pickup_month_key = :'sample_month'::integer
    GROUP BY pickup_zone_key, dropoff_zone_key
)
SELECT pu.location_id AS pickup_location_id, pu.zone_name AS pickup_zone,
       d.location_id AS dropoff_location_id, d.zone_name AS dropoff_zone, routes.trips
FROM routes
JOIN dim_zone pu ON pu.zone_key = routes.pickup_zone_key
JOIN dim_zone d ON d.zone_key = routes.dropoff_zone_key
ORDER BY trips DESC, routes.pickup_zone_key, routes.dropoff_zone_key
LIMIT greatest(0, :'top_n'::integer);

\echo '8 | Total eligible revenue for the published pickup calendar scope'
SELECT sum(total_revenue) AS revenue_usd, sum(revenue_eligible_trip_count) AS eligible_trips
FROM olap_daily_kpi;

SELECT to_regclass('olap.v_mr1_trip_components') IS NOT NULL AS mr1_companion_installed \gset
\if :mr1_companion_installed
\echo 'Advanced 1 | Arithmetic average of eligible trip tip rates and speeds by fare type'
SELECT r.rate_code_name, sum(k.trip_count) AS trips,
       sum(m.trip_tip_rate_sum) / nullif(sum(m.trip_tip_rate_count), 0) AS average_trip_tip_rate,
       sum(m.trip_tip_rate_count) AS tip_eligible_trips,
       sum(m.trip_speed_mph_sum) / nullif(sum(m.trip_speed_count), 0) AS average_trip_speed_mph,
       sum(m.trip_speed_count) AS speed_eligible_trips
FROM olap_monthly_zone_kpi k
JOIN dim_rate_code r ON r.rate_code_key = k.rate_code_key
LEFT JOIN (SELECT * FROM olap.v_mr1_trip_components WHERE snapshot_schema = :'snapshot') m
  ON (m.pickup_month_key, m.pickup_zone_key, m.vendor_key, m.payment_type_key, m.rate_code_key)
   = (k.pickup_month_key, k.pickup_zone_key, k.vendor_key, k.payment_type_key, k.rate_code_key)
GROUP BY r.rate_code_name
ORDER BY r.rate_code_name;
\else
\echo 'Advanced 1 | Weighted metrics for a deployment without MR1 trip components'
SELECT r.rate_code_name, sum(k.trip_count) AS trips,
       sum(k.recorded_tip_amount) / nullif(sum(k.eligible_fare_amount), 0) AS recorded_tip_rate,
       sum(k.tip_eligible_trip_count) AS tip_eligible_trips,
       3600.0 * sum(k.speed_distance_miles) / nullif(sum(k.speed_duration_seconds), 0) AS speed_mph,
       sum(k.speed_eligible_trip_count) AS speed_eligible_trips
FROM olap_monthly_zone_kpi k
JOIN dim_rate_code r ON r.rate_code_key = k.rate_code_key
GROUP BY r.rate_code_name
ORDER BY r.rate_code_name;
\endif

\echo 'Advanced 2 | May versus June, volume and revenue-per-trip effects'
WITH monthly AS (
    SELECT m.month_key,
           coalesce(sum(d.trip_count), 0) AS trips, coalesce(sum(d.total_revenue), 0) AS revenue,
           sum(d.total_revenue) / nullif(sum(d.trip_count), 0) AS revenue_per_trip
    FROM dim_month m
    JOIN (SELECT DISTINCT source_year_month FROM olap_source_file_coverage) c
      ON c.source_year_month = m.month_label
    LEFT JOIN olap_daily_kpi d ON d.pickup_date_key / 100 = m.month_key
    WHERE m.calendar_month IN (5, 6)
    GROUP BY m.month_key
)
SELECT june.month_key / 100 AS calendar_year, may.trips AS may_trips, june.trips AS june_trips,
       may.revenue AS may_usd, june.revenue AS june_usd,
       june.revenue - may.revenue AS change_usd,
       may.revenue / 31 AS may_usd_per_day, june.revenue / 30 AS june_usd_per_day,
       may.revenue_per_trip, june.revenue_per_trip,
       (june.trips - may.trips) / nullif(may.trips::numeric, 0) AS trip_change_share,
       (june.trips - may.trips) * may.revenue_per_trip AS volume_effect_usd,
       june.trips * (june.revenue_per_trip - may.revenue_per_trip) AS revenue_per_trip_effect_usd,
       abs((june.trips - may.trips) / nullif(may.trips::numeric, 0)) <= :'stable_share'::numeric
         AND june.revenue > may.revenue AS matches_stable_volume_scenario
FROM monthly june
JOIN monthly may ON may.month_key = june.month_key - 1
WHERE june.month_key % 100 = 6
ORDER BY calendar_year;

\echo 'Advanced 2 | Rate mix and observed fare components, May and June'
WITH by_rate AS (
    SELECT pickup_month_key, rate_code_key,
           sum(trip_count) AS trips, sum(total_revenue) AS revenue,
           sum(fare_amount_sum) AS fare, sum(tip_amount_sum) AS tip,
           sum(tolls_amount_sum) AS tolls, sum(cbd_congestion_fee_sum) AS cbd_fee,
           sum(cbd_congestion_fee_observed_count) AS cbd_observed_trips,
           sum(component_difference_sum) AS reported_minus_components,
           sum(component_reconcilable_trip_count) AS component_reconcilable_trips
    FROM olap_monthly_zone_kpi
    WHERE pickup_month_key % 100 IN (5, 6)
    GROUP BY pickup_month_key, rate_code_key
)
SELECT k.pickup_month_key, r.rate_code_name, k.trips,
       k.trips / nullif(sum(k.trips) OVER (PARTITION BY k.pickup_month_key), 0) AS trip_share,
       k.revenue / nullif(k.trips, 0) AS revenue_per_trip,
       k.fare, k.tip, k.tolls,
       CASE WHEN k.cbd_observed_trips > 0 THEN k.cbd_fee END AS observed_cbd_fee,
       k.cbd_observed_trips, k.reported_minus_components, k.component_reconcilable_trips
FROM by_rate k
JOIN dim_rate_code r ON r.rate_code_key = k.rate_code_key
ORDER BY k.pickup_month_key, r.rate_code_name;

\echo 'Advanced 3 | Adjacent covered months with rising revenue and nearly stable trips'
WITH coverage AS (
    SELECT m.month_key, m.month_start
    FROM dim_month m
    WHERE EXISTS (
        SELECT 1 FROM olap_source_file_coverage c WHERE c.source_year_month = m.month_label
    )
), monthly AS (
    SELECT c.month_key, c.month_start, coalesce(sum(d.trip_count), 0) AS trips,
           coalesce(sum(d.total_revenue), 0) AS revenue
    FROM coverage c
    LEFT JOIN olap_daily_kpi d ON d.pickup_date_key / 100 = c.month_key
    GROUP BY c.month_key, c.month_start
), pairs AS (
    SELECT b.month_key AS baseline_month, c.month_key AS comparison_month,
           b.trips AS baseline_trips, c.trips AS comparison_trips,
           b.revenue AS baseline_revenue, c.revenue AS comparison_revenue,
           b.revenue / nullif(b.trips, 0) AS baseline_revenue_per_trip,
           c.revenue / nullif(c.trips, 0) AS comparison_revenue_per_trip,
           (c.trips - b.trips) / nullif(b.trips, 0) AS trip_change_share
    FROM monthly b
    JOIN monthly c ON c.month_start = b.month_start + interval '1 month'
    WHERE b.trips > 0 AND c.trips > 0
      AND c.revenue > b.revenue
      AND abs((c.trips - b.trips) / nullif(b.trips, 0)) <= :'stable_share'::numeric
), rate_month AS (
    SELECT k.pickup_month_key, k.rate_code_key, sum(k.trip_count) AS trips,
           sum(k.total_revenue) AS revenue,
           sum(k.fare_amount_sum) AS fare, sum(k.fare_amount_observed_count) AS fare_observed,
           sum(k.tip_amount_sum) AS tip, sum(k.tip_amount_observed_count) AS tip_observed,
           sum(k.tolls_amount_sum) AS tolls, sum(k.tolls_amount_observed_count) AS tolls_observed,
           sum(k.extra_sum) AS extra, sum(k.extra_observed_count) AS extra_observed,
           sum(k.mta_tax_sum) AS mta_tax, sum(k.mta_tax_observed_count) AS mta_tax_observed,
           sum(k.improvement_surcharge_sum) AS improvement,
           sum(k.improvement_surcharge_observed_count) AS improvement_observed,
           sum(k.congestion_surcharge_sum) AS congestion,
           sum(k.congestion_surcharge_observed_count) AS congestion_observed,
           sum(k.airport_fee_sum) AS airport_fee, sum(k.airport_fee_observed_count) AS airport_fee_observed,
           sum(k.cbd_congestion_fee_sum) AS cbd,
           sum(k.cbd_congestion_fee_observed_count) AS cbd_observed
    FROM olap_monthly_zone_kpi k
    WHERE k.pickup_month_key IN (
        SELECT baseline_month FROM pairs UNION SELECT comparison_month FROM pairs
    )
    GROUP BY k.pickup_month_key, k.rate_code_key
), pair_rates AS (
    SELECT p.baseline_month, p.comparison_month, k.rate_code_key,
           coalesce(sum(k.trips) FILTER (WHERE k.pickup_month_key = p.baseline_month), 0)
               / p.baseline_trips AS baseline_share,
           coalesce(sum(k.trips) FILTER (WHERE k.pickup_month_key = p.comparison_month), 0)
               / p.comparison_trips AS comparison_share,
           max(k.revenue / nullif(k.trips, 0)) FILTER (WHERE k.pickup_month_key = p.baseline_month)
               AS baseline_rate_revenue_per_trip,
           max(k.revenue / nullif(k.trips, 0)) FILTER (WHERE k.pickup_month_key = p.comparison_month)
               AS comparison_rate_revenue_per_trip
    FROM pairs p
    JOIN rate_month k ON k.pickup_month_key IN (p.baseline_month, p.comparison_month)
    GROUP BY p.baseline_month, p.comparison_month, p.baseline_trips, p.comparison_trips, k.rate_code_key
), effects AS (
    -- A rate present in only one month carries its observed revenue/trip to
    -- the other side for the decomposition. Entry or exit is a mix effect.
    SELECT r.*,
           (comparison_share - baseline_share)
               * coalesce(baseline_rate_revenue_per_trip, comparison_rate_revenue_per_trip)
               AS mix_effect_per_trip,
           comparison_share * (
               coalesce(comparison_rate_revenue_per_trip, baseline_rate_revenue_per_trip)
               - coalesce(baseline_rate_revenue_per_trip, comparison_rate_revenue_per_trip)
           ) AS within_rate_effect_per_trip
    FROM pair_rates r
), scope AS (
    SELECT count(*) AS covered_month_count, min(month_start) AS first_covered_month,
           max(month_start) AS last_covered_month
    FROM coverage
)
SELECT CASE WHEN p.baseline_month IS NULL THEN 'NO_MATCHING_PAIR' ELSE 'MATCH' END AS result,
       s.covered_month_count, s.first_covered_month, s.last_covered_month,
       :'stable_share'::numeric AS stable_trip_threshold,
       p.baseline_month, p.comparison_month, p.baseline_trips, p.comparison_trips,
       p.trip_change_share, p.baseline_revenue, p.comparison_revenue,
       p.comparison_revenue - p.baseline_revenue AS revenue_change,
       p.baseline_revenue_per_trip, p.comparison_revenue_per_trip,
       (p.comparison_trips - p.baseline_trips) * p.baseline_revenue_per_trip AS volume_effect,
       p.comparison_trips * (p.comparison_revenue_per_trip - p.baseline_revenue_per_trip)
           AS revenue_per_trip_effect,
       sum(e.mix_effect_per_trip) OVER (PARTITION BY p.baseline_month, p.comparison_month)
           AS pair_mix_effect_per_trip,
       sum(e.within_rate_effect_per_trip) OVER (PARTITION BY p.baseline_month, p.comparison_month)
           AS pair_within_rate_effect_per_trip,
       p.comparison_revenue_per_trip - p.baseline_revenue_per_trip
           - sum(e.mix_effect_per_trip + e.within_rate_effect_per_trip)
               OVER (PARTITION BY p.baseline_month, p.comparison_month) AS decomposition_residual_per_trip,
       e.rate_code_key, r.rate_code_name, e.baseline_share, e.comparison_share,
       e.baseline_rate_revenue_per_trip, e.comparison_rate_revenue_per_trip,
       e.mix_effect_per_trip, e.within_rate_effect_per_trip,
       components.baseline_components, components.comparison_components
FROM scope s
LEFT JOIN pairs p ON true
LEFT JOIN effects e USING (baseline_month, comparison_month)
LEFT JOIN dim_rate_code r USING (rate_code_key)
LEFT JOIN rate_month b ON b.pickup_month_key = p.baseline_month AND b.rate_code_key = e.rate_code_key
LEFT JOIN rate_month c ON c.pickup_month_key = p.comparison_month AND c.rate_code_key = e.rate_code_key
LEFT JOIN LATERAL (
    -- Component averages use the count that recorded each amount. JSON keeps
    -- the observed counts with the averages and preserves absent amounts.
    SELECT jsonb_object_agg(name, jsonb_build_object(
               'amount_per_trip', CASE WHEN base_observed > 0 THEN base_total / nullif(b.trips, 0) END,
               'amount_per_observed_trip', base_total / nullif(base_observed, 0),
               'observed_trips', coalesce(base_observed, 0))) AS baseline_components,
           jsonb_object_agg(name, jsonb_build_object(
               'amount_per_trip', CASE WHEN next_observed > 0 THEN next_total / nullif(c.trips, 0) END,
               'amount_per_observed_trip', next_total / nullif(next_observed, 0),
               'observed_trips', coalesce(next_observed, 0))) AS comparison_components
    FROM (VALUES
        ('fare', b.fare, b.fare_observed, c.fare, c.fare_observed),
        ('tip', b.tip, b.tip_observed, c.tip, c.tip_observed),
        ('tolls', b.tolls, b.tolls_observed, c.tolls, c.tolls_observed),
        ('extra', b.extra, b.extra_observed, c.extra, c.extra_observed),
        ('mta_tax', b.mta_tax, b.mta_tax_observed, c.mta_tax, c.mta_tax_observed),
        ('improvement_surcharge', b.improvement, b.improvement_observed, c.improvement, c.improvement_observed),
        ('congestion_surcharge', b.congestion, b.congestion_observed, c.congestion, c.congestion_observed),
        ('airport_fee', b.airport_fee, b.airport_fee_observed, c.airport_fee, c.airport_fee_observed),
        ('cbd_congestion_fee', b.cbd, b.cbd_observed, c.cbd, c.cbd_observed)
    ) amounts(name, base_total, base_observed, next_total, next_observed)
) components ON e.rate_code_key IS NOT NULL
ORDER BY p.baseline_month, p.comparison_month, e.rate_code_key;

\echo 'Advanced 4 | Calendar MoM and YoY, missing comparison months remain NULL'
WITH coverage AS (
    SELECT DISTINCT to_date(source_year_month || '-01', 'YYYY-MM-DD') AS month_start
    FROM olap_source_file_coverage
), monthly AS (
    SELECT c.month_start, coalesce(sum(d.total_revenue), 0) AS revenue,
           coalesce(sum(d.trip_count), 0) AS trips
    FROM coverage c
    LEFT JOIN olap_daily_kpi d ON d.pickup_date_key / 100 = to_char(c.month_start, 'YYYYMM')::integer
    GROUP BY c.month_start
)
SELECT a.month_start, a.revenue, a.trips,
       prev.revenue AS previous_month_revenue, prev.trips AS previous_month_trips,
       prior.revenue AS previous_year_same_month_revenue, prior.trips AS previous_year_same_month_trips,
       (a.revenue - prev.revenue) / nullif(prev.revenue, 0) AS revenue_mom,
       (a.trips - prev.trips) / nullif(prev.trips, 0) AS trips_mom,
       (a.revenue - prior.revenue) / nullif(prior.revenue, 0) AS revenue_yoy,
       (a.trips - prior.trips) / nullif(prior.trips, 0) AS trips_yoy
FROM monthly a
LEFT JOIN monthly prev ON prev.month_start = a.month_start - interval '1 month'
LEFT JOIN monthly prior ON prior.month_start = a.month_start - interval '1 year'
ORDER BY a.month_start;

\echo 'Advanced 4 | Calendar year comparison, requiring 12 covered months in each year'
WITH covered_months AS (
    SELECT m.month_key, m.calendar_year
    FROM dim_month m
    WHERE EXISTS (
        SELECT 1 FROM olap_source_file_coverage c WHERE c.source_year_month = m.month_label
    )
), monthly AS (
    SELECT m.month_key, m.calendar_year, coalesce(sum(d.total_revenue), 0) AS revenue,
           coalesce(sum(d.trip_count), 0) AS trips
    FROM covered_months m
    LEFT JOIN olap_daily_kpi d ON d.pickup_date_key / 100 = m.month_key
    GROUP BY m.month_key, m.calendar_year
), complete_years AS (
    SELECT calendar_year, sum(revenue) AS revenue, sum(trips) AS trips
    FROM monthly
    GROUP BY calendar_year
    HAVING count(*) = 12
), comparisons AS (
    SELECT a.calendar_year, b.calendar_year AS prior_year, a.revenue, b.revenue AS prior_revenue,
           a.trips, b.trips AS prior_trips
    FROM complete_years a
    JOIN complete_years b ON b.calendar_year = a.calendar_year - 1
)
SELECT CASE WHEN c.calendar_year IS NULL THEN 'NO_COMPLETE_YEAR_PAIR' ELSE 'COMPLETE' END AS result,
       c.calendar_year, c.prior_year, c.revenue, c.prior_revenue,
       c.revenue - c.prior_revenue AS revenue_yoy_difference,
       (c.revenue - c.prior_revenue) / nullif(c.prior_revenue, 0) AS revenue_yoy,
       c.trips, c.prior_trips, c.trips - c.prior_trips AS trips_yoy_difference,
       (c.trips - c.prior_trips) / nullif(c.prior_trips, 0) AS trips_yoy
FROM (SELECT 1) scope
LEFT JOIN comparisons c ON true
ORDER BY c.calendar_year;

\echo 'Advanced 5a | Map measures keyed by official LocationID, include the no-polygon count'
SELECT a.event_date_key / 100 AS event_month_key, a.event_role, z.location_id, z.zone_name,
       coalesce(z.location_id BETWEEN 1 AND 263, false) AS expected_reference_polygon,
       sum(a.trip_count) AS events
FROM olap_event_activity a
JOIN dim_zone z ON z.zone_key = a.event_zone_key
GROUP BY a.event_date_key / 100, a.event_role, z.location_id, z.zone_name
ORDER BY event_month_key, a.event_role, z.location_id;

\echo 'Advanced 5b | Borough revenue by month'
SELECT k.pickup_month_key, z.borough, sum(k.total_revenue) AS revenue_usd
FROM olap_monthly_zone_kpi k
JOIN dim_zone z ON z.zone_key = k.pickup_zone_key
GROUP BY k.pickup_month_key, z.borough
ORDER BY k.pickup_month_key, z.borough;

\echo 'Advanced 5b | Revenue trend by pickup time band and borough in the selected month'
SELECT z.borough, t.time_band, sum(h.total_revenue) AS revenue_usd
FROM olap_hourly_revenue h
JOIN dim_zone z ON z.zone_key = h.pickup_zone_key
JOIN dim_hour t ON t.hour_of_day = h.pickup_hour
WHERE h.pickup_date_key / 100 = :'sample_month'::integer
GROUP BY z.borough, t.time_band
ORDER BY z.borough, t.time_band;

ROLLBACK;
