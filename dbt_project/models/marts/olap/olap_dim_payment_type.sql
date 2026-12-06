{{ olap_reporting_config('olap_dim_payment_type', alias='dim_payment_type') }}
{% if var('dbt_minimal_mode', false) and var('olap_reporting_enabled', false) %}
{{ olap_reporting_expected('olap_dim_payment_type') }}
{% endif %}
