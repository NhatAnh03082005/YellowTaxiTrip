{% if var('dbt_minimal_mode', false) %}
{{ config(materialized='table', unlogged=true, tags=['minimal_dds'],
    pre_hook=[{'sql': '{{ minimal_invalidate_workspace() }}', 'transaction': False},
              '{{ minimal_input_statistics() }}',
              '{{ minimal_validate_scope() }}'],
    post_hook=['{{ minimal_classification_reject_index() }}',
               '{{ minimal_record_workspace() }}'],
    indexes=[{'columns':['source_record_key'],'unique':True}]) }}
{% endif %}
{% if not var('dbt_minimal_mode', false) %}
{% set history_relation = source('audit', 'v_trip_fingerprint_history')
    if var('use_fingerprint_history_candidate', false)
    else source('audit', 'trip_fingerprint_history') %}
{% endif %}

with fingerprinted as (
    select * from {{ ref('int_taxi_trip_fingerprinted') }}
), duplicate_ranked as (
    select
        f.*,
        row_number() over (
            {# minimal_validate_scope proves a single immutable source SHA. #}
            partition by {% if not var('dbt_minimal_mode', false) %}source_file_sha256, {% endif %}raw_exact_fingerprint
            order by source_row_number
            {% if var('dbt_minimal_mode', false) %}rows between unbounded preceding and current row{% endif %}
        ) as duplicate_occurrence_number,
        first_value(source_record_key) over (
            partition by {% if not var('dbt_minimal_mode', false) %}source_file_sha256, {% endif %}raw_exact_fingerprint
            order by source_row_number
            {% if var('dbt_minimal_mode', false) %}rows between unbounded preceding and current row{% endif %}
        ) as duplicate_survivor_source_record_key
    from fingerprinted f
{% if not var('dbt_minimal_mode', false) %}
), current_cross_file_raw as (
    select raw_exact_fingerprint
    from fingerprinted
    where raw_exact_fingerprint is not null
    group by raw_exact_fingerprint
    having count(distinct source_file_sha256) > 1
), historical_cross_file_raw as (
    select distinct f.raw_exact_fingerprint
    from fingerprinted f
    join {{ history_relation }} h
      on h.raw_exact_fingerprint = decode(trim(f.raw_exact_fingerprint), 'hex')
     and h.file_version_id <> f.file_version_id
    where f.raw_exact_fingerprint is not null
), cross_file_raw as (
    select raw_exact_fingerprint from current_cross_file_raw
    union
    select raw_exact_fingerprint from historical_cross_file_raw
), current_cross_file_candidate as (
    select candidate_trip_fingerprint
    from fingerprinted
    group by candidate_trip_fingerprint
    having count(distinct source_file_sha256) > 1
), historical_cross_file_candidate as (
    select distinct f.candidate_trip_fingerprint
    from fingerprinted f
    join {{ history_relation }} h
      on h.candidate_trip_fingerprint = decode(trim(f.candidate_trip_fingerprint), 'hex')
     and h.file_version_id <> f.file_version_id
), cross_file_candidate as (
    select candidate_trip_fingerprint from current_cross_file_candidate
    union
    select candidate_trip_fingerprint from historical_cross_file_candidate
{% endif %}
), lookups as (
    select
        d.*,
        (pu.location_id is null or dz.location_id is null) as has_unmapped_zone,
        (v.vendor_id is null or p.payment_type_id is null or rc.rate_code_id is null) as has_unmapped_code,
        {% if var('dbt_minimal_mode', false) %}
        {# A separate aggregate was benchmarked at 267.89s versus the 190.54s
           baseline because it forced another expensive fingerprint branch.
           Keeping the candidate window in this single streamed plan is faster. #}
        count(*) over(partition by d.candidate_trip_fingerprint) > 1 as has_in_file_candidate_match
        {% else %}
        (cr.raw_exact_fingerprint is not null or cc.candidate_trip_fingerprint is not null) as has_cross_file_match
        {% endif %}
    from duplicate_ranked d
    left join {{ ref('stg_taxi_zone') }} pu on pu.location_id = d.pu_location_id
    left join {{ ref('stg_taxi_zone') }} dz on dz.location_id = d.do_location_id
    left join {{ ref('vendor_codes') }} v on v.vendor_id = d.vendor_id
    left join {{ ref('payment_type_codes') }} p on p.payment_type_id = d.payment_type_id
    left join {{ ref('rate_codes') }} rc on rc.rate_code_id = d.rate_code_id
    {% if not var('dbt_minimal_mode', false) %}
    left join cross_file_raw cr on cr.raw_exact_fingerprint = d.raw_exact_fingerprint
    left join cross_file_candidate cc on cc.candidate_trip_fingerprint = d.candidate_trip_fingerprint
    {% endif %}
), rule_flags as (
    select
        l.*,
        (pickup_datetime is null or dropoff_datetime is null) as time_001,
        (dropoff_datetime <= pickup_datetime) as time_002,
        (duration_seconds > {{ var('duration_quarantine_minutes') }} * 60) as time_003,
        (duration_seconds > {{ var('duration_warning_minutes') }} * 60
            and duration_seconds <= {{ var('duration_quarantine_minutes') }} * 60) as time_004,
        (pickup_datetime is not null
            and to_char(pickup_datetime, 'YYYY-MM') <> source_year_month) as time_005,
        (trip_distance < 0) as dist_001,
        (trip_distance is null or trip_distance = 0) as dist_002,
        (row_speed_mph > {{ var('speed_warning_mph') }}
            and row_speed_mph <= {{ var('speed_quarantine_mph') }}) as speed_001,
        (row_speed_mph > {{ var('speed_quarantine_mph') }}) as speed_002,
        (passenger_count is null or passenger_count < 1
            or passenger_count > {{ var('passenger_kpi_max') }}) as pass_001,
        has_unmapped_zone as loc_001,
        (pu_location_id in ({{ var('non_geometric_zone_ids') | join(', ') }})
            or do_location_id in ({{ var('non_geometric_zone_ids') | join(', ') }})) as loc_002,
        has_unmapped_code as code_001,
        (source_store_and_fwd_flag is not null and store_and_fwd_flag is null) as code_002,
        (payment_type_id = {{ var('voided_payment_code') }}) as code_003,
        (reported_total_amount is null or reported_total_amount <= 0) as amt_001,
        (fare_amount < 0 or extra < 0 or mta_tax < 0 or tip_amount < 0
            or tolls_amount < 0 or improvement_surcharge < 0
            or congestion_surcharge < 0 or airport_fee < 0
            or cbd_congestion_fee < 0) as amt_002,
        (tip_amount < 0 or tip_amount > reported_total_amount) as amt_003,
        (tip_amount > 0 and payment_type_id is distinct from {{ var('recorded_card_payment_code') }}) as amt_004,
        (component_reconciliation_status = 'ROUNDING_WARNING') as amt_006,
        (component_reconciliation_status = 'REVIEW_WARNING') as amt_007,
        (component_reconciliation_status = 'NOT_RECONCILABLE') as amt_008,
        (airport_fee > 0 and (pu_location_id is null or pu_location_id not in
            ({{ var('airport_pickup_zone_ids') | join(', ') }}))) as fee_001,
        (cbd_congestion_fee > 0 and pickup_datetime < '{{ var('cbd_fee_effective_date') }}'::timestamp) as fee_002,
        (duplicate_occurrence_number > 1) as dup_001,
        {% if var('dbt_minimal_mode', false) %}false{% else %}has_cross_file_match{% endif %} as dup_002
    from lookups l
), grouped_rules as {% if var('dbt_minimal_mode', false) %}materialized{% endif %} (
    select
        {% if var('dbt_minimal_mode', false) %}
        {# Only final workspace inputs cross the materialization boundary.
           Rule flags are consumed by the array expression below. #}
        {% for name in ['source_record_key','file_version_id','source_row_number','batch_id',
            'vendor_id','pickup_datetime','dropoff_datetime','passenger_count','trip_distance',
            'rate_code_id','store_and_fwd_flag','pu_location_id','do_location_id','payment_type_id',
            'fare_amount','extra','mta_tax','tip_amount','tolls_amount','improvement_surcharge',
            'total_amount','congestion_surcharge','airport_fee','cbd_congestion_fee',
            'duration_seconds','row_speed_mph','reported_total_amount','calculated_total_amount',
            'component_reconciliation_status','raw_exact_fingerprint','candidate_trip_fingerprint',
            'raw_contract_valid','duplicate_occurrence_number','duplicate_survivor_source_record_key',
            'has_in_file_candidate_match'] %}
        r.{{ name }},
        {% endfor %}
        {% else %}
        r.*,
        {% endif %}
        array_remove(array[
            case when time_001 then 'TIME-001' end,
            case when time_002 then 'TIME-002' end,
            case when time_003 then 'TIME-003' end,
            case when time_004 then 'TIME-004' end,
            case when time_005 then 'TIME-005' end,
            case when dist_001 then 'DIST-001' end,
            case when dist_002 then 'DIST-002' end,
            case when speed_001 then 'SPEED-001' end,
            case when speed_002 then 'SPEED-002' end,
            case when pass_001 then 'PASS-001' end,
            case when loc_001 then 'LOC-001' end,
            case when loc_002 then 'LOC-002' end,
            case when code_001 then 'CODE-001' end,
            case when code_002 then 'CODE-002' end,
            case when code_003 then 'CODE-003' end,
            case when amt_001 then 'AMT-001' end,
            case when amt_002 then 'AMT-002' end,
            case when amt_003 then 'AMT-003' end,
            case when amt_004 then 'AMT-004' end,
            case when amt_006 then 'AMT-006' end,
            case when amt_007 then 'AMT-007' end,
            case when amt_008 then 'AMT-008' end,
            case when fee_001 then 'FEE-001' end,
            case when fee_002 then 'FEE-002' end,
            case when dup_001 then 'DUP-001' end,
            case when dup_002 then 'DUP-002' end
        ], null)::text[] as dq_rule_ids
    from rule_flags r
{% if var('dbt_minimal_mode', false) %}
), rule_patterns as (
    select distinct dq_rule_ids from grouped_rules
), policy_by_pattern as materialized (
{% else %}
), policy_applied as (
{% endif %}
    select
        g.*,
        coalesce(a.has_duplicate_rule, false) as has_duplicate_rule,
        coalesce(a.has_business_quarantine_rule, false) as has_business_quarantine_rule,
        coalesce(a.has_warning_rule, false) as has_warning_rule,
        coalesce(a.has_unmapped_rule, false) as has_unmapped_rule,
        coalesce(a.max_severity, 'PASS') as max_severity
    from {% if var('dbt_minimal_mode', false) %}rule_patterns{% else %}grouped_rules{% endif %} g
    cross join lateral (
        select
            bool_or(p.disposition_action = 'DUPLICATE') as has_duplicate_rule,
            bool_or(p.disposition_action = 'BUSINESS_QUARANTINE') as has_business_quarantine_rule,
            bool_or(p.disposition_action = 'WARNING') as has_warning_rule,
            bool_or(p.rule_id is null) as has_unmapped_rule,
            (array_agg(p.severity order by p.severity_rank desc))[1] as max_severity
        from unnest(g.dq_rule_ids) as rule(rule_id)
        left join {{ ref('dq_rule_policy') }} p on p.rule_id = rule.rule_id
    ) a
{% if var('dbt_minimal_mode', false) %}
), policy_applied as (
    {# Dynamic patterns come from this scope, never a fixed list of rule sets. #}
    select g.*, a.has_duplicate_rule, a.has_business_quarantine_rule,
           a.has_warning_rule, a.has_unmapped_rule, a.max_severity
    from grouped_rules g
    join policy_by_pattern a using(dq_rule_ids)
{% endif %}
), dispositions as (
    select
        g.*,
        case
            when has_duplicate_rule then 'DUPLICATE'
            when has_business_quarantine_rule then 'BUSINESS_QUARANTINE'
            when has_warning_rule then 'WARNING'
            else 'ACCEPTED'
        end::varchar(24) as primary_disposition,
        max_severity as dq_severity
    from policy_applied g
)
select
    {% if var('dbt_minimal_mode', false) %}
    d.source_record_key,
    d.file_version_id,
    d.source_row_number,
    d.batch_id,
    d.vendor_id,
    d.pickup_datetime,
    d.dropoff_datetime,
    d.passenger_count,
    d.trip_distance,
    d.rate_code_id,
    d.store_and_fwd_flag,
    d.pu_location_id,
    d.do_location_id,
    d.payment_type_id,
    d.fare_amount,
    d.extra,
    d.mta_tax,
    d.tip_amount,
    d.tolls_amount,
    d.improvement_surcharge,
    d.total_amount,
    d.congestion_surcharge,
    d.airport_fee,
    d.cbd_congestion_fee,
    d.duration_seconds,
    d.row_speed_mph,
    d.reported_total_amount,
    d.calculated_total_amount,
    d.component_reconciliation_status,
    d.raw_exact_fingerprint,
    d.candidate_trip_fingerprint,
    d.raw_contract_valid,
    d.has_unmapped_rule,
    d.duplicate_occurrence_number,
    d.duplicate_survivor_source_record_key,
    d.has_in_file_candidate_match,
    d.primary_disposition,
    d.dq_rule_ids,
    {% else %}d.*,{% endif %}
    coalesce((primary_disposition in ('ACCEPTED', 'WARNING') and reported_total_amount > 0), false) as is_revenue_kpi_eligible,
    coalesce((primary_disposition in ('ACCEPTED', 'WARNING')
        and payment_type_id = {{ var('recorded_card_payment_code') }}
        and fare_amount > 0 and tip_amount >= 0), false) as is_tip_kpi_eligible,
    coalesce((primary_disposition in ('ACCEPTED', 'WARNING')
        and duration_seconds > 0 and duration_seconds <= {{ var('duration_warning_minutes') }} * 60
        and trip_distance > 0 and row_speed_mph <= {{ var('speed_warning_mph') }}), false) as is_speed_kpi_eligible,
    coalesce((primary_disposition in ('ACCEPTED', 'WARNING')
        and duration_seconds > 0 and duration_seconds <= {{ var('duration_warning_minutes') }} * 60), false) as is_duration_kpi_eligible,
    coalesce((primary_disposition in ('ACCEPTED', 'WARNING')
        and passenger_count between 1 and {{ var('passenger_kpi_max') }}), false) as is_passenger_kpi_eligible,
    case when primary_disposition in ('ACCEPTED', 'WARNING') and reported_total_amount > 0
        then reported_total_amount end::numeric(12,2) as revenue_amount
    {% if not var('dbt_minimal_mode', false) %},
    coalesce((amt_002 or amt_003), false) as reversal_or_adjustment_candidate
    {% endif %}
from dispositions d
