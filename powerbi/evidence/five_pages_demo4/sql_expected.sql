\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL search_path TO :"snapshot", pg_catalog;
WITH monthly AS (
 SELECT pickup_date_key / 100 AS month_key,
        count(*) AS covered_days, sum(trip_count) AS trips,
        sum(passenger_count) AS passengers, sum(passenger_eligible_trip_count) AS passenger_eligible,
        sum(total_revenue) AS revenue
 FROM olap_daily_kpi GROUP BY 1
), comparisons AS (
 SELECT a.month_key AS month_a, b.month_key AS month_b, a.covered_days AS days_a, b.covered_days AS days_b,
        a.trips AS trips_a, b.trips AS trips_b, a.revenue AS revenue_a, b.revenue AS revenue_b,
        b.revenue-a.revenue AS revenue_delta, (b.trips-a.trips)/nullif(a.trips,0) AS trips_delta_share,
        a.revenue/nullif(a.covered_days,0) AS revenue_per_day_a,
        b.revenue/nullif(b.covered_days,0) AS revenue_per_day_b,
        (b.trips-a.trips)*(a.revenue/nullif(a.trips,0)) AS volume_effect,
        b.trips*(b.revenue/nullif(b.trips,0)-a.revenue/nullif(a.trips,0)) AS rpt_effect,
        b.trips>0 AND b.revenue>a.revenue AND abs((b.trips-a.trips)/nullif(a.trips,0))<=0.02 AS mr3_match
 FROM monthly a JOIN monthly b ON b.month_key=a.month_key+1
 WHERE a.month_key%100=5
), hourly AS (
 SELECT h.pickup_date_key / 100 AS month_key, dh.time_band, sum(h.total_revenue) AS revenue, sum(h.trip_count) AS trips
 FROM olap_hourly_revenue h JOIN dim_hour dh ON dh.hour_of_day=h.pickup_hour
 GROUP BY 1,2
), routes AS (
 SELECT pickup_zone_key,dropoff_zone_key,sum(trip_count) AS trips,sum(total_revenue) AS revenue
 FROM olap_monthly_route_kpi WHERE pickup_month_key=202406 GROUP BY 1,2
), route_rank AS (
 SELECT *,row_number() OVER(ORDER BY trips DESC,pickup_zone_key,dropoff_zone_key) AS rank FROM routes
), rate AS (
 SELECT r.rate_code_key,r.rate_code_name,sum(k.trip_count) AS trips,
        sum(recorded_tip_amount)/nullif(sum(eligible_fare_amount),0) AS tip_rate,
        sum(tip_eligible_trip_count) AS tip_eligible,
        3600.0*sum(speed_distance_miles)/nullif(sum(speed_duration_seconds),0) AS speed_mph,
        sum(speed_eligible_trip_count) AS speed_eligible
 FROM olap_monthly_zone_kpi k JOIN dim_rate_code r USING(rate_code_key) GROUP BY 1,2
), events AS (
 SELECT e.event_role,sum(e.trip_count) AS events,
        sum(e.trip_count) FILTER(WHERE z.location_id IS NULL OR z.location_id NOT BETWEEN 1 AND 263) AS no_polygon
 FROM olap_event_activity e JOIN dim_zone z ON z.zone_key=e.event_zone_key GROUP BY 1
), by_event_band AS (
 SELECT e.event_role,h.time_band,sum(e.trip_count) AS events
 FROM olap_event_activity e JOIN dim_hour h ON h.hour_of_day=e.event_hour GROUP BY 1,2
), profile AS (
 SELECT pickup_month_key,passenger_group,rate_code_key,distance_band,sum(trip_count) AS trips
 FROM olap_passenger_profile GROUP BY 1,2,3,4
), payment AS (
 SELECT k.pickup_month_key,z.borough,p.payment_type_name,sum(k.trip_count) AS trips
 FROM olap_monthly_zone_kpi k JOIN dim_zone z ON z.zone_key=k.pickup_zone_key
 JOIN dim_payment_type p USING(payment_type_key) GROUP BY 1,2,3
), geography AS (
 SELECT k.pickup_month_key/100 AS year,k.pickup_month_key,z.borough,v.vendor_name,sum(k.total_revenue) AS revenue
 FROM olap_monthly_zone_kpi k JOIN dim_zone z ON z.zone_key=k.pickup_zone_key
 JOIN dim_vendor v USING(vendor_key) GROUP BY 1,2,3,4
), sample_hour AS (
 SELECT h.pickup_date_key,h.pickup_hour,z.borough,v.vendor_name,sum(h.total_revenue) AS revenue,sum(h.trip_count) AS trips
 FROM olap_hourly_revenue h JOIN dim_zone z ON z.zone_key=h.pickup_zone_key
 JOIN dim_vendor v USING(vendor_key) WHERE h.pickup_date_key=20240515 AND h.pickup_hour=8 GROUP BY 1,2,3,4
), calendar_compare AS (
 SELECT m.*,prev.revenue AS prev_mom_revenue,prev.trips AS prev_mom_trips,
        prior.revenue AS prev_yoy_revenue,prior.trips AS prev_yoy_trips
 FROM monthly m LEFT JOIN monthly prev ON prev.month_key=m.month_key-1
 LEFT JOIN monthly prior ON prior.month_key=m.month_key-100
), full_year AS (
 SELECT month_key/100 AS year,count(*) AS covered_months,sum(covered_days) AS covered_days,
        count(*)=12 AS complete_year
 FROM monthly GROUP BY 1
), coverage AS (
 SELECT source_year_month,file_version_id,fact_trip_count,pickup_in_period_trip_count,
        pickup_outside_period_trip_count,dropoff_in_period_trip_count,dropoff_outside_period_trip_count
 FROM olap_source_file_coverage
), money AS (
 SELECT pickup_month_key,sum(cbd_congestion_fee_sum) AS cbd_sum,sum(cbd_congestion_fee_observed_count) AS cbd_observed,
        sum(component_difference_sum) AS difference,sum(component_reconcilable_trip_count) AS reconcilable,
        sum(component_warning_trip_count) AS warning_trips
 FROM olap_monthly_zone_kpi GROUP BY 1
)
SELECT jsonb_build_object(
  'target',(SELECT jsonb_build_object('database',current_database(),'schema',snapshot_schema,'published_at',published_at,
          'scope',scope,'data_kind',manifest->>'data_kind','manifest_md5',md5(manifest::text))
     FROM olap.reporting_publication WHERE scope='demo4' AND snapshot_schema=:'snapshot'),
  'daily_totals',(SELECT jsonb_build_object('trips',sum(trips),'passengers',sum(passengers),'revenue',sum(revenue)) FROM monthly),
  'monthly',(SELECT jsonb_agg(to_jsonb(monthly) ORDER BY month_key) FROM monthly),
  'hourly_bands',(SELECT jsonb_agg(to_jsonb(hourly) ORDER BY month_key,time_band) FROM hourly),
  'top50_june2024',(SELECT jsonb_agg(to_jsonb(route_rank) ORDER BY rank) FROM route_rank WHERE rank<=50),
  'tip_speed',(SELECT jsonb_agg(to_jsonb(rate) ORDER BY rate_code_key) FROM rate),
  'event_totals',(SELECT jsonb_agg(to_jsonb(e) ORDER BY event_role) FROM events e),
  'event_bands',(SELECT jsonb_agg(to_jsonb(by_event_band) ORDER BY event_role,time_band) FROM by_event_band),
  'profile',(SELECT jsonb_agg(to_jsonb(profile) ORDER BY pickup_month_key,passenger_group,rate_code_key,distance_band) FROM profile),
  'payment',(SELECT jsonb_agg(to_jsonb(payment) ORDER BY pickup_month_key,borough,payment_type_name) FROM payment),
  'geography',(SELECT jsonb_agg(to_jsonb(geography) ORDER BY pickup_month_key,borough,vendor_name) FROM geography),
  'sample_hour',(SELECT jsonb_agg(to_jsonb(sample_hour) ORDER BY borough,vendor_name) FROM sample_hour),
  'period_a_b',(SELECT jsonb_agg(to_jsonb(comparisons) ORDER BY month_a) FROM comparisons),
  'calendar_comp',(SELECT jsonb_agg(to_jsonb(calendar_compare) ORDER BY month_key) FROM calendar_compare),
  'full_year_coverage',(SELECT jsonb_agg(to_jsonb(full_year) ORDER BY year) FROM full_year),
  'file_coverage',(SELECT jsonb_agg(to_jsonb(coverage) ORDER BY file_version_id) FROM coverage),
  'money',(SELECT jsonb_agg(to_jsonb(money) ORDER BY pickup_month_key) FROM money)
);
COMMIT;
