# Scheduled DDS catalog discovery

For the subsequent durable ownership, original-identity recovery and native Mage no-op repairs, including isolated PostgreSQL evidence and four-month examples, see [pipeline repair handover](PIPELINE_REPAIR_HANDOVER.md).

`deployment/scripts/run_dds_incremental.py` scans VALIDATED catalog files within an inclusive source-month range. Defaults remain 2024-01 through 2025-12; configure both bounds for a different catalog horizon. It finds missing older months even when the newest month succeeded. Explicit old-month processing, backfill, recovery, and approved replacement already existed; this entry point improves periodic discovery only.

Range precedence is explicit CLI bounds, then existing process environment, then repository `.env`, then built-in defaults. The controller dotenv loader runs before the trigger resolves environment defaults and preserves existing process variables.

From the repository root, with the controller Python environment and database connection configured:

```powershell
$env:DDS_CATALOG_PATH = 'data/catalog/yellow_taxi_2024_2025.csv'
$env:DDS_FROM_MONTH = '2024-01'
$env:DDS_TO_MONTH = '2025-12'
python deployment/scripts/run_dds_incremental.py --plan
# CLI bounds override DDS_FROM_MONTH / DDS_TO_MONTH:
python deployment/scripts/run_dds_incremental.py --plan --from-month 2024-05 --to-month 2024-12

# Set DDS_EXPECTED_PEAK_BYTES from an actual target disk forecast first.
$env:ALLOW_STAGING_CLEANUP = '1'
python deployment/scripts/run_dds_incremental.py
```

`DDS_CATALOG_PATH` and `DDS_EXPECTED_PEAK_BYTES` remain supported. Plan mode reads the configured database and catalog and takes the controller advisory lock, but creates no control rows or files. It needs no disk forecast. Exit 0 means an executable plan, completed execution, or true no-op; exit 2 means attention is required and nothing was dispatched. Invalid input, lock contention, and controller failures exit nonzero. Treat every nonzero exit as an operator alert. A range with no validated rows is also a no-op unless existing recovery gates require attention. Malformed rows and duplicate month/filename scopes are rejected before dispatch; unvalidated rows cannot become load candidates.

Comparison uses the latest STAGED file attempt whose batch is SUCCESS in `pl_taxi_master` / `yellow_taxi_tripdata`, ordered by batch completion time and batch ID. It does not search for any historical matching checksum. Matching checksum, month, size and schema metadata are skipped without a dummy batch or watermark write. Missing identities are dispatched once in chronological order. A changed checksum blocks the whole plan with filename and last successful batch ID: review evidence and use the existing source-version approval and bound replacement workflow. Discovery never creates approvals, retires versions, or modifies Fact. Even an already approved revision remains an explicit operator replacement operation, rather than an ordinary scheduled load.

Recovery policy is conservative: unresolved production CREATED/RUNNING/STAGED/DBT_RUNNING/RECONCILING/STALE/FAILED batches block ingestion, including batches with no file evidence. A failed file attempt is considered superseded only when every filename in that batch has a later successful production load. CANCELLED batches are terminal; controller staging checks remain authoritative. Cleanup-pending and replacement-pending controller gates also block. Inspect the reported batch IDs, staging, and logs before choosing recovery:

```powershell
# Intact verified staging; controller rechecks downstream gates:
python deployment/scripts/run_24_month_backfill.py --resume-batch 42 --enable-cleanup
# SUCCESS with cleanup pending; do not ingest the file again:
python deployment/scripts/run_24_month_backfill.py --retry-cleanup 42
# Verified lost UNLOGGED staging only; ID is the recovery parent, not an arbitrary attempt:
python deployment/scripts/run_24_month_backfill.py --recover-lost-staging-parent 42 --enable-cleanup
```

Use actual reviewed IDs. Ingestion failures before staging can require manual investigation through existing recovery procedures; the scheduler never discards staging, guesses a resume target, or creates an overlapping retry. Rerun `--plan` after recovery. Execution stops at the first exception; remaining files stay discoverable, while an unfinished batch requires recovery before the next dispatch.

The existing controller lock is held across planning and `run_files`, avoiding nested lock acquisition and races between scheduler/controller invocations. A private catalog snapshot contains only eligible rows, preventing catalog edits during a run from changing its selected identities. Controller ingestion still verifies actual Parquet checksum/schema, allocates scoped batches/versions, invokes DDS tests/reconciliation, atomically commits SUCCESS/watermark, and runs gated cleanup. No controller business rules or watermark writes are added here. A 24-file dispatch retains the existing `--v2-approval-file` gate; this change does not authorize or execute a full24 run.

Run one production scheduler/writer. Independent Mage clients must follow the existing database writer/staging gates; the scheduler advisory lock is cooperative and does not fence arbitrary SQL or clients bypassing those gates. Do not mutate source files while processing; checksum verification catches disagreement at verification time, not arbitrary concurrent file replacement afterward. Publishing catalog updates atomically is recommended; malformed/incomplete snapshots fail closed.

On Windows, register the single monthly task with `deployment/schedules/register_dds_incremental.ps1 -ExpectedPeakBytes <forecast-in-bytes>`. The default schedule is 07:00 local time on the first of the month under the signed-in Windows account. The job starts Docker Desktop if needed, starts the existing taxi PostgreSQL service, checks readiness, and logs its outcome under `logs/scheduled_incremental`. It scans forward from `2024-01` within the validated catalog, using the original controller disk gate when any new file is eligible. Disable the old Mage ingestion trigger when Windows Task Scheduler owns the schedule. Leave the other Mage pipelines available for manual operations.

Operators refresh and validate the catalog against authoritative source bytes and metadata before dispatch. The task compares the validated catalog with the database, so upstream revisions become visible after the catalog is updated. DDS ingestion and OLAP publication remain separate jobs.

Validation: `python -m unittest tests.test_incremental_discovery tests.test_mage_full_orchestration tests.test_backfill_safety_gates` runs offline mocks and contract tests. The blocker query predicate is additionally executed against synthetic in-memory SQLite tables with only bind syntax adapted, covering scope, unresolved attempts, and complete versus partial supersession. Real PostgreSQL query behavior, concurrency, power-loss recovery, and end-to-end production execution remain unverified.
