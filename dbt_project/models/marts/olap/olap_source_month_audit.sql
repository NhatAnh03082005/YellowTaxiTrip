{{ olap_reporting_config('olap_source_month_audit') }}
{% if var('dbt_minimal_mode', false) and var('olap_reporting_enabled', false) %}
{{ olap_reporting_expected('olap_source_month_audit') }}
{% endif %}
