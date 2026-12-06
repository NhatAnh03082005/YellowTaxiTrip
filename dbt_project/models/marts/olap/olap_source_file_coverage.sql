{{ olap_reporting_config('olap_source_file_coverage') }}
{% if var('dbt_minimal_mode', false) and var('olap_reporting_enabled', false) %}
{{ olap_reporting_expected('olap_source_file_coverage') }}
{% endif %}
