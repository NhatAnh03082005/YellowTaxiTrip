{{ olap_reporting_config('olap_dim_date', alias='dim_date') }}
{% if var('dbt_minimal_mode', false) and var('olap_reporting_enabled', false) %}
{{ olap_reporting_expected('olap_dim_date') }}
{% endif %}
