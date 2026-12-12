# Follow-up isolated acceptance — 12 December 2026

This supersedes the staging/DDS recovery and native-graph evidence limits in the original [handover](PIPELINE_REPAIR_HANDOVER.md). Commit `057eb4a` is preserved. The shared demo database, existing services, real source files and branch selection were unchanged.

The follow-up found a real Mage integration bug: the no-op decorator named its positional argument `context`, while Mage also injects a global `context` keyword. Real graph execution failed with `TypeError: load_source_files() got multiple values for argument 'context'`. The wrapper now accepts positional/keyword arguments without reserving that name. The offline regression supplies Mage's injected keyword to every guarded block.

## Environment and reproducible harness

`tests/run_pipeline_repair_e2e.py` runs only inside Docker with `PROJECT_ROOT=/tmp/repair`. It fixes the database target to `repair-pg:5432/pipeline_repair_e2e_96db`, verifies the actual database identity, and refuses an already populated control schema. It generates three synthetic Parquet trips per source month, not real-month samples. It bootstraps and mutates only this dedicated fixture database.

The observed runtime was:

- Private network `pipeline-repair-96db`.
- Dedicated `pipeline-repair-pg-96db`, image `postgis/postgis:16-3.5`, tmpfs database storage, no host mounts or exposed ports; actual database endpoint `172.22.0.2:5432/pipeline_repair_e2e_96db`.
- Dedicated `pipeline-repair-mage-96db`, local image `nyc_taxi_bi-mage:latest`, Mage **0.9.76**, dbt-core **1.8.7**, postgres adapter **1.8.2**. The worktree was mounted read-only at `/workspace`; code was copied into writable `/tmp/repair`. Generated profiles, synthetic data, Mage outputs, dbt artifacts and runtime metadata stayed inside that container.
- A separate `postgres:18` tmpfs fixture, `pipeline-repair-unitpg-96db`, mapped to `127.0.0.1:55565`, reran the eight existing PostgreSQL regression cases against `pipeline_repair_test_96db`.

Reproduction requires fresh containers with these isolated names/aliases, not an existing production Compose stack. Representative provisioning commands:

```powershell
docker network create pipeline-repair-96db
docker run --detach --rm --name pipeline-repair-pg-96db --network pipeline-repair-96db `
  --network-alias repair-pg --tmpfs /var/lib/postgresql/data `
  --env POSTGRES_HOST_AUTH_METHOD=trust --env POSTGRES_DB=pipeline_repair_e2e_96db postgis/postgis:16-3.5
docker run --detach --rm --name pipeline-repair-mage-96db --network pipeline-repair-96db `
  --mount "type=bind,source=$PWD,target=/workspace,readonly" --entrypoint bash nyc_taxi_bi-mage:latest -c 'sleep infinity'
docker exec pipeline-repair-mage-96db python -c "import shutil,pathlib; r=pathlib.Path('/tmp/repair');r.mkdir(exist_ok=True);[shutil.copytree('/workspace/'+n,r/n,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__','target','logs','dbt_packages','.file_versions')) for n in ('deployment','mage_project','dbt_project','sql','tests')]"
docker exec -e PROJECT_ROOT=/tmp/repair pipeline-repair-mage-96db python /tmp/repair/tests/run_pipeline_repair_e2e.py
```

Wait for PostgreSQL readiness first. Never reuse these fixture commands against shared databases. The harness's fixture-only DELETE/TRUNCATE operations simulate partial Fact and transient staging loss; they are not production recovery instructions.

## Observed outcomes

1. **Populated pre-011 upgrade:** loaded bootstrap sources through migration010, created a tracked interrupted attempt labelled `2025-06`, then applied011. The original failed batch acquired the correct durable parent/month; its complete child metadata remained unchanged.
2. **Actual staging and DDS before interruption:** streamed three synthetic `2024-05` rows through the actual Mage/controller ingestion blocks and actual DDS dbt model build. Injected a Python exception before dbt tests, leaving durable Fact and a failed attempt. Removed one synthetic Fact row to retain a strict two-row subset and simulated loss of UNLOGGED staging/classification in this isolated database.
3. **B rejection and full original-A recovery:** pointed the catalog to changed B. Recovery without retained A failed before reset. With explicit original A, the real controller created the bound RETRY, verified the same immutable version, published staging, rebuilt all **16 DDS models**, passed all **15 dbt tests**, reconciled, atomically committed SUCCESS/watermark and completed gated cleanup. Three distinct original source keys were present afterward; the two retained trip keys and A version were preserved. Revised B was neither registered nor published. Physical staging was empty and cleanup status SUCCESS.
4. **Mixed host parent:** processed chronological `2024-05` (skip) plus `2024-06` (three new synthetic rows) using real `run_files`. Parent finalization passed, with six total Fact rows.
5. **Host repeat:** reprocessed only `2024-05` through `run_files`, including its `record_verified_skip` and finalization path. It completed successfully with unchanged Fact count and the entire watermark row unchanged.
6. **Real native graph repeat:** ran `Pipeline.execute_sync` twice with explicit equal `2024-05` bounds, actual graph scheduling, native block tests and persisted output serialization. Each stored final output read through Mage's variable manager was SKIPPED with `dds_committed=false`; the last batch was CANCELLED / ALREADY_PROCESSED. Fact remained six and the watermark row remained unchanged. Instrumentation at actual staging publication, native controller dbt and cleanup gates counted **0 / 0 / 0** dispatches across both graph executions.

Final harness output: `REPAIR_E2E_PASS`, retry batch3, Fact6, native staging/dbt/cleanup counters all0. This is real PostgreSQL16/PostGIS, dbt and Mage-graph evidence, not the earlier direct-block simulation. The prior successful states used for these repeats were produced by this run's actual controller lifecycle.

The existing **89 offline regressions**, **eight isolated PostgreSQL regressions**, and **11 Mage utility tests** also passed separately. The latter needs `mage_project` on `PYTHONPATH`; run it separately to avoid its regular `tests` package shadowing the repository's namespace test package. Raw transient logs remained outside tracked report material.

All three dedicated containers were removed after verification, together with their private network and tmpfs data. No existing service was stopped or restarted. No push, PR, merge, full24 load or real-month load was performed. Actual process termination/power loss, concurrent live scheduling, and full24/performance acceptance remain outside this evidence; the test uses a controlled Python exception and explicit isolated transient-loss simulation.
