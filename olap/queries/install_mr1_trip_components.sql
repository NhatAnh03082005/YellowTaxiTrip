\set ON_ERROR_STOP on
BEGIN;
SET LOCAL temp_file_limit = '4GB';
SET LOCAL work_mem = '64MB';
SET LOCAL enable_sort = off;

-- Companion aggregate for published snapshots. Published tables and DDS are read only.
CREATE MATERIALIZED VIEW IF NOT EXISTS olap.mr1_trip_components AS
WITH published AS MATERIALIZED (
    SELECT p.snapshot_schema::text AS snapshot_schema,
           p.manifest->'sources' AS sources,
           ARRAY(SELECT replace(item->>'source_year_month', '-', '')::integer
                 FROM jsonb_array_elements(p.manifest->'sources') AS item) AS months
    FROM olap.reporting_publication AS p
), file_totals AS (
    SELECT publication.snapshot_schema, totals.*
    FROM published AS publication
    CROSS JOIN LATERAL jsonb_array_elements(publication.sources) AS source_file
    CROSS JOIN LATERAL (
        SELECT f.pickup_date_key / 100 AS pickup_month_key,
               f.pickup_zone_key, f.vendor_key, f.payment_type_key, f.rate_code_key,
               sum(f.tip_amount / NULLIF(f.fare_amount, 0))
                   FILTER (WHERE f.is_tip_kpi_eligible) AS tip_rate_sum,
               count(*) FILTER (WHERE f.is_tip_kpi_eligible AND f.tip_amount IS NOT NULL
                                    AND f.fare_amount <> 0) AS tip_rate_count,
               sum(3600 * f.trip_distance_miles / NULLIF(f.duration_seconds, 0))
                   FILTER (WHERE f.is_speed_kpi_eligible) AS speed_mph_sum,
               count(*) FILTER (WHERE f.is_speed_kpi_eligible AND f.trip_distance_miles IS NOT NULL
                                    AND f.duration_seconds <> 0) AS speed_count
        FROM dds.fact_taxi_trip AS f
        WHERE f.file_version_id = (source_file->>'file_version_id')::bigint
          AND f.pickup_date_key / 100 = ANY(publication.months)
        GROUP BY f.pickup_date_key / 100, f.pickup_zone_key, f.vendor_key, f.payment_type_key, f.rate_code_key
    ) AS totals
)
SELECT snapshot_schema, pickup_month_key, pickup_zone_key, vendor_key, payment_type_key, rate_code_key,
       sum(tip_rate_sum) AS trip_tip_rate_sum,
       sum(tip_rate_count)::bigint AS trip_tip_rate_count,
       sum(speed_mph_sum) AS trip_speed_mph_sum,
       sum(speed_count)::bigint AS trip_speed_count
FROM file_totals
GROUP BY snapshot_schema, pickup_month_key, pickup_zone_key, vendor_key, payment_type_key, rate_code_key
WITH NO DATA;

CREATE UNIQUE INDEX IF NOT EXISTS mr1_trip_components_grain
    ON olap.mr1_trip_components
    (snapshot_schema, pickup_month_key, pickup_zone_key, vendor_key, payment_type_key, rate_code_key);

REFRESH MATERIALIZED VIEW olap.mr1_trip_components;

-- Match the published row grain and eligibility counts before exposing results.
DO $validate$
DECLARE
    publication record;
    mismatches bigint;
BEGIN
    FOR publication IN SELECT snapshot_schema FROM olap.reporting_publication LOOP
        EXECUTE format($query$
            SELECT count(*)
            FROM %I.olap_monthly_zone_kpi AS published
            FULL JOIN (SELECT * FROM olap.mr1_trip_components WHERE snapshot_schema = $1) AS mr1
              USING (pickup_month_key, pickup_zone_key, vendor_key, payment_type_key, rate_code_key)
            WHERE mr1.trip_tip_rate_count IS DISTINCT FROM published.tip_eligible_trip_count
               OR mr1.trip_speed_count IS DISTINCT FROM published.speed_eligible_trip_count
        $query$, publication.snapshot_schema) INTO mismatches USING publication.snapshot_schema::text;
        IF mismatches <> 0 THEN
            RAISE EXCEPTION 'MR1 grain or eligibility mismatch for %: % rows', publication.snapshot_schema, mismatches;
        END IF;
    END LOOP;
END $validate$;

CREATE OR REPLACE VIEW olap.v_mr1_trip_components WITH (security_barrier = true) AS
SELECT snapshot_schema, pickup_month_key, pickup_zone_key, vendor_key, payment_type_key, rate_code_key,
       trip_tip_rate_sum, trip_tip_rate_count, trip_speed_mph_sum, trip_speed_count
FROM olap.mr1_trip_components
WHERE has_schema_privilege(current_user, to_regnamespace(snapshot_schema), 'USAGE');

-- Use the same existing reader as --reader-role when installing after publish.
\if :{?reader_role}
GRANT USAGE ON SCHEMA olap TO :"reader_role";
GRANT SELECT ON olap.v_mr1_trip_components TO :"reader_role";
\endif
COMMIT;
