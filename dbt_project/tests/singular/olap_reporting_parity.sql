{{ config(enabled=var('dbt_minimal_mode', false) and var('olap_reporting_enabled', false), tags=['olap_reporting_test']) }}
{% if var('dbt_minimal_mode', false) and var('olap_reporting_enabled', false) %}
{# Compare complete keys AND values after every candidate table has been built.
   The expected side reads persistent DDS, never staging or another aggregate. #}
{% set specifications = olap_reporting_specifications() %}
{% for name, specification in specifications.items() %}
(with expected as materialized ({{ olap_reporting_expected(name) }}), actual as not materialized (
    select * from {{ ref(name) }}
), differences as (
    (select * from expected
     except all select * from actual)
    union all
    (select * from actual
     except all select * from expected)
)
select '{{ name }}'::text as model_name, count(*)::bigint as failures
from differences having count(*) > 0)
{% if not loop.last %}union all{% endif %}
{% endfor %}
{% endif %}
