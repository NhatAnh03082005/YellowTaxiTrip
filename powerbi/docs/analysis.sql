-- Historical demo queries, with weighted MR1 metrics and a demo snapshot.
-- For Full24 acceptance use ../../olap/queries/analysis.sql with -v snapshot=...
BEGIN READ ONLY;
SET LOCAL search_path TO olap_run_20261207t055711_1328c03e80, public;
-- B1/B8: pickup population, never full-file count or pickup+dropoff sum.
SELECT d.calendar_year,d.calendar_month,sum(f.trip_count) trips,
 sum(f.passenger_count) passengers,sum(f.total_revenue) revenue,
 sum(f.total_revenue)/nullif(sum(f.trip_count),0) revenue_per_trip,
 sum(f.passenger_eligible_trip_count)::numeric/nullif(sum(f.trip_count),0) passenger_coverage
FROM olap_daily_kpi f JOIN dim_date d ON d.date_key=f.pickup_date_key
GROUP BY 1,2 ORDER BY 1,2;
-- B2/B6/A5b: daily and hourly revenue with borough and vendor filters supported.
SELECT d.full_date,f.pickup_hour,z.borough,v.vendor_name,
 sum(f.trip_count) trips,sum(f.total_revenue) revenue
FROM olap_hourly_revenue f JOIN dim_date d ON d.date_key=f.pickup_date_key
JOIN dim_zone z ON z.zone_key=f.pickup_zone_key
JOIN dim_vendor v USING(vendor_key)
GROUP BY 1,2,3,4 ORDER BY 1,2,3,4;
-- B3: payment by borough and business pickup month, not source-file month.
SELECT pickup_month_key,z.borough,p.payment_type_name,sum(trip_count) trips
FROM olap_monthly_zone_kpi f JOIN dim_zone z ON z.zone_key=f.pickup_zone_key
JOIN dim_payment_type p USING(payment_type_key)
GROUP BY 1,2,3 ORDER BY 1,2,3;
-- B4: distinct event roles and their own dates. Includes Unknown members.
SELECT f.event_role,d.calendar_month,d.iso_day_of_week,f.event_hour,
 sum(f.trip_count) events
FROM olap_event_activity f JOIN dim_date d ON d.date_key=f.event_date_key
GROUP BY 1,2,3,4 ORDER BY 1,2,3,4;
-- B5: no vendor/payment/zone filters at this aggregate grain.
SELECT pickup_month_key,passenger_group,r.rate_code_name,distance_band,
 pickup_time_band,sum(trip_count) trips
FROM olap_passenger_profile f JOIN dim_rate_code r USING(rate_code_key)
GROUP BY 1,2,3,4,5 ORDER BY 1,2,3,4,5;
-- B7: example N=10; deterministic directed zone-key tie break.
WITH routes AS (
 SELECT pickup_zone_key,dropoff_zone_key,sum(trip_count) trips,sum(total_revenue) revenue
 FROM olap_monthly_route_kpi GROUP BY 1,2
)
SELECT *,row_number() OVER(ORDER BY trips DESC,pickup_zone_key,dropoff_zone_key) route_rank
FROM routes ORDER BY trips DESC,pickup_zone_key,dropoff_zone_key LIMIT 10;
-- A1: ratios of eligible sums, not averages of aggregate ratios.
SELECT r.rate_code_name,sum(recorded_tip_amount)/nullif(sum(eligible_fare_amount),0) recorded_card_tip_rate,
 3600*sum(speed_distance_miles)/nullif(sum(speed_duration_seconds),0) speed_mph,
 sum(tip_eligible_trip_count) tip_eligible,sum(speed_eligible_trip_count) speed_eligible
FROM olap_monthly_zone_kpi f JOIN dim_rate_code r USING(rate_code_key)
GROUP BY 1 ORDER BY 1;
-- A2/A3/A4: exact previous calendar month, additive volume/RPT identity.
WITH m AS (
 SELECT make_date(pickup_month_key/100,pickup_month_key%100,1) AS reporting_month,
 sum(trip_count) n,sum(total_revenue) revenue
 FROM olap_monthly_zone_kpi GROUP BY 1
), c AS (
 SELECT a.*,b.n prior_n,b.revenue prior_revenue,
 a.revenue/nullif(a.n,0) rpt,b.revenue/nullif(b.n,0) prior_rpt,
 y.revenue yoy_revenue,y.n yoy_n
 FROM m a LEFT JOIN m b ON b.reporting_month=a.reporting_month-interval '1 month'
 LEFT JOIN m y ON y.reporting_month=a.reporting_month-interval '1 year'
)
SELECT *,revenue-prior_revenue revenue_delta,
 (n-prior_n)*prior_rpt volume_contribution,
 n*(rpt-prior_rpt) rpt_contribution,
 (revenue-prior_revenue)/nullif(prior_revenue,0) revenue_mom,
 (revenue-yoy_revenue)/nullif(yoy_revenue,0) revenue_yoy,
 revenue/extract(day FROM reporting_month+interval '1 month'-interval '1 day') revenue_per_day
FROM c ORDER BY reporting_month;
-- A5a: map coverage must include nonpolygon population explicitly.
SELECT event_role,CASE WHEN z.location_id BETWEEN 1 AND 263 THEN 'Polygon' ELSE 'No polygon' END geometry_coverage,
 sum(trip_count) events
FROM olap_event_activity f JOIN dim_zone z ON z.zone_key=f.event_zone_key
GROUP BY 1,2 ORDER BY 1,2;
-- Cross-aggregate parity. Event roles excluded from unique-trip summation.
SELECT 'daily' source,sum(trip_count) trips,sum(total_revenue) revenue FROM olap_daily_kpi
UNION ALL SELECT 'monthly',sum(trip_count),sum(total_revenue) FROM olap_monthly_zone_kpi
UNION ALL SELECT 'hourly',sum(trip_count),sum(total_revenue) FROM olap_hourly_revenue
UNION ALL SELECT 'routes',sum(trip_count),sum(total_revenue) FROM olap_monthly_route_kpi
UNION ALL SELECT 'profile',sum(trip_count),sum(total_revenue) FROM olap_passenger_profile;
SELECT sum(fact_trip_count) fact,sum(pickup_in_period_trip_count) pickup_in,
 sum(pickup_outside_period_trip_count) pickup_out,
 sum(dropoff_in_period_trip_count) dropoff_in,
 sum(dropoff_outside_period_trip_count) dropoff_out FROM olap_source_file_coverage;
ROLLBACK;
