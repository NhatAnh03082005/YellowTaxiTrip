"""Build, verify and publish a reporting snapshot from accepted Yellow Taxi DDS."""
from __future__ import annotations

import argparse
from contextlib import closing
import csv
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / 'data/catalog/yellow_taxi_2024_2025.csv'
MONTHS = {
    'demo4': ('2024-05', '2024-06', '2025-05', '2025-06'),
    'full24': tuple(f'{year}-{month:02}' for year in (2024, 2025) for month in range(1, 13)),
}
REQUIRED_TABLES = {
    'olap_daily_kpi', 'olap_monthly_zone_kpi', 'olap_monthly_route_kpi',
    'olap_hourly_revenue', 'olap_event_activity', 'olap_passenger_profile',
    'olap_source_file_coverage', 'olap_source_month_audit',
    'dim_date', 'dim_time', 'dim_zone', 'dim_vendor',
    'dim_payment_type', 'dim_rate_code', 'dim_month', 'dim_hour',
}
REQUIRED_TESTS = {
    'test.yellow_taxi_bi.olap_reporting_parity',
    'test.yellow_taxi_bi.olap_reporting_scope',
}
SCHEMA_PATTERN = re.compile(r'olap_run_[a-z0-9_]{1,50}')
AMOUNT_FIELDS = ('fare', 'tip', 'total')


@dataclass(frozen=True)
class CatalogFile:
    month: str
    filename: str
    sha256: str
    schema_fingerprint: str
    schema_version: str
    content_length: int


def read_catalog_scope(scope, path=CATALOG):
    wanted = MONTHS[scope]
    entries = {}
    with Path(path).open(encoding='utf-8-sig', newline='') as source:
        for row in csv.DictReader(source):
            month = row['source_year_month']
            if month not in wanted:
                continue
            if (month in entries or row['file_name'] != f'yellow_tripdata_{month}.parquet'
                    or row['validation_status'] != 'VALIDATED'
                    or not all(re.fullmatch(r'[0-9a-f]{64}', row[key])
                               for key in ('sha256', 'schema_fingerprint'))
                    or not row['schema_version'] or int(row['content_length']) <= 0):
                raise RuntimeError(f'Invalid catalog entry for {month}')
            entries[month] = CatalogFile(month, row['file_name'], row['sha256'],
                                         row['schema_fingerprint'], row['schema_version'],
                                         int(row['content_length']))
    missing = set(wanted) - entries.keys()
    if missing:
        raise RuntimeError(f'Catalog missing months: {", ".join(sorted(missing))}')
    return [entries[month] for month in wanted]


def verify_dbt_results(path, operation, required=()):
    results = json.loads(path.read_text(encoding='utf-8'))['results']
    node_type, expected_status = {'run': ('model', 'success'), 'test': ('test', 'pass')}[operation]
    if not results:
        raise RuntimeError(f'No {operation} results were produced')
    for row in results:
        if not row['unique_id'].startswith(f'{node_type}.') or row['status'] != expected_status:
            raise RuntimeError(f"Unexpected dbt {operation} result: {row['unique_id']}: {row['status']}")
    missing = set(required) - {row['unique_id'] for row in results}
    if missing:
        raise RuntimeError(f'dbt {operation} missing required nodes: {", ".join(sorted(missing))}')
    return len(results)


def verify_fact_reconciliation(history, actual):
    version = history['file_version_id']
    details = history.get('measure_details') or {}
    if history['source_row_delta'] != 0 or history['trusted_row_delta'] != 0:
        raise RuntimeError(f'Rows are not reconciled for file version {version}')
    tolerances = {f'{side}_{field}_eligible_delta': Decimal(0)
                  for side in ('source', 'trusted') for field in AMOUNT_FIELDS}
    tolerances.update({f'{side}_{field}_delta': Decimal('0.01')
                       for side in ('source', 'trusted') for field in AMOUNT_FIELDS})
    fields = ('fact_rows', 'fact_fare_amount', 'fact_tip_amount', 'fact_total_amount', 'revenue_amount')
    try:
        for name, tolerance in tolerances.items():
            if abs(Decimal(str(details[name]))) > tolerance:
                raise RuntimeError(f'{name} failed reconciliation for file version {version}')
        for name in fields:
            if Decimal(str(actual[name])) != Decimal(str(details[name])):
                raise RuntimeError(f'DDS {name} differs from reconciliation for file version {version}')
        if history['fact_rows'] != actual['fact_rows']:
            raise RuntimeError(f'DDS fact_rows differs from history for file version {version}')
    except (KeyError, TypeError, InvalidOperation) as error:
        raise RuntimeError(f'Reconciliation evidence missing or invalid for file version {version}') from error


def lock_dds(cursor):
    # Match the controller's locks before taking relation locks. All lock acquisitions fail
    # immediately on contention. Share locks still permit dbt readers in other connections.
    for name in ('yellow_taxi_olap_reporting', 'yellow_taxi_backfill_runner', 'yellow_taxi_staging_writer'):
        cursor.execute('SELECT pg_try_advisory_xact_lock(hashtext(%s)) AS acquired', (name,))
        if not cursor.fetchone()['acquired']:
            raise RuntimeError(f'DDS or reporting writer is active ({name}); retry in a quiet window')
    cursor.execute("""
        LOCK TABLE control.etl_batch, control.etl_file, control.etl_replacement,
          control.etl_backfill_run, control.etl_backfill_file,
          control.source_file_version, control.file_reconciliation_history,
          dds.fact_taxi_trip, dds.dim_date, dds.dim_time, dds.dim_zone,
          dds.dim_vendor, dds.dim_payment_type, dds.dim_rate_code
        IN SHARE MODE NOWAIT
    """)
    cursor.execute("""
        SELECT b.batch_id
        FROM control.etl_batch b
        LEFT JOIN control.etl_replacement r USING (batch_id)
        WHERE b.status IN ('CREATED', 'RUNNING', 'STAGED', 'DBT_RUNNING', 'RECONCILING', 'STALE')
           OR (r.batch_id IS NOT NULL AND b.status <> 'SUCCESS')
        ORDER BY b.batch_id LIMIT 1
    """)
    active = cursor.fetchone()
    if active:
        raise RuntimeError(f"DDS batch {active['batch_id']} is unfinished; resolve it before reporting")


def get_dds_manifest(cursor, files):
    # Older DDS snapshots predate the ownership columns. Reading them through
    # to_jsonb keeps those snapshots readable, with a unique legacy child required.
    cursor.execute("""
        WITH latest AS (
            SELECT DISTINCT ON (f.source_file)
                   f.source_file, f.file_version_id, f.batch_id, f.source_year_month AS staged_month,
                   b.pipeline_name, b.source_name, b.ended_at,
                   (to_jsonb(b)->>'backfill_run_id')::bigint AS owner_run_id,
                   to_jsonb(b)->>'source_year_month' AS owner_month
            FROM control.etl_file f
            JOIN control.etl_batch b USING (batch_id)
            WHERE f.source_file = ANY(%s) AND b.status = 'SUCCESS'
              AND b.pipeline_name = 'pl_taxi_master' AND b.source_name = 'yellow_taxi_tripdata'
              AND f.file_status = 'STAGED' AND f.file_version_id IS NOT NULL
            ORDER BY f.source_file, b.ended_at DESC NULLS LAST, b.batch_id DESC
        )
        SELECT l.source_file, v.source_year_month, l.batch_id, l.file_version_id,
               v.source_file_sha256, v.schema_fingerprint, v.schema_version, v.content_length,
               h.successful_batch_id, h.source_rows, h.fact_rows, h.source_row_delta,
               h.trusted_row_delta, h.measure_details,
               l.staged_month = v.source_year_month
                   AND (l.owner_run_id IS NULL) = (l.owner_month IS NULL)
                   AND (l.owner_month IS NULL OR l.owner_month = v.source_year_month)
                   AND cleanup.scope_ok AS cleanup_scope_ok,
               cleanup.pending AS cleanup_pending
        FROM latest l
        JOIN control.source_file_version v ON v.file_version_id = l.file_version_id
            AND v.source_file = l.source_file
        LEFT JOIN control.file_reconciliation_history h ON h.file_version_id = l.file_version_id
        CROSS JOIN LATERAL (
            SELECT count(*) = 1 AND bool_and(
                       c.source_year_month = v.source_year_month
                       AND c.file_version_id IS NOT DISTINCT FROM l.file_version_id
                       AND r.pipeline_name = l.pipeline_name AND r.source_name = l.source_name
                       AND c.source_year_month BETWEEN r.source_month_from AND r.source_month_to
                       -- Legacy Mage could create the parent after Staging, before DDS finished.
                       AND r.started_at <= l.ended_at
                       AND (l.owner_run_id IS NOT NULL
                            OR r.validation_evidence->>'outcome' IS DISTINCT FROM 'SKIPPED')
                       AND NOT EXISTS (
                           SELECT 1 FROM control.etl_batch skipped
                           WHERE skipped.pipeline_name = l.pipeline_name AND skipped.source_name = l.source_name
                             AND skipped.status = 'CANCELLED' AND skipped.error_code = 'ALREADY_PROCESSED'
                             AND skipped.ended_at >= l.ended_at
                             AND to_jsonb(skipped)->>'backfill_run_id' = c.backfill_run_id::text
                             AND to_jsonb(skipped)->>'source_year_month' = c.source_year_month
                       )
                   ) AS scope_ok,
                   bool_or(c.status IS DISTINCT FROM 'SUCCESS'
                           OR c.cleanup_status IS DISTINCT FROM 'SUCCESS') AS pending
            FROM control.etl_backfill_file c
            JOIN control.etl_backfill_run r USING (backfill_run_id)
            WHERE c.batch_id = l.batch_id
              AND (l.owner_run_id IS NULL OR c.backfill_run_id = l.owner_run_id)
        ) cleanup
    """, ([entry.filename for entry in files],))
    by_file = {row['source_file']: dict(row) for row in cursor.fetchall()}
    for entry in files:
        row = by_file.get(entry.filename)
        if not row:
            raise RuntimeError(f'No successful DDS batch for {entry.filename}')
        expected = (entry.month, entry.sha256, entry.schema_fingerprint,
                    entry.schema_version, entry.content_length)
        fields = ('source_year_month', 'source_file_sha256', 'schema_fingerprint',
                  'schema_version', 'content_length')
        if tuple(row[name] for name in fields) != expected:
            raise RuntimeError(f'Latest successful DDS version differs from the catalog for {entry.filename}')
        if row['successful_batch_id'] != row['batch_id'] or row['measure_details'] is None:
            raise RuntimeError(f'Successful DDS batch lacks reconciliation evidence for {entry.filename}')
        if not row.pop('cleanup_scope_ok'):
            raise RuntimeError(f'Successful DDS batch lacks matching cleanup evidence for {entry.filename}')
        if row['cleanup_pending']:
            raise RuntimeError(f'Successful DDS batch still needs cleanup for {entry.filename}')
    return [by_file[entry.filename] for entry in files]


def verify_dds_manifest(cursor, manifest):
    versions = [row['file_version_id'] for row in manifest]
    batches = [row['successful_batch_id'] for row in manifest]
    cursor.execute("""
        WITH requested AS (
            SELECT * FROM unnest(%s::bigint[], %s::bigint[]) AS input(file_version_id, verified_batch_id)
        )
        SELECT file_version_id, count(*) AS fact_rows,
               count(*) FILTER (WHERE f.batch_id IS DISTINCT FROM r.verified_batch_id) AS unverified_batch_rows,
               coalesce(sum(fare_amount), 0) AS fact_fare_amount,
               coalesce(sum(tip_amount), 0) AS fact_tip_amount,
               coalesce(sum(total_amount), 0) AS fact_total_amount,
               coalesce(sum(revenue_amount), 0) AS revenue_amount
        FROM dds.fact_taxi_trip f
        JOIN requested r USING (file_version_id)
        GROUP BY file_version_id
    """, (versions, batches))
    actual = {row['file_version_id']: row for row in cursor.fetchall()}
    empty = dict.fromkeys(('fact_rows', 'fact_fare_amount', 'fact_tip_amount',
                          'fact_total_amount', 'revenue_amount'), 0)
    for row in manifest:
        totals = actual.get(row['file_version_id'], empty)
        if totals.get('unverified_batch_rows', 0):
            raise RuntimeError(f"Fact contains rows from a different attempt for {row['source_file']}")
        verify_fact_reconciliation(row, totals)


def dbt_snapshot(executable, artifacts, schema, manifest, environment):
    profiles = artifacts / 'profiles'
    profiles.mkdir()
    shutil.copyfile(ROOT / 'dbt_project/profiles.yml.example', profiles / 'profiles.yml')
    variables = {
        'dbt_minimal_mode': True,
        'olap_reporting_enabled': True,
        'olap_reporting_schema': schema,
        'olap_file_version_ids': [row['file_version_id'] for row in manifest],
        'olap_source_months': [row['source_year_month'] for row in manifest],
    }
    counts = {}
    for operation, selector in (('run', 'olap_reporting_build'), ('test', 'olap_reporting_tests')):
        target = artifacts / f'{operation}_target'
        command = [
            executable, '--log-path', str(artifacts / f'{operation}_logs'),
            operation, '--selector', selector, '--target-path', str(target),
            '--project-dir', str(ROOT / 'dbt_project'), '--profiles-dir', str(profiles),
            '--vars', json.dumps(variables),
        ]
        subprocess.run(command, cwd=ROOT, env=environment, check=True)
        required = REQUIRED_TESTS if operation == 'test' else ()
        counts[operation] = verify_dbt_results(target / 'run_results.json', operation, required)
    return counts


def verify_tables(cursor, schema):
    cursor.execute("""
        SELECT tablename AS table_name FROM pg_tables
        WHERE schemaname = %s
        ORDER BY tablename
    """, (schema,))
    tables = [row['table_name'] for row in cursor.fetchall()]
    if not all(re.fullmatch(r'[a-z_][a-z0-9_]*', name) for name in tables):
        raise RuntimeError('Unexpected table name in the reporting schema')
    missing = REQUIRED_TABLES - set(tables)
    if missing:
        raise RuntimeError(f'Missing physical reporting tables: {", ".join(sorted(missing))}')
    if not SCHEMA_PATTERN.fullmatch(schema):
        raise RuntimeError('Invalid reporting schema name')
    return tables


def publish(cursor, snapshot, reader_role):
    from psycopg2 import sql
    from psycopg2.extras import Json

    cursor.execute('CREATE SCHEMA IF NOT EXISTS olap')
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS olap.reporting_publication (
            scope text PRIMARY KEY CHECK (scope IN ('demo4', 'full24')),
            snapshot_schema name NOT NULL UNIQUE,
            published_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            manifest jsonb NOT NULL
        )
    """)
    if reader_role:
        cursor.execute(sql.SQL('GRANT USAGE ON SCHEMA olap, {} TO {}').format(
            sql.Identifier(snapshot['snapshot_schema']), sql.Identifier(reader_role)))
        cursor.execute(sql.SQL('GRANT SELECT ON olap.reporting_publication TO {}').format(
            sql.Identifier(reader_role)))
        cursor.execute(sql.SQL('GRANT SELECT ON ALL TABLES IN SCHEMA {} TO {}').format(
            sql.Identifier(snapshot['snapshot_schema']), sql.Identifier(reader_role)))
    cursor.execute("""
        INSERT INTO olap.reporting_publication (scope, snapshot_schema, manifest)
        VALUES (%s, %s, %s) ON CONFLICT (scope) DO UPDATE SET
          snapshot_schema = EXCLUDED.snapshot_schema, manifest = EXCLUDED.manifest,
          published_at = clock_timestamp()
        RETURNING published_at
    """, (snapshot['scope'], snapshot['snapshot_schema'], Json(snapshot)))
    return cursor.fetchone()['published_at'].isoformat()


def export_publication(cursor, scope, destination, data_kind):
    from psycopg2 import sql

    cursor.execute("""
        SELECT snapshot_schema, published_at, manifest
        FROM olap.reporting_publication WHERE scope = %s
    """, (scope,))
    publication = cursor.fetchone()
    if not publication:
        raise RuntimeError(f'No verified reporting snapshot has been published for {scope}')
    schema = publication['snapshot_schema']
    snapshot = publication['manifest']
    if snapshot.get('data_kind') != data_kind:
        raise RuntimeError(f'Published data kind differs from the current database for {schema}')
    tables = verify_tables(cursor, schema)
    if tables != snapshot['tables'] or schema != snapshot['snapshot_schema']:
        raise RuntimeError(f'Published table inventory no longer matches manifest for {schema}')
    destination = Path(destination).resolve()
    if destination.exists():
        raise FileExistsError(f'Export destination already exists: {destination}')
    with TemporaryDirectory(prefix='.olap-export-', dir=destination.parent) as work:
        package = Path(work) / 'snapshot'
        package.mkdir()
        files = []
        for name in tables:
            path = package / f'{name}.csv'
            query = sql.SQL(r"""COPY {}.{} TO STDOUT WITH (FORMAT CSV, HEADER true,
                                  ENCODING 'UTF8', NULL '\N')""").format(
                sql.Identifier(schema), sql.Identifier(name))
            with path.open('wb') as output:
                cursor.copy_expert(query.as_string(cursor), output)
            with path.open('rb') as output:
                digest = hashlib.file_digest(output, 'sha256').hexdigest()
            files.append({'name': path.name, 'bytes': path.stat().st_size, 'sha256': digest})
        write_json(package / 'manifest.json', {
            **snapshot, 'published_at': publication['published_at'].isoformat(), 'files': files,
        })
        package.rename(destination)
    return destination


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def git_head():
    try:
        return subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True,
                                       stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def settings():
    # The host connects through the published port, not the Compose service name.
    controller_host = os.environ.get('POSTGRES_HOST', '127.0.0.1')
    dotenv = ROOT / '.env'
    if dotenv.is_file():
        for line in dotenv.read_text(encoding='utf-8-sig').splitlines():
            key, separator, value = line.partition('=')
            if separator and not key.lstrip().startswith('#'):
                os.environ.setdefault(key.strip(), value.strip())
    os.environ['POSTGRES_HOST'] = controller_host
    os.environ['POSTGRES_PORT'] = os.environ.get('POSTGRES_HOST_PORT', os.environ.get('POSTGRES_PORT', '5433'))
    os.environ['DBT_HOST'] = os.environ['POSTGRES_HOST']
    os.environ['DBT_PORT'] = os.environ['POSTGRES_PORT']
    os.environ.setdefault('POSTGRES_PASSWORD', '')


def main():
    from psycopg2 import Error
    from psycopg2.extras import RealDictCursor
    from run_24_month_backfill import connection, dbt_environment, dbt_executable

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scope', required=True, choices=MONTHS)
    parser.add_argument('--expect-database', required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check-only', action='store_true', help='Verify scope and DDS without building')
    mode.add_argument('--export-to', type=Path, help='Export the published snapshot into a new directory')
    parser.add_argument('--dbt', help='Path to a working dbt executable')
    parser.add_argument('--reader-role', help='Existing reporting reader role to grant access to')
    args = parser.parse_args()
    settings()
    if os.environ.get('POSTGRES_DB') != args.expect_database or not os.environ.get('POSTGRES_USER'):
        parser.error('Set POSTGRES_DB and POSTGRES_USER for the intended target; database must match --expect-database')

    run_id = datetime.now(timezone.utc).strftime('%Y%m%dt%H%M%S').lower() + '_' + uuid4().hex[:10]
    schema = 'olap_run_' + run_id
    artifacts = ROOT / 'data/work/olap_reporting' / run_id
    snapshot = None
    try:
        with closing(connection()) as conn, conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cursor:
                if args.export_to:
                    cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
                cursor.execute('SELECT current_database() AS db')
                if cursor.fetchone()['db'] != args.expect_database:
                    raise RuntimeError('Connected database differs from --expect-database')
                cursor.execute("SELECT to_regclass('qa_fixture.provenance') IS NOT NULL AS is_fixture")
                data_kind = 'synthetic_fixture' if cursor.fetchone()['is_fixture'] else 'dds'
                if args.export_to:
                    print(export_publication(cursor, args.scope, args.export_to, data_kind))
                    return
                lock_dds(cursor)
                manifest = get_dds_manifest(cursor, read_catalog_scope(args.scope))
                verify_dds_manifest(cursor, manifest)
                sources = [{key: row[key] for key in (
                    'source_file', 'source_year_month', 'source_file_sha256', 'file_version_id',
                    'batch_id', 'schema_version', 'schema_fingerprint', 'content_length',
                    'source_rows', 'fact_rows',
                )} for row in manifest]
                if args.check_only:
                    print(json.dumps({'scope': args.scope, 'data_kind': data_kind, 'sources': sources}, indent=2))
                    return
                artifacts.mkdir(parents=True, exist_ok=False)
                print(f'Building {schema} in {args.expect_database}; artifacts: {artifacts}', flush=True)
                counts = dbt_snapshot(args.dbt or dbt_executable(), artifacts, schema,
                                      manifest, dbt_environment())
                snapshot = {
                    'scope': args.scope,
                    'snapshot_schema': schema,
                    'data_kind': data_kind,
                    'sources': sources,
                    'tables': verify_tables(cursor, schema),
                    'dbt_runs': counts,
                    'git_head': git_head(),
                }
                snapshot['published_at'] = publish(cursor, snapshot, args.reader_role)
        print(f'Published {schema} for {args.scope}', flush=True)
        try:
            write_json(artifacts / 'publication.json', snapshot)
        except OSError as error:
            print(f'Published in PostgreSQL; could not save local publication artifact: {error}', flush=True)
    except (Error, OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f'Reporting failed: {error}\n')


if __name__ == '__main__':
    main()
