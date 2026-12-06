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

\echo 'Advanced 1 | Recorded card-tip rate and time-weighted speed by fare type'
SELECT r.rate_code_name, sum(k.trip_count) AS trips,
       sum(k.recorded_tip_amount) / nullif(sum(k.eligible_fare_amount), 0) AS recorded_tip_rate,
       sum(k.tip_eligible_trip_count) AS tip_eligible_trips,
       3600.0 * sum(k.speed_distance_miles) / nullif(sum(k.speed_duration_seconds), 0) AS speed_mph,
       sum(k.speed_eligible_trip_count) AS speed_eligible_trips
FROM olap_monthly_zone_kpi k
JOIN dim_rate_code r ON r.rate_code_key = k.rate_code_key
GROUP BY r.rate_code_name
ORDER BY r.rate_code_name;

\echo 'Advanced 2 and 3 | May versus June, volume and revenue-per-trip effects'
WITH monthly AS (
    SELECT m.month_key,
           coalesce(sum(d.trip_count), 0) AS trips, coalesce(sum(d.total_revenue), 0) AS revenue,
           sum(d.total_revenue) / nullif(sum(d.trip_count), 0) AS revenue_per_trip
    FROM dim_month m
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

\echo 'Advanced 2 and 3 | Rate mix and observed fare components, May and June'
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
