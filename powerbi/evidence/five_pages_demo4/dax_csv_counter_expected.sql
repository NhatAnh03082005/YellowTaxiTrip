-- Read-only; execute against the SQL oracle database nyc_taxi_demo4.
-- Frozen published snapshot olap_run_20261206t024844_f7846aabc5; no DDS/OLAP mutation.
WITH requested AS (
 SELECT 'np_manhattan'::text AS name,'manhattan'::text AS geography,NULL::text AS role UNION ALL
 SELECT 'np_manhattan_pickup_role','manhattan','PICKUP' UNION ALL
 SELECT 'np_manhattan_dropoff_role','manhattan','DROPOFF' UNION ALL
 SELECT 'np_no_events_july2024','july2024',NULL UNION ALL
 SELECT 'np_zone132','zone132',NULL UNION ALL
 SELECT 'np_zones264265','zones264265',NULL
), activity AS (
 SELECT e.*,z.location_id,z.borough FROM "olap_run_20261206t024844_f7846aabc5".olap_event_activity e
 JOIN "olap_run_20261206t024844_f7846aabc5".dim_zone z ON z.zone_key=e.event_zone_key
), totals AS (
 SELECT g.name,
   sum(e.trip_count) FILTER(WHERE e.event_role='PICKUP') AS pu,
   sum(e.trip_count) FILTER(WHERE e.event_role='DROPOFF') AS "do",
   sum(e.trip_count) FILTER(WHERE e.event_role='PICKUP' AND (e.location_id IS NULL OR e.location_id NOT BETWEEN 1 AND 263)) AS missing_pu,
   sum(e.trip_count) FILTER(WHERE e.event_role='DROPOFF' AND (e.location_id IS NULL OR e.location_id NOT BETWEEN 1 AND 263)) AS missing_do
 FROM requested g LEFT JOIN activity e ON (g.role IS NULL OR e.event_role=g.role)
  AND CASE g.geography WHEN 'manhattan' THEN e.borough='Manhattan'
      WHEN 'july2024' THEN e.event_date_key BETWEEN 20240701 AND 20240731
      WHEN 'zone132' THEN e.location_id=132
      WHEN 'zones264265' THEN e.location_id IN(264,265) END
 GROUP BY g.name
)
SELECT jsonb_build_object('target',jsonb_build_object('scope','demo4','schema','olap_run_20261206t024844_f7846aabc5','data_kind','dds'),
 'expected_provenance','PostgreSQL SQL over frozen published snapshot',
 'cases',jsonb_object_agg(name,jsonb_build_object('pu',pu,'do',"do",'np_pu',CASE WHEN pu>0 THEN coalesce(missing_pu,0) END,
 'np_do',CASE WHEN "do">0 THEN coalesce(missing_do,0) END))) FROM totals;
