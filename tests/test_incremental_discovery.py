"""Offline planner and controller handoff tests; no database is contacted."""
import csv
import importlib.util
import io
import sqlite3
from pathlib import Path
import sys
import tempfile
import unittest
from contextlib import nullcontext
from unittest.mock import patch

from tests.test_backfill_safety_gates import load_runner


def load_trigger():
    runner = load_runner()
    path = Path(__file__).resolve().parents[1] / 'deployment/scripts/run_dds_incremental.py'
    with patch.dict(sys.modules, {'run_24_month_backfill': runner}):
        spec = importlib.util.spec_from_file_location('incremental_test', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return module


def row(month='2024-01', sha='a'):
    return dict(source_year_month=month, file_name='yellow_tripdata_{}.parquet'.format(month),
        source_url='https://example.org/file', content_length='100', last_modified='2024-01-01T00:00:00+00:00',
        sha256=sha * 64, schema_fingerprint='b' * 64, schema_version='v1',
        local_path='data/file.parquet', validation_status='VALIDATED')


def success(item, batch=1):
    return dict(source_file=item['file_name'], source_year_month=item['source_year_month'],
        source_file_sha256=item['sha256'], content_length=100,
        schema_fingerprint=item['schema_fingerprint'], schema_version='v1', file_version_id=batch,
        batch_id=batch)


def catalog(rows):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(row()))
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


class IncrementalDiscovery(unittest.TestCase):
    def setUp(self):
        self.module = load_trigger()

    def test_old_missing_and_multiple_months_sorted_once(self):
        rows = [row('2024-03'), row('2024-01'), row('2024-02')]
        selected = self.module.read_catalog(catalog(rows), '2024-01', '2024-12')
        result = self.module.plan(selected, [success(rows[0])])
        self.assertEqual([r['source_year_month'] for r in result['pending']], ['2024-01', '2024-02'])

    def test_revision_and_historical_checksum_do_not_skip(self):
        old, newest = row(), row('2024-12')
        latest = success(row(sha='c'), 2)
        result = self.module.plan([old, newest], [latest, success(newest, 3)])
        self.assertEqual(result['pending'], [])
        self.assertEqual(len(result['attention']), 1)
        self.assertIn('approval', result['attention'][0]['action'])

    def test_metadata_mismatch_blocks(self):
        prior = success(row())
        prior['content_length'] = 101
        self.assertTrue(self.module.plan([row()], [prior])['attention'])

    def test_catalog_range_and_unvalidated(self):
        unvalidated = row('2024-02')
        unvalidated['validation_status'] = 'PENDING'
        self.assertEqual(self.module.read_catalog(catalog([row(), unvalidated]), '2024-02', '2024-03'), [])

    def test_bad_catalogs(self):
        for field, value in [('sha256', ''), ('content_length', '0'),
                             ('file_name', 'other.parquet'), ('last_modified', 'invalid'),
                             ('schema_version', ''), ('source_year_month', '2024-13')]:
            bad = row()
            bad[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.module.read_catalog(catalog([bad]), '2024-01', '2024-12')
        with self.assertRaises(ValueError):
            self.module.read_catalog(catalog([row(), row()]), '2024-01', '2024-12')
        with self.assertRaises(ValueError):
            self.module.read_catalog(catalog([row()]), '2024-12', '2024-01')

    def test_scoped_latest_success_sql(self):
        with patch.object(self.module.runner, 'execute', return_value=[]) as execute:
            self.module.history()
        sql, params = execute.call_args.args
        self.assertIn('DISTINCT ON (f.source_file)', sql)
        self.assertIn("b.status = 'SUCCESS'", sql)
        self.assertIn('b.ended_at DESC', sql)
        self.assertEqual(params, {'pipeline': 'pl_taxi_master', 'source': 'yellow_taxi_tripdata'})
        self.assertIn('b.pipeline_name = %(pipeline)s', sql)
        self.assertIn('b.source_name = %(source)s', sql)

    def test_blockers_scoping_and_supersession_offline_sql(self):
        # Execute the production predicate in SQLite, adapting only bind syntax.
        # This verifies relational cases, not PostgreSQL locking/type behavior.
        with sqlite3.connect(':memory:') as database:
            database.execute("ATTACH DATABASE ':memory:' AS control")
            database.execute('CREATE TABLE control.etl_batch '
                             '(batch_id INTEGER, pipeline_name TEXT, source_name TEXT, status TEXT)')
            database.execute('CREATE TABLE control.etl_file '
                             '(batch_id INTEGER, source_file TEXT, file_status TEXT)')

            def batch(identifier, status, files=(), pipeline='pl_taxi_master', source='yellow_taxi_tripdata'):
                database.execute('INSERT INTO control.etl_batch VALUES (?,?,?,?)',
                                 (identifier, pipeline, source, status))
                database.executemany('INSERT INTO control.etl_file VALUES (?,?,?)',
                                     [(identifier, name, state) for name, state in files])

            batch(1, 'FAILED')  # No file evidence: unresolved.
            batch(2, 'FAILED', [('superseded', 'FAILED')])
            batch(3, 'SUCCESS', [('superseded', 'STAGED')])
            batch(4, 'FAILED', [('part_a', 'FAILED'), ('part_b', 'FAILED')])
            batch(5, 'SUCCESS', [('part_a', 'STAGED')])  # Partial supersession still blocks.
            batch(6, 'FAILED', [('wrong_pipeline', 'FAILED')])
            batch(7, 'SUCCESS', [('wrong_pipeline', 'STAGED')], pipeline='other')
            batch(8, 'FAILED', [('wrong_source', 'FAILED')])
            batch(9, 'SUCCESS', [('wrong_source', 'STAGED')], source='other')
            batch(10, 'FAILED', [('not_staged', 'FAILED')])
            batch(11, 'SUCCESS', [('not_staged', 'VALIDATED')])
            batch(12, 'FAILED', [('failed_again', 'FAILED')])
            batch(13, 'FAILED', [('failed_again', 'STAGED')])
            batch(14, 'SUCCESS', [('older_success', 'STAGED')])
            batch(15, 'FAILED', [('older_success', 'FAILED')])
            batch(16, 'CANCELLED')
            batch(17, 'RUNNING', pipeline='other')
            batch(18, 'FAILED', source='other')
            for identifier, status in enumerate(
                    ('CREATED', 'RUNNING', 'STAGED', 'DBT_RUNNING', 'RECONCILING', 'STALE'), 20):
                batch(identifier, status, [('superseded', 'STAGED')])
            batch(30, 'SUCCESS', [('superseded', 'STAGED')])  # Active is never superseded.

            def execute(sql, params, fetch):
                self.assertTrue(fetch)
                self.assertEqual(params, {'pipeline': 'pl_taxi_master', 'source': 'yellow_taxi_tripdata'})
                sql = sql.replace('%(pipeline)s', ':pipeline').replace('%(source)s', ':source')
                return [{'batch_id': identifier, 'status': status}
                        for identifier, status in database.execute(sql, params)]

            with patch.object(self.module.runner, 'execute', side_effect=execute):
                result = self.module.blockers()
            self.assertEqual([item['batch_id'] for item in result],
                             [1, 4, 6, 8, 10, 12, 13, 15, 20, 21, 22, 23, 24, 25])

    def test_range_precedence_dotenv_process_cli_and_builtin(self):
        m = self.module
        for process, dotenv, cli, expected in (
                ({}, {}, [], ('2024-01', '2025-12')),
                ({}, {'DDS_FROM_MONTH': '2024-02', 'DDS_TO_MONTH': '2024-06'}, [],
                 ('2024-02', '2024-06')),
                ({'DDS_FROM_MONTH': '2024-03', 'DDS_TO_MONTH': '2024-07'},
                 {'DDS_FROM_MONTH': '2024-02', 'DDS_TO_MONTH': '2024-06'}, [],
                 ('2024-03', '2024-07')),
                ({'DDS_FROM_MONTH': '2024-03', 'DDS_TO_MONTH': '2024-07'},
                 {'DDS_FROM_MONTH': '2024-02', 'DDS_TO_MONTH': '2024-06'},
                 ['--from-month', '2024-04', '--to-month', '2024-05'], ('2024-04', '2024-05'))):
            with self.subTest(expected=expected), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                (root / '.env').write_text('\n'.join(key + '=' + value for key, value in dotenv.items()),
                                           encoding='utf-8')
                path = root / 'catalog.csv'
                path.write_text(catalog([row()]), encoding='utf-8')
                # Use the real dotenv loader, with synthetic files and no DB connection.
                with patch.dict(m.os.environ, {**process, 'DDS_CATALOG_PATH': str(path)}, clear=True), \
                     patch.object(m.runner, 'ROOT', root), \
                     patch.object(m, 'read_catalog', return_value=[]) as read, \
                     patch.object(m.runner, 'runner_lock', return_value=nullcontext()), \
                     patch.object(m, 'history', return_value=[]), patch.object(m, 'blockers', return_value=[]), \
                     patch.object(m.runner, 'require_no_pending_cleanup'), \
                     patch.object(m.runner, 'require_no_pending_replacement'):
                    self.assertEqual(m.trigger(['--plan'] + cli), 0)
                    self.assertEqual(read.call_args.args[1:], expected)

    def run_trigger(self, successful=(), blocked=(), gate_error=None, dispatch_error=None, plan=False):
        m = self.module
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'catalog.csv'
            path.write_text(catalog([row(), row('2024-02')]), encoding='utf-8')
            with patch.dict(m.os.environ, {'DDS_CATALOG_PATH': str(path), 'DDS_EXPECTED_PEAK_BYTES': '100',
                                           'ALLOW_STAGING_CLEANUP': '1'}), \
                 patch.object(m.runner, 'load_dotenv'), patch.object(m.runner, 'runner_lock', return_value=nullcontext()), \
                 patch.object(m, 'history', return_value=list(successful)), \
                 patch.object(m, 'blockers', return_value=list(blocked)), \
                 patch.object(m.runner, 'require_no_pending_cleanup', side_effect=gate_error), \
                 patch.object(m.runner, 'require_no_pending_replacement'), \
                 patch.object(m.runner, 'check_disk_safety') as disk, \
                 patch.object(m.runner, 'run_files', side_effect=dispatch_error) as dispatch:
                code = m.trigger(['--plan'] if plan else [])
                return code, dispatch, disk

    def test_all_match_no_writes_or_disk_preflight(self):
        code, dispatch, disk = self.run_trigger([success(row()), success(row('2024-02'))])
        self.assertEqual(code, 0)
        dispatch.assert_not_called()
        disk.assert_not_called()

    def test_failed_and_staged_attempts_block_even_matching_success(self):
        for status in ('FAILED', 'STAGED', 'DBT_RUNNING'):
            code, dispatch, _ = self.run_trigger(blocked=[{'batch_id': 42, 'status': status}])
            self.assertEqual(code, 2)
            dispatch.assert_not_called()

    def test_cleanup_pending_blocks(self):
        code, dispatch, _ = self.run_trigger(gate_error=RuntimeError('Cleanup pending for batch 42; use --retry-cleanup'))
        self.assertEqual(code, 2)
        dispatch.assert_not_called()

    def test_plan_never_dispatches(self):
        code, dispatch, _ = self.run_trigger(plan=True)
        self.assertEqual(code, 0)
        dispatch.assert_not_called()

    def test_handoff_and_reexecution(self):
        code, dispatch, _ = self.run_trigger()
        self.assertEqual(code, 0)
        options, months = dispatch.call_args.args
        self.assertEqual(months, ['2024-01', '2024-02'])
        self.assertEqual(options.run_type, 'INCREMENTAL')
        self.assertFalse(options.no_cleanup)
        code, dispatch, _ = self.run_trigger([success(row()), success(row('2024-02'))])
        dispatch.assert_not_called()

    def test_execution_failure_propagates(self):
        with self.assertRaisesRegex(RuntimeError, 'controller failed'):
            self.run_trigger(dispatch_error=RuntimeError('controller failed'))

    def test_existing_sequential_controller_stops_before_later_month(self):
        runner = self.module.runner
        from types import SimpleNamespace
        options = SimpleNamespace(continue_run=None, replay_file_version=None, replay_requested_by=None,
                                  replay_reason=None, run_type='INCREMENTAL', no_cleanup=False)
        with patch.object(runner, 'create_backfill_run', return_value=7), \
             patch.object(runner, 'require_no_pending_cleanup'), patch.object(runner, 'update_backfill_file'), \
             patch.object(runner, 'execute'), patch.object(runner, 'run_ingestion',
                 side_effect=RuntimeError('ingestion failed')) as ingest:
            with self.assertRaisesRegex(RuntimeError, 'ingestion failed'):
                runner.run_files(options, ['2024-01', '2024-02'])
            self.assertEqual(ingest.call_count, 1)


if __name__ == '__main__':
    unittest.main()
