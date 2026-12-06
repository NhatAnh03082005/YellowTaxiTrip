{{ olap_reporting_config('olap_hourly_revenue') }}
{% if var('dbt_minimal_mode', false) and var('olap_reporting_enabled', false) %}
{{ olap_reporting_expected('olap_hourly_revenue') }}
{% endif %}
