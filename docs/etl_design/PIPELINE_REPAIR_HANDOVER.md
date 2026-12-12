# Durable ingestion and recovery handover

Follow-up [isolated acceptance evidence](PIPELINE_REPAIR_ACCEPTANCE.md) now covers actual original-A staging/DDS/commit/cleanup, host mixed/repeat paths, populated pre-011 upgrade and two real native Mage graph executions. It also documents the graph-only `context` keyword bug found and fixed after this original handover.

This branch retains the range-discovery commits `ca79cb1` and `952dbaa` and repairs three lifecycle boundaries. No demo database was changed. No real month or full24 load was executed.

## Changed contracts

Apply additive upgrade `sql/migrations/011_durable_ingestion_ownership.sql` to an approved target during a maintenance window before deploying these Python blocks. The generated clean bootstrap includes it; regenerate using `deployment/scripts/build_database_bootstrap.ps1`. Neither upgrade nor bootstrap has been applied to the shared demo database. The base `validate_file` function and upgrade copy are synchronized.

`control.start_owned_batch` creates the batch and binds its existing monthly child in one transaction. It locks staging and parent/child scope, validates production pipeline/source, run state, month and retry lineage, and rejects conflicting or successful ownership. Native Mage creates a one-month tracking parent atomically when no parent ID is supplied. Native ingestion now requires explicit equal source-month bounds; multiple months use the sequential controller. Legacy `control.start_batch` remains available for control/test callers, but production Mage uses the owned API. Unambiguous historical child ownership is backfilled by the upgrade; ambiguous historical ownership requires investigation.

The batch retains `backfill_run_id` and `source_year_month` even when recovery relinks the child. A trigger persists the verified version on the owned child before staging publication. Controller exceptions retrieve the exact run/month link instead of waiting for ingestion to return an ID. An interruption can leave the batch RUNNING and child linked; inspect/recover that same batch rather than creating another attempt. No SUCCESS child can be overwritten by the controller's progress updater.

Lost-staging recovery first reads the original staged filename/version/checksum/schema/size, verifies original Parquet bytes, and constructs a private original-identity catalog. The current catalog can point to B while retained A is supplied explicitly. If A is missing or mismatched, recovery fails before resetting the batch/child/steps or touching staging. Registry/schema and streaming checksum checks remain active. Same-version partial Fact rows are preserved for idempotent recovery; different-version Fact rows, nonempty classification/staging/DQ/reconciliation or unsafe markers block this recovery path. These states need their existing downstream/replacement recovery procedure, not forced clearing. No replacement approval is fabricated.

```powershell
# Use actual reviewed batch IDs and original A, not revised B:
python deployment/scripts/run_24_month_backfill.py --recover-lost-staging-parent 42 `
  --recovery-file D:/retained/immutable_A.parquet --enable-cleanup
```

Native discovery verifies every file in its explicitly requested validated month, independent of watermark. Missing, malformed, duplicate, empty or unvalidated scopes fail instead of becoming no-ops. Version detection compares the latest successful production identity, so a historical A match cannot hide current B. Immutable schema/month/size conflicts are rejected instead of updating the identity registry.

For a verified repeat, `control.close_verified_noop` requires current scoped SUCCESS, reconciliation and completed cleanup evidence, and rejects newer unfinished attempts. It closes the new batch as CANCELLED / ALREADY_PROCESSED, records pending downstream steps as SKIPPED, and reuses prior successful child evidence. A fully reused tracking parent closes with explicit SKIPPED evidence; its validation flags stay PENDING rather than claiming this attempt ran tests. The watermark and Fact stay unchanged. Every downstream native block has a persistent no-op guard, including independently invoked/rerun blocks and the final DDS exporter; no staging, dbt or cleanup body executes. Re-running verification also rechecks the original bytes.

## Four-month demo operations

These are operator examples, not commands executed by this repair. Configure the approved database, reference inputs, source files, staging storage contract, disk forecast and cleanup gate first. The four-month set is exactly `2024-05`, `2024-06`, `2025-05`, `2025-06`; an inclusive range over the full catalog would include additional months.

```powershell
$months = @('2024-05','2024-06','2025-05','2025-06')
$demoCatalog = 'data/catalog/yellow_taxi_demo4_validated.csv'
Import-Csv data/catalog/yellow_taxi_2024_2025.csv |
  Where-Object { $_.source_year_month -in $months } |
  Export-Csv $demoCatalog -NoTypeInformation -Encoding utf8
# This selects existing catalog records; source validation must already be current.
$env:DDS_CATALOG_PATH = $demoCatalog
python deployment/scripts/run_dds_incremental.py --plan --from-month 2024-05 --to-month 2025-06
# After reviewing the plan, use the same bounds without --plan with the established
# DDS_EXPECTED_PEAK_BYTES forecast and ALLOW_STAGING_CLEANUP=1.
```

In native Mage, run one month at a time with both bounds set to the same month and the appropriate validated catalog. Recovery after an intact staged failure still uses `--resume-batch`; SUCCESS with cleanup pending uses `--retry-cleanup`. Revised files remain explicit reviewed replacements. Nothing here authorizes full24 acceptance or changes reporting/Power BI scope.

## Verification and limits

The PostgreSQL fixture is opt-in and destructive only to its own synthetic schemas in database **pipeline_repair_test_96db**. It refuses normal PostgreSQL service ports and connects only to a verified loopback Docker mapping. Never adapt this harness to the shared database. Observed isolated target: container `pipeline-repair-test-96db20261212`, image `postgres:18`, mapping `127.0.0.1:64777` to internal port5432, tmpfs storage, no host mounts. A failed initial attempt to bind port55439 created no running container. Local administrative authentication was abandoned after failure; Docker then supplied the isolated target.

```powershell
# Verify docker inspect/port and the actual database identity before setting this:
$env:PIPELINE_REPAIR_TEST_PORT = '64777'
python -m unittest tests.test_pipeline_repairs_postgres
# Omit PIPELINE_REPAIR_TEST_PORT for offline-only runs:
python -m unittest tests.test_pipeline_repairs tests.test_incremental_discovery `
  tests.test_mage_full_orchestration tests.test_backfill_safety_gates `
  tests.test_backfill_recovery_sql tests.test_olap_reporting_runner tests.test_fact_lifecycle_scope
```

Eight real PostgreSQL tests cover transactional rollback, atomic ownership conflicts and version persistence, controlled interruption immediately after committed creation and retrieval of the same link, latest/scoped history and unresolved failures, immutable metadata rollback, historical-match revision rejection, A/B rejection before reset and original-A re-verification on the owned retry, partial A versus conflicting B Fact rows, and a closed native no-op with unchanged Fact/watermark. The pre-existing source approval/retry lifecycle SQL fixture also passes with its obsolete OLAP step omitted while retaining all six current DDS gates.

Final combined validation passed 97 tests: 89 offline cases (including the original 53) and eight isolated PostgreSQL cases. The dbt minimal contract module requires the repository `tests` directory on `PYTHONPATH` for its existing oracle import. Python dependencies for this run were installed into an untracked temporary directory because the checked-in local venv points to a missing Python installation.

The existing Mage utility suite also passed 11 tests separately (`python -m unittest mage_project.tests.unit.test_task_4_4_utilities`, with `mage_project` on `PYTHONPATH`). After the final checksum change, the 14 focused offline/PostgreSQL repair tests passed again. The disposable container was then stopped and automatically removed; no existing service was stopped or restarted. A future PostgreSQL rerun must create and verify a fresh isolated mapping instead of assuming port64777 remains available.

Native evidence uses the actual block functions directly against isolated PostgreSQL, including real discovery/checksum/filter execution and repeat invocation of all downstream blocks. The fixture seeds prior successful reconciliation/cleanup state; it is not evidence of a newly completed DDS build. This is local block execution, not a running Mage graph executor. Same-A recovery is verified through preparation, retry ownership and checksum/version verification; full restored staging publication, DDS/dbt/reconciliation/commit/cleanup, actual process kill/power loss and live scheduler concurrency remain unverified. No shared database migration or source replacement was performed. Temporary raw logs/dependencies stay outside tracked report material.

A retry interrupted before its original immutable identity is verified can have a durable batch link with no staged file. That state requires operator investigation of the preserved run/month and retry-parent lineage; this lost-staging command deliberately refuses to infer a version or fabricate a fresh overlapping attempt.
