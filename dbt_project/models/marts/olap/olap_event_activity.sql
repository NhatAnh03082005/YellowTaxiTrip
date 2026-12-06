{{ olap_reporting_config('olap_event_activity') }}
{% if var('dbt_minimal_mode', false) and var('olap_reporting_enabled', false) %}
{{ olap_reporting_expected('olap_event_activity') }}
{% endif %}
