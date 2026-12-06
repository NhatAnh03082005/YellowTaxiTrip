{{ config(enabled=var('dbt_minimal_mode', false) and var('olap_reporting_enabled', false), tags=['olap_reporting_test']) }}
{% if var('dbt_minimal_mode', false) and var('olap_reporting_enabled', false) %}
with requested as ({{ olap_reporting_versions_sql() }}), versions as (
    select r.file_version_id, v.source_file, v.source_year_month
    from requested r left join {{ source('control','source_file_version') }} v using(file_version_id)
), expected_months as ({{ olap_reporting_months_sql() }}), failures as (
    select 'MISSING_VERSION_METADATA'::text as rule, count(*)::bigint as failures
    from versions where source_file is null
    union all
    select 'MULTIPLE_VERSIONS_ONE_SOURCE_FILE', count(*) from (
        select source_file from versions group by source_file having count(*) <> 1
    ) d
    union all
    select 'MULTIPLE_VERSIONS_ONE_SOURCE_MONTH', count(*) from (
        select source_year_month from versions group by source_year_month having count(*) <> 1
    ) d
    union all
    select 'SOURCE_FILENAME_MONTH', count(*) from versions
    where source_file is distinct from ('yellow_tripdata_' || source_year_month || '.parquet')
    union all
    select 'SOURCE_MONTH_SCOPE', count(*) from versions
    where source_year_month not in ({{ olap_reporting_month_literals() }})
    union all
    select 'MISSING_SOURCE_MONTH', count(*) from expected_months m
    where not exists (select 1 from versions v where v.source_year_month=to_char(m.month_start,'YYYY-MM'))
)
select * from failures where failures > 0
{% endif %}
