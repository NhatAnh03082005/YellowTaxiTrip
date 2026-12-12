{% macro olap_reporting_validate() %}
  {% if not var('dbt_minimal_mode', false) or not var('olap_reporting_enabled', false) %}
    {{ exceptions.raise_compiler_error('Reporting requires dbt_minimal_mode=true and olap_reporting_enabled=true') }}
  {% endif %}
  {% set schema = var('olap_reporting_schema', none) %}
  {% if schema is not string or not modules.re.fullmatch('olap_run_[a-z0-9_]+', schema) or schema | length > 63 %}
    {{ exceptions.raise_compiler_error('olap_reporting_schema must match ^olap_run_[a-z0-9_]+$ and fit a PostgreSQL identifier') }}
  {% endif %}
  {% set versions = var('olap_file_version_ids', []) %}
  {% if versions is string or versions is mapping or versions is not sequence or versions | length == 0 %}
    {{ exceptions.raise_compiler_error('olap_file_version_ids requires a non-empty list of positive integers') }}
  {% endif %}
  {% for version in versions %}
    {% if version is not integer or version <= 0 %}
      {{ exceptions.raise_compiler_error('olap_file_version_ids requires positive integers, not strings, booleans or floats') }}
    {% endif %}
  {% endfor %}
  {% if versions | unique | list | length != versions | length %}
    {{ exceptions.raise_compiler_error('olap_file_version_ids must not contain duplicates') }}
  {% endif %}
  {% set months = var('olap_source_months', []) %}
  {% if months is string or months is mapping or months is not sequence or months | length == 0 %}
    {{ exceptions.raise_compiler_error('olap_source_months requires a non-empty list of YYYY-MM strings') }}
  {% endif %}
  {% for month in months %}
    {% if month is not string or not modules.re.fullmatch('[0-9]{4}-(0[1-9]|1[0-2])', month) or month[0:4] == '0000' %}
      {{ exceptions.raise_compiler_error('olap_source_months requires valid YYYY-MM strings') }}
    {% endif %}
  {% endfor %}
  {% if months | unique | list | length != months | length %}
    {{ exceptions.raise_compiler_error('olap_source_months must not contain duplicates') }}
  {% endif %}
  {% set slice_month = var('olap_checkpoint_month', none) %}
  {% set slice_version = var('olap_checkpoint_file_version_id', none) %}
  {% if slice_month is not none or slice_version is not none %}
    {% if slice_month not in months or slice_version is not integer or slice_version not in versions %}
      {{ exceptions.raise_compiler_error('The OLAP checkpoint month and file version must belong to the reporting scope') }}
    {% endif %}
  {% endif %}
{% endmacro %}

{% macro olap_checkpoint_slice_columns() %}
  {{ return({
    'olap_daily_kpi': 'pickup_date_key',
    'olap_hourly_revenue': 'pickup_date_key',
    'olap_event_activity': 'event_date_key',
    'olap_monthly_zone_kpi': 'pickup_month_key',
    'olap_monthly_route_kpi': 'pickup_month_key',
    'olap_passenger_profile': 'pickup_month_key',
    'olap_source_file_coverage': 'file_version_id',
    'olap_source_month_audit': 'file_version_id'
  }) }}
{% endmacro %}

{% macro olap_checkpoint_in_slice(column_name) -%}
  {%- set month = var('olap_checkpoint_month') -%}
  {%- set month_key = month | replace('-', '') | int -%}
  {% if column_name == 'file_version_id' %}
    {{ column_name }} = {{ var('olap_checkpoint_file_version_id') }}
  {% elif column_name == 'pickup_month_key' %}
    {{ column_name }} = {{ month_key }}
  {% else %}
    {{ column_name }} between {{ month_key * 100 + 1 }} and {{ month_key * 100 + 31 }}
  {% endif %}
{%- endmacro %}

{% macro olap_reporting_event_in_period(timestamp_sql) -%}
  {% set month = var('olap_checkpoint_month', none) %}
  {% if month is none %}
    {{ olap_reporting_in_period(timestamp_sql) }}
  {% else %}
    {{ timestamp_sql }} >= date '{{ month }}-01'
    and {{ timestamp_sql }} < (date '{{ month }}-01' + interval '1 month')
  {% endif %}
{%- endmacro %}

{% macro olap_reporting_specifications() %}
  {{ return({
    'olap_daily_kpi': ['pickup_date_key'],
    'olap_monthly_zone_kpi': ['pickup_month_key','pickup_zone_key','vendor_key','payment_type_key','rate_code_key'],
    'olap_monthly_route_kpi': ['pickup_month_key','pickup_zone_key','dropoff_zone_key'],
    'olap_hourly_revenue': ['pickup_date_key','pickup_hour','pickup_zone_key','vendor_key'],
    'olap_event_activity': ['event_role','event_date_key','event_hour','event_zone_key'],
    'olap_passenger_profile': ['pickup_month_key','rate_code_key','passenger_group','distance_band','pickup_time_band'],
    'olap_source_file_coverage': ['file_version_id'],
    'olap_source_month_audit': ['file_version_id','pickup_month','dropoff_month'],
    'olap_dim_date': ['date_key'], 'olap_dim_time': ['time_key'],
    'olap_dim_zone': ['zone_key'], 'olap_dim_vendor': ['vendor_key'],
    'olap_dim_payment_type': ['payment_type_key'], 'olap_dim_rate_code': ['rate_code_key'],
    'olap_dim_month': ['month_key'], 'olap_dim_hour': ['hour_of_day']
  }) }}
{% endmacro %}

{% macro olap_reporting_config(name, alias=none) %}
  {% if var('olap_reporting_enabled', false) and not var('dbt_minimal_mode', false) %}
    {{ exceptions.raise_compiler_error('olap_reporting_enabled requires dbt_minimal_mode=true; never run legacy reporting on slim DDS') }}
  {% endif %}
  {% set enabled = var('dbt_minimal_mode', false) and var('olap_reporting_enabled', false) %}
  {% if enabled %}{% do olap_reporting_validate() %}{% endif %}
  {% set settings = {
    'enabled': enabled, 'materialized': 'table',
    'schema': var('olap_reporting_schema', 'olap') if enabled else 'olap',
    'tags': ['olap_reporting'],
    'indexes': [{'columns':olap_reporting_specifications()[name], 'unique':true}],
    'meta': {'olap_checkpoint_sliced': name in olap_checkpoint_slice_columns()}
  } %}
  {% if alias is not none %}{% do settings.update({'alias':alias}) %}{% endif %}
  {{ config(**settings) }}
{% endmacro %}

{% macro olap_reporting_month_literals() -%}
  {% do olap_reporting_validate() %}
  {% for month in var('olap_source_months') %}'{{ month }}'{% if not loop.last %},{% endif %}{% endfor %}
{%- endmacro %}

{% macro olap_reporting_versions_sql(checkpoint_file_only=false) -%}
  {% do olap_reporting_validate() %}
  select file_version_id::bigint from (values
  {% set checkpoint = var('olap_checkpoint_file_version_id', none) %}
  {% set versions = [checkpoint] if checkpoint_file_only and checkpoint is not none else var('olap_file_version_ids') %}
  {% for version in versions %}({{ version }}){% if not loop.last %},{% endif %}{% endfor %}
  ) requested(file_version_id)
{%- endmacro %}

{% macro olap_reporting_months_sql() -%}
  {% do olap_reporting_validate() %}
  select month_start from (values
  {% for month in var('olap_source_months') %}(date '{{ month }}-01'){% if not loop.last %},{% endif %}{% endfor %}
  ) requested(month_start)
{%- endmacro %}

{% macro olap_reporting_in_period(timestamp_sql) -%}
  date_trunc('month', {{ timestamp_sql }})::date in (select month_start from ({{ olap_reporting_months_sql() }}) visible_months)
{%- endmacro %}

{% macro olap_reporting_input(checkpoint_file_only=false) -%}
  select a.*,
         (extract(year from a.pickup_datetime)::integer*100+extract(month from a.pickup_datetime)::integer) as pickup_month_key,
         extract(hour from a.pickup_datetime)::smallint as pickup_hour,
         extract(hour from a.dropoff_datetime)::smallint as dropoff_hour
  from {{ ref('v_fact_taxi_trip_analysis') }} a
  where a.file_version_id in (select file_version_id from ({{ olap_reporting_versions_sql(checkpoint_file_only) }}) scope)
{%- endmacro %}

{% macro olap_reporting_measure_sql(name) -%}
  {# Keep high-cardinality outputs narrow; only monthly zone needs all KPI/components. #}
  {% set expressions = ['coalesce(sum(trip_count),0)::bigint as trip_count'] %}
  {% if name in ['olap_daily_kpi','olap_monthly_zone_kpi','olap_passenger_profile'] %}
    {% do expressions.extend([
      'coalesce(sum(passenger_count) filter(where is_passenger_kpi_eligible),0)::bigint as passenger_count',
      'count(*) filter(where is_passenger_kpi_eligible)::bigint as passenger_eligible_trip_count'
    ]) %}
  {% endif %}
  {% do expressions.extend([
    'coalesce(sum(revenue_amount) filter(where is_revenue_kpi_eligible),0)::numeric as total_revenue',
    'count(*) filter(where is_revenue_kpi_eligible)::bigint as revenue_eligible_trip_count'
  ]) %}
  {% if name == 'olap_monthly_zone_kpi' %}
    {% do expressions.extend([
      'coalesce(sum(tip_amount) filter(where is_tip_kpi_eligible),0)::numeric as recorded_tip_amount',
      'coalesce(sum(fare_amount) filter(where is_tip_kpi_eligible),0)::numeric as eligible_fare_amount',
      'count(*) filter(where is_tip_kpi_eligible)::bigint as tip_eligible_trip_count',
      'coalesce(sum(trip_distance_miles) filter(where is_speed_kpi_eligible),0)::numeric as speed_distance_miles',
      'coalesce(sum(duration_seconds) filter(where is_speed_kpi_eligible),0)::bigint as speed_duration_seconds',
      'count(*) filter(where is_speed_kpi_eligible)::bigint as speed_eligible_trip_count'
    ]) %}
  {% endif %}
  {% if name in ['olap_monthly_zone_kpi','olap_monthly_route_kpi'] %}
    {% do expressions.extend([
      'coalesce(sum(duration_seconds) filter(where is_duration_kpi_eligible),0)::bigint as duration_seconds_sum',
      'count(*) filter(where is_duration_kpi_eligible)::bigint as duration_eligible_trip_count',
      'coalesce(sum(trip_distance_miles),0)::numeric as trip_distance_miles_sum',
      'count(trip_distance_miles)::bigint as trip_distance_observed_count'
    ]) %}
  {% endif %}
  {% if name == 'olap_monthly_zone_kpi' %}
    {% for field in ['fare_amount','extra','mta_tax','tip_amount','tolls_amount','improvement_surcharge','total_amount','congestion_surcharge','airport_fee','cbd_congestion_fee','calculated_total_amount'] %}
      {% do expressions.extend([
        'coalesce(sum(' ~ field ~ '),0)::numeric as ' ~ field ~ '_sum',
        'count(' ~ field ~ ')::bigint as ' ~ field ~ '_observed_count'
      ]) %}
    {% endfor %}
    {% do expressions.extend([
      'coalesce(sum(total_amount-calculated_total_amount) filter(where calculated_total_amount is not null and total_amount is not null),0)::numeric as component_difference_sum',
      'count(*) filter(where calculated_total_amount is not null and total_amount is not null)::bigint as component_reconcilable_trip_count',
      "count(*) filter(where component_reconciliation_status in ('ROUNDING_WARNING','REVIEW_WARNING'))::bigint as component_warning_trip_count",
      "count(*) filter(where primary_disposition='WARNING')::bigint as warning_trip_count"
    ]) %}
  {% endif %}
  {{ expressions | join(',\n') }}
{%- endmacro %}

{% macro olap_reporting_expected(name) %}
  {% do olap_reporting_validate() %}
  {% if name == 'olap_dim_date' %}
    select d.* from {{ ref('dim_date') }} d where {{ olap_reporting_in_period('d.full_date') }}
  {% elif name in ['olap_dim_time','olap_dim_zone','olap_dim_vendor','olap_dim_payment_type','olap_dim_rate_code'] %}
    select * from {{ ref(name[5:]) }}
  {% elif name == 'olap_dim_month' %}
    select (extract(year from month_start)::integer*100+extract(month from month_start)::integer) as month_key,
           month_start, extract(year from month_start)::smallint as calendar_year,
           extract(month from month_start)::smallint as calendar_month,
           to_char(month_start,'YYYY-MM') as month_label,
           extract(day from month_start+interval '1 month'-interval '1 day')::smallint as days_in_month
    from ({{ olap_reporting_months_sql() }}) months
  {% elif name == 'olap_dim_hour' %}
    select distinct hour_of_day,time_band from {{ ref('dim_time') }} where hour_of_day is not null
  {% elif name == 'olap_source_file_coverage' %}
    with requested as ({{ olap_reporting_versions_sql(checkpoint_file_only=true) }})
    select r.file_version_id,v.source_file,v.source_year_month,v.source_file_sha256,
           coalesce(sum(f.trip_count),0)::bigint as fact_trip_count,
           coalesce(sum(f.trip_count) filter(where {{ olap_reporting_in_period('f.pickup_datetime') }}),0)::bigint as pickup_in_period_trip_count,
           coalesce(sum(f.trip_count) filter(where not ({{ olap_reporting_in_period('f.pickup_datetime') }})),0)::bigint as pickup_outside_period_trip_count,
           coalesce(sum(f.trip_count) filter(where {{ olap_reporting_in_period('f.dropoff_datetime') }}),0)::bigint as dropoff_in_period_trip_count,
           coalesce(sum(f.trip_count) filter(where not ({{ olap_reporting_in_period('f.dropoff_datetime') }})),0)::bigint as dropoff_outside_period_trip_count,
           coalesce(sum(f.fare_amount),0)::numeric as fare_amount_sum,
           coalesce(sum(f.tip_amount),0)::numeric as tip_amount_sum,
           coalesce(sum(f.total_amount),0)::numeric as total_amount_sum,
           coalesce(sum(f.revenue_amount) filter(where f.is_revenue_kpi_eligible),0)::numeric as total_revenue
    from requested r join {{ source('control','source_file_version') }} v using(file_version_id)
    left join {{ ref('fact_taxi_trip') }} f using(file_version_id)
    group by r.file_version_id,v.source_file,v.source_year_month,v.source_file_sha256
  {% elif name == 'olap_source_month_audit' %}
    with base as ({{ olap_reporting_input(checkpoint_file_only=true) }})
    select file_version_id,date_trunc('month',pickup_datetime)::date as pickup_month,
           date_trunc('month',dropoff_datetime)::date as dropoff_month,
           {{ olap_reporting_in_period('pickup_datetime') }} as pickup_in_period,
           {{ olap_reporting_in_period('dropoff_datetime') }} as dropoff_in_period,
           sum(trip_count)::bigint as trip_count,
           coalesce(sum(revenue_amount) filter(where is_revenue_kpi_eligible),0)::numeric as total_revenue
    from base group by 1,2,3,4,5
  {% elif name == 'olap_event_activity' %}
    with base as {% if var('olap_checkpoint_month', none) is not none %}not materialized{% endif %} (
      select pickup_datetime, dropoff_datetime, pickup_date_key, dropoff_date_key,
             pickup_hour, dropoff_hour, pickup_zone_key, dropoff_zone_key, trip_count
      from ({{ olap_reporting_input() }}) projected
    ), events as (
      select 'PICKUP'::text as event_role,pickup_date_key as event_date_key,pickup_hour as event_hour,pickup_zone_key as event_zone_key,trip_count
      from base where {{ olap_reporting_event_in_period('pickup_datetime') }}
      union all
      select 'DROPOFF'::text,dropoff_date_key,dropoff_hour,dropoff_zone_key,trip_count
      from base where {{ olap_reporting_event_in_period('dropoff_datetime') }}
    )
    select event_role,event_date_key,event_hour,event_zone_key,sum(trip_count)::bigint as trip_count
    from events group by 1,2,3,4
  {% else %}
    {% set keys = olap_reporting_specifications().get(name) %}
    {% if keys is none %}{{ exceptions.raise_compiler_error('Unknown reporting model: ' ~ name) }}{% endif %}
    with base as ({{ olap_reporting_input() }})
    select {{ keys | join(',') }}, {{ olap_reporting_measure_sql(name) }}
    from base where {{ olap_reporting_event_in_period('pickup_datetime') }}
    group by {% for key in keys %}{{ loop.index }}{% if not loop.last %},{% endif %}{% endfor %}
  {% endif %}
{% endmacro %}
