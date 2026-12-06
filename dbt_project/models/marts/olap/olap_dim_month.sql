{{ olap_reporting_config('olap_dim_month', alias='dim_month') }}
{% if var('dbt_minimal_mode', false) and var('olap_reporting_enabled', false) %}
{{ olap_reporting_expected('olap_dim_month') }}
{% endif %}
