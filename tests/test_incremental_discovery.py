"""Offline planner and controller handoff tests; no database is contacted."""
import csv
import importlib.util
import io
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
