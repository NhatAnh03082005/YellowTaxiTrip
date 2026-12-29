# NYC Yellow Taxi source survey and data quality

Reproducible survey of official NYC TLC Yellow Taxi files, representative full-file DQ checks, and Taxi Zone reference/spatial profiling. Raw inputs are never overwritten.

## Environment

PowerShell from the project root:

```powershell
uv venv tmp/survey_venv --python 3.14
uv pip install --python tmp/survey_venv/Scripts/python.exe -r profiling/requirements.txt
```

## Inputs

Reference inputs are in `data/reference/`:

- `taxi+_zone_lookup.csv`
- `taxi_zones.zip`
- optional project brief PDF

Survey downloads are cached in `profiling/data/raw/`. Existing files in the ETL cache can also be reused after validation. File size and SHA-256 are recorded in `profiling/outputs/profiles/representative_files.csv`.

## Run order

```powershell
$surveyPython = "tmp/survey_venv/Scripts/python.exe"
foreach ($script in @("download_representative", "profile_parquet", "profile_taxi_zone_csv",
    "profile_shapefile", "run_data_quality_checks", "profile_legacy_spatial", "generate_deliverables")) {
    & $surveyPython "profiling/scripts/$script.py"
    if ($LASTEXITCODE -ne 0) { throw "Survey step failed: $script" }
}
```

The expanded survey uses January 2009–2026. It preserves the original 2026-10-30 crawl manifest and records the separate January 2024 CDN check in `outputs/profiles/2024_01_recheck.json`. The January 2024 link and expected hash come from the validated ETL catalog. Scripts write timestamped logs under `profiling/logs/`. After a network failure, rerun the downloader to retry any incomplete `.part` file. Set `NYC_SURVEY_OUTPUT_DIR` to stage outputs separately if needed. When staging, copy the original manifest into its `profiles` subdirectory before generating deliverables.

## Outputs

- `outputs/profiles/01...08...csv`: manifest, Parquet/schema evolution, lookup and shapefile evidence.
- `outputs/anomalies/09...11...`: rule registry, anomaly summary and bounded samples.
- `outputs/mappings/12_source_to_target_mapping.csv`: preliminary STM.
- `outputs/reports/NYC_Yellow_Taxi_Source_Survey_and_Data_Quality_Report.md`: final report.

The P99 rules are statistical review flags, not automatic rejection rules. Historical string-code domains are not judged using the current dictionary without version evidence.
