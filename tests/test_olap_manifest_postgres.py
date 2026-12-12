"""Opt-in manifest SQL regressions using transaction-local PostgreSQL tables.

Set OLAP_MANIFEST_TEST_DSN to an explicit loopback QA database DSN, then run:
    python -m unittest discover -s tests -p test_olap_manifest_postgres.py -v

The database name must contain a separate qa, test or fixture token. Normal
service ports 5432/5433 are refused. No production schema is created or changed;
every fixture table is TEMP and the connection is rolled back after each test.
"""
import ipaddress
import os
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from deployment.scripts import run_olap_reporting as reporting


class ControlTempCursor:
    """Run the production SELECT unchanged except for its fixture namespace."""

    def __init__(self, cursor):
        self.cursor = cursor

    def execute(self, statement, parameters=None):
        if not re.match(r'\s*(WITH|SELECT)\b', statement, re.IGNORECASE):
            raise AssertionError('The manifest adapter only permits SELECT statements')
        self.cursor.execute(re.sub(r'\bcontrol\.', 'pg_temp.', statement), parameters)

    def fetchall(self):
        return self.cursor.fetchall()

    def fetchone(self):
        return self.cursor.fetchone()


@unittest.skipUnless(os.environ.get('OLAP_MANIFEST_TEST_DSN'),
                     'Explicit isolated OLAP manifest PostgreSQL DSN not configured')
class OlapManifestPostgres(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import psycopg2
        from psycopg2.extensions import parse_dsn
        from psycopg2.extras import RealDictCursor

        cls.psycopg2, cls.cursor_type = psycopg2, RealDictCursor
        cls.dsn = os.environ['OLAP_MANIFEST_TEST_DSN']
        settings = parse_dsn(cls.dsn)
        host = settings.get('host', '')
        hostaddr = settings.get('hostaddr')
        if host not in ('127.0.0.1', '::1', 'localhost'):
            raise RuntimeError('OLAP manifest tests require an explicit loopback host')
        if hostaddr and not ipaddress.ip_address(hostaddr).is_loopback:
            raise RuntimeError('OLAP manifest tests require a loopback hostaddr')
        port = settings.get('port', '')
        if not port.isdigit() or int(port) in (5432, 5433) or not 1 <= int(port) <= 65535:
            raise RuntimeError('OLAP manifest tests require an explicit isolated QA port')
        cls.database = settings.get('dbname', '')
        if not re.search(r'(^|_)(qa|test|fixture)(_|$)', cls.database, re.IGNORECASE):
            raise RuntimeError('OLAP manifest database name must identify a QA/test/fixture database')
        if settings.get('service'):
            raise RuntimeError('Service-based DSNs are not accepted by these isolated tests')

    def setUp(self):
        self.connection = self.psycopg2.connect(
            self.dsn, connect_timeout=5, application_name='yellowtaxi_olap_manifest_tests')
        self.addCleanup(self.connection.close)
        self.addCleanup(self.connection.rollback)
        self.cursor = self.connection.cursor(cursor_factory=self.cursor_type)
        self.addCleanup(self.cursor.close)
        self.cursor.execute('SELECT current_database() AS database')
        self.assertEqual(self.cursor.fetchone()['database'], self.database)
        self.cursor.execute("SET LOCAL statement_timeout = '5s'; SET LOCAL lock_timeout = '1s'")
        self.cursor.execute("""
            CREATE TEMP TABLE etl_batch (
                batch_id bigint PRIMARY KEY, pipeline_name text, source_name text,
                status text, ended_at timestamptz, error_code text,
                backfill_run_id bigint, source_year_month char(7),
                started_at timestamptz DEFAULT '2026-01-01T00:00:00Z');
            CREATE TEMP TABLE etl_file (
                etl_file_id bigint GENERATED ALWAYS AS IDENTITY,
                batch_id bigint, source_file text, source_year_month char(7),
                file_version_id bigint, file_status text);
            CREATE TEMP TABLE etl_backfill_run (
                backfill_run_id bigint PRIMARY KEY, pipeline_name text, source_name text,
                source_month_from char(7), source_month_to char(7), status text,
                dds_validation_status text, validation_evidence jsonb,
                started_at timestamptz DEFAULT '2026-01-01T00:00:00Z');
            CREATE TEMP TABLE etl_backfill_file (
                backfill_run_id bigint, source_year_month char(7), file_version_id bigint,
                batch_id bigint, status text, cleanup_status text,
                PRIMARY KEY (backfill_run_id, source_year_month));
            CREATE TEMP TABLE source_file_version (
                file_version_id bigint PRIMARY KEY, source_file text,
                source_year_month char(7), source_file_sha256 text,
                schema_fingerprint text, schema_version text, content_length bigint);
            CREATE TEMP TABLE file_reconciliation_history (
                file_version_id bigint PRIMARY KEY, successful_batch_id bigint,
                source_rows bigint, fact_rows bigint, source_row_delta bigint,
                trusted_row_delta bigint, measure_details jsonb);
        """)
        self.adapter = ControlTempCursor(self.cursor)
        self.entry = reporting.CatalogFile('2024-06', 'yellow_tripdata_2024-06.parquet',
                                           'a' * 64, 'b' * 64, 'fixture_v1', 100)
        self.version(4)
        self.batch(5, 10, '2026-01-02T00:00:00Z')
        self.parent(10)
        self.child(10)
        self.history(4, 5)

    def version(self, version, sha=None):
        self.cursor.execute('INSERT INTO pg_temp.source_file_version VALUES (%s,%s,%s,%s,%s,%s,%s)',
                            (version, self.entry.filename, self.entry.month, sha or self.entry.sha256,
                             self.entry.schema_fingerprint, self.entry.schema_version,
                             self.entry.content_length))

    def batch(self, batch, run, ended, version=4, pipeline='pl_taxi_master',
              source='yellow_taxi_tripdata'):
        self.cursor.execute('INSERT INTO pg_temp.etl_batch VALUES (%s,%s,%s,%s,%s,NULL,%s,%s)',
                            (batch, pipeline, source, 'SUCCESS', ended, run, self.entry.month))
        self.cursor.execute('INSERT INTO pg_temp.etl_file '
                            '(batch_id,source_file,source_year_month,file_version_id,file_status) '
                            'VALUES (%s,%s,%s,%s,%s)',
                            (batch, self.entry.filename, self.entry.month, version, 'STAGED'))

    def parent(self, run, marker='{}'):
        self.cursor.execute('INSERT INTO pg_temp.etl_backfill_run VALUES '
                            '(%s,%s,%s,%s,%s,%s,%s,%s::jsonb)',
                            (run, 'pl_taxi_master', 'yellow_taxi_tripdata', self.entry.month,
                             self.entry.month, 'SUCCESS', 'SUCCESS', marker))

    def child(self, run, batch=5, version=4):
        self.cursor.execute('INSERT INTO pg_temp.etl_backfill_file VALUES (%s,%s,%s,%s,%s,%s)',
                            (run, self.entry.month, version, batch, 'SUCCESS', 'SUCCESS'))

    def history(self, version, batch):
        self.cursor.execute('INSERT INTO pg_temp.file_reconciliation_history VALUES '
                            '(%s,%s,1,1,0,0,%s::jsonb) ON CONFLICT (file_version_id) '
                            'DO UPDATE SET successful_batch_id=EXCLUDED.successful_batch_id',
                            (version, batch, '{}'))

    def manifest(self):
        return reporting.get_dds_manifest(self.adapter, [self.entry])

    def reject_cleanup(self):
        with self.assertRaisesRegex(RuntimeError, '(?i)cleanup'):
            self.manifest()

    def legacy_schema(self):
        self.cursor.execute('ALTER TABLE pg_temp.etl_batch DROP COLUMN backfill_run_id, '
                            'DROP COLUMN source_year_month')

    def test_owned_original_is_valid_with_reused_alias(self):
        self.parent(11, '{"outcome":"SKIPPED"}')
        self.child(11)
        self.assertEqual(self.manifest()[0]['batch_id'], 5)

    def test_missing_owned_original_is_not_replaced_by_successful_alias(self):
        self.cursor.execute('DELETE FROM pg_temp.etl_backfill_file')
        self.parent(11, '{"outcome":"SKIPPED"}')
        self.child(11)
        self.reject_cleanup()

    def test_missing_child_has_no_cleanup_evidence(self):
        self.cursor.execute('DELETE FROM pg_temp.etl_backfill_file')
        self.reject_cleanup()

    def test_wrong_child_scope_or_status_is_rejected(self):
        cases = (
            ("status='PENDING'",), ("status='FAILED'",),
            ("cleanup_status='PENDING'",), ("cleanup_status='RUNNING'",),
            ("cleanup_status='FAILED'",), ("source_year_month='2024-05'",),
            ('file_version_id=99',), ('file_version_id=NULL',), ('batch_id=99',),
        )
        for (assignment,) in cases:
            with self.subTest(assignment=assignment):
                self.cursor.execute('SAVEPOINT fixture_case')
                try:
                    self.cursor.execute('UPDATE pg_temp.etl_backfill_file SET ' + assignment)
                    self.reject_cleanup()
                finally:
                    self.cursor.execute('ROLLBACK TO SAVEPOINT fixture_case')
                    self.cursor.execute('RELEASE SAVEPOINT fixture_case')

    def test_missing_or_partial_owner_never_uses_another_child(self):
        for assignment in ('backfill_run_id=99', "source_year_month='2024-05'",
                           'backfill_run_id=NULL', 'source_year_month=NULL'):
            with self.subTest(assignment=assignment):
                self.cursor.execute('SAVEPOINT fixture_case')
                try:
                    self.cursor.execute('UPDATE pg_temp.etl_batch SET ' + assignment)
                    self.reject_cleanup()
                finally:
                    self.cursor.execute('ROLLBACK TO SAVEPOINT fixture_case')
                    self.cursor.execute('RELEASE SAVEPOINT fixture_case')

    def test_parent_identity_and_month_scope_must_match(self):
        for assignment in ("pipeline_name='other_pipeline'", "source_name='other_source'",
                           "source_month_from='2024-07'", "source_month_to='2024-05'"):
            with self.subTest(assignment=assignment):
                self.cursor.execute('SAVEPOINT fixture_case')
                try:
                    self.cursor.execute('UPDATE pg_temp.etl_backfill_run SET ' + assignment)
                    self.reject_cleanup()
                finally:
                    self.cursor.execute('ROLLBACK TO SAVEPOINT fixture_case')
                    self.cursor.execute('RELEASE SAVEPOINT fixture_case')

    def test_completed_month_does_not_require_whole_parent_run_success(self):
        self.cursor.execute("UPDATE pg_temp.etl_backfill_run SET status='RUNNING', "
                            "dds_validation_status='PENDING'")
        self.assertEqual(self.manifest()[0]['batch_id'], 5)

    def test_pre_011_schema_accepts_one_exact_legacy_child(self):
        self.legacy_schema()
        self.assertEqual(self.manifest()[0]['batch_id'], 5)

    def test_null_owner_rows_accept_one_exact_legacy_child(self):
        self.cursor.execute('UPDATE pg_temp.etl_batch SET backfill_run_id=NULL, source_year_month=NULL')
        self.assertEqual(self.manifest()[0]['batch_id'], 5)

    def test_pre_011_schema_refuses_ambiguous_children(self):
        self.parent(11)
        self.child(11)
        self.legacy_schema()
        self.reject_cleanup()

    def test_pre_011_schema_refuses_known_reused_alias(self):
        self.cursor.execute("UPDATE pg_temp.etl_backfill_run SET "
                            "validation_evidence='{\"outcome\":\"SKIPPED\"}'::jsonb")
        self.legacy_schema()
        self.reject_cleanup()

    def test_legacy_parent_created_during_batch_is_valid(self):
        self.cursor.execute("UPDATE pg_temp.etl_backfill_run SET started_at='2026-01-01T12:00:00Z'")
        self.legacy_schema()
        self.assertEqual(self.manifest()[0]['batch_id'], 5)

    def test_legacy_child_from_a_run_created_after_batch_completion_is_rejected(self):
        self.cursor.execute("UPDATE pg_temp.etl_backfill_run SET started_at='2026-01-03T00:00:00Z'")
        self.legacy_schema()
        self.reject_cleanup()

    def test_null_owner_refuses_alias_proven_by_cancelled_attempt(self):
        self.cursor.execute('UPDATE pg_temp.etl_batch SET backfill_run_id=NULL, source_year_month=NULL')
        self.cursor.execute('DELETE FROM pg_temp.etl_backfill_file')
        self.parent(11)
        self.child(11)
        self.batch(15, 11, '2026-01-03T00:00:00Z')
        self.cursor.execute("UPDATE pg_temp.etl_batch SET status='CANCELLED', "
                            "error_code='ALREADY_PROCESSED' WHERE batch_id=15")
        self.cursor.execute("UPDATE pg_temp.etl_file SET file_status='SKIPPED_ALREADY_PROCESSED' "
                            "WHERE batch_id=15")
        self.reject_cleanup()

    def test_foreign_pipeline_or_source_cannot_shadow_target_dds(self):
        for pipeline, source in (('other_pipeline', 'yellow_taxi_tripdata'),
                                 ('pl_taxi_master', 'other_source')):
            with self.subTest(pipeline=pipeline, source=source):
                self.cursor.execute('SAVEPOINT fixture_case')
                try:
                    self.batch(9, 19, '2026-01-03T00:00:00Z', pipeline=pipeline, source=source)
                    self.assertEqual(self.manifest()[0]['batch_id'], 5)
                finally:
                    self.cursor.execute('ROLLBACK TO SAVEPOINT fixture_case')
                    self.cursor.execute('RELEASE SAVEPOINT fixture_case')

    def test_foreign_batch_alone_is_not_a_successful_dds_batch(self):
        self.cursor.execute("UPDATE pg_temp.etl_batch SET source_name='other_source'")
        with self.assertRaisesRegex(RuntimeError, 'No successful DDS batch'):
            self.manifest()

    def test_latest_uses_completion_time_before_batch_id(self):
        self.batch(9, 19, '2026-01-01T00:00:00Z')
        self.parent(19)
        self.child(19, batch=9)
        self.assertEqual(self.manifest()[0]['batch_id'], 5)

    def test_null_completion_time_does_not_shadow_known_completion(self):
        self.batch(9, 19, None)
        self.parent(19)
        self.child(19, batch=9)
        self.assertEqual(self.manifest()[0]['batch_id'], 5)

    def test_equal_completion_time_uses_larger_batch_id(self):
        self.batch(9, 19, '2026-01-02T00:00:00Z')
        self.parent(19)
        self.child(19, batch=9)
        self.history(4, 9)
        self.assertEqual(self.manifest()[0]['batch_id'], 9)

    def test_latest_invalid_publication_never_falls_back_to_old_valid_version(self):
        self.version(6, 'c' * 64)
        self.batch(9, 19, '2026-01-03T00:00:00Z', version=6)
        self.parent(19)
        self.history(6, 9)
        # Version 6 lacks cleanup and differs from the old catalog. Filtering
        # eligibility before choosing latest would wrongly reuse valid version 4.
        with self.assertRaises(RuntimeError):
            self.manifest()

    def test_latest_catalog_version_with_missing_cleanup_is_rejected(self):
        self.batch(9, 19, '2026-01-03T00:00:00Z')
        self.parent(19)
        self.history(4, 9)
        self.reject_cleanup()


if __name__ == '__main__':
    unittest.main()
