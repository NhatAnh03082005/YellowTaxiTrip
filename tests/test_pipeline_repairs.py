"""Offline block execution and recovery boundaries, with synthetic local bytes."""
import importlib
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tests.test_backfill_safety_gates import load_runner

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'mage_project'))


class PipelineRepairOffline(unittest.TestCase):
    def test_catalog_errors_fail_discovery_and_its_owned_batch(self):
        discovery = importlib.import_module('transformers.discover_source_files')
        with tempfile.TemporaryDirectory() as directory:
            missing = Path(directory) / 'missing.csv'
            malformed = Path(directory) / 'malformed.csv'
            malformed.write_text('file_name\nfixture.parquet\n', encoding='utf-8')
            for catalog, error in ((missing, FileNotFoundError), (malformed, ValueError)):
                with self.subTest(catalog=catalog.name), \
                     patch.object(discovery, 'execute') as execute, \
                     patch.object(discovery, 'fetch_one') as discover_file:
                    with self.assertRaises(error):
                        discovery.discover_source_files(
                            {'batch_id': 42}, catalog_path=catalog,
                            source_year_month_from='2024-06', source_year_month_to='2024-06',
                        )
                    discover_file.assert_not_called()
                    self.assertEqual(execute.call_count, 2)
                    self.assertIn('control.start_step', execute.call_args_list[0].args[0])
                    self.assertIn("'DISCOVERY', 'FAILED'", execute.call_args.args[0])
                    self.assertIn("'DISCOVERY_FAILED'", execute.call_args.args[0])
                    self.assertEqual(execute.call_args.args[1]['batch_id'], 42)

    def test_failure_before_ingestion_return_uses_durable_child(self):
        runner = load_runner()
        options = SimpleNamespace(continue_run=None, replay_file_version=None, replay_requested_by=None,
                                  replay_reason=None, run_type='INCREMENTAL', no_cleanup=False)
        with patch.object(runner, 'create_backfill_run', return_value=7), \
             patch.object(runner, 'require_no_pending_cleanup'), patch.object(runner, 'update_backfill_file') as update, \
             patch.object(runner, 'execute', return_value=[{'batch_id': 42}]) as execute, \
             patch.object(runner, 'run_ingestion', side_effect=RuntimeError('after creation')) as ingest:
            with self.assertRaisesRegex(RuntimeError, 'after creation'):
                runner.run_files(options, ['2024-05', '2024-06'])
        self.assertEqual(ingest.call_count, 1)
        self.assertEqual(ingest.call_args.kwargs['backfill_run_id'], 7)
        self.assertIn('backfill_run_id=%(run)s', execute.call_args_list[0].args[0])
        self.assertEqual(execute.call_args_list[0].args[1], {'run': 7, 'month': '2024-05'})
        self.assertEqual(execute.call_args_list[1].args[1]['batch'], 42)
        self.assertIn("status = 'FAILED'", execute.call_args_list[2].args[0])

    def test_interrupt_is_not_converted_to_new_attempt(self):
        runner = load_runner()
        options = SimpleNamespace(continue_run=None, replay_file_version=None, replay_requested_by=None,
                                  replay_reason=None, run_type='INCREMENTAL', no_cleanup=False)
        with patch.object(runner, 'create_backfill_run', return_value=7), \
             patch.object(runner, 'require_no_pending_cleanup'), patch.object(runner, 'update_backfill_file') as update, \
             patch.object(runner, 'run_ingestion', side_effect=KeyboardInterrupt) as ingest:
            with self.assertRaises(KeyboardInterrupt):
                runner.run_files(options, ['2024-05', '2024-06'])
        self.assertEqual(ingest.call_count, 1)
        # The database function, not an exception handler, owns the persisted ID.
        self.assertEqual(update.call_count, 1)

    def test_original_A_is_verified_before_recovery_preparation(self):
        runner = load_runner()
        with patch.object(runner, 'recovery_identity', side_effect=RuntimeError('A unavailable')), \
             patch.object(runner, 'prepare_lost_staging_retry') as prepare, \
             patch.object(runner, 'run_ingestion') as ingest:
            with self.assertRaisesRegex(RuntimeError, 'A unavailable'):
                runner.recover_lost_staging(42, True)
        prepare.assert_not_called()
        ingest.assert_not_called()

    def test_original_A_retained_with_catalog_pointing_to_B(self):
        import pyarrow as pa
        import pyarrow.parquet as pq
        from utils.parquet_utils import inspect_parquet, calculate_file_sha256
        runner = load_runner()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            a, b = root / 'A.parquet', root / 'B.parquet'
            from utils.parquet_utils import REQUIRED_COLUMNS
            pq.write_table(pa.table({name: [1] for name in REQUIRED_COLUMNS}), a)
            pq.write_table(pa.table({name: [2] for name in REQUIRED_COLUMNS}), b)
            identity = dict(source_file='yellow_tripdata_2024-05.parquet',source_year_month='2024-05',
                source_file_sha256=calculate_file_sha256(a),content_length=a.stat().st_size,
                schema_fingerprint=inspect_parquet(a)['schema_fingerprint'],schema_version='v1',
                file_version_id=3,backfill_run_id=7,source_last_modified=None,source_url='fixture')
            catalog = root / 'catalog.csv'
            catalog.write_text('file_name,local_path\nyellow_tripdata_2024-05.parquet,B.parquet\n')
            with patch.object(runner, 'execute', return_value=[identity]) as execute, \
                 patch.object(runner, 'CATALOG', catalog), patch.object(runner, 'DATA_ROOT', root):
                with self.assertRaisesRegex(RuntimeError, 'Original recovery bytes unavailable'):
                    runner.recovery_identity(42)
                recovered = runner.recovery_identity(42, a)
            self.assertEqual(recovered['sha256'], identity['source_file_sha256'])
            self.assertEqual(recovered['local_path'], str(a))
            self.assertEqual(recovered['file_version_id'], 3)
            self.assertTrue(all('SELECT' in call.args[0] and 'UPDATE' not in call.args[0]
                                for call in execute.call_args_list))

    def test_native_noop_actual_downstream_blocks_bypass_repeatedly(self):
        # Local authoritative block functions, not a running Mage graph executor.
        from utils import database
        filter_block = importlib.import_module('transformers.filter_incremental')
        block_names = [('transformers', name) for name in ('load_source_files','canonicalize_schema',
                       'standardize_and_validate')] + [('data_exporters','write_technical_quarantine'),
                       ('data_exporters','load_stage'), ('transformers','verify_stage'),
                       ('data_exporters','run_dbt_and_cleanup')]
        context = {'batch_id': 42, 'files': [{'action': 'SKIP_ALREADY_PROCESSED',
                                            'file_name': 'A', 'file_version_id': 3}]}
        with patch.object(filter_block, 'execute') as close, patch.object(database, 'execute') as gate:
            context = filter_block.filter_incremental(context)
            close.assert_called_once()
            for _ in range(2):
                for package, name in block_names:
                    block = importlib.import_module(package + '.' + name)
                    # Incomplete context would fail immediately if a block body ran.
                    context = getattr(block, name)(context, context={'pipeline_uuid': 'native-runtime'})
            self.assertEqual(context['status'], 'SKIPPED')
            self.assertFalse(context['dds_committed'])
            self.assertFalse(context['staging_cleaned'])
            self.assertEqual(gate.call_count, 14)
            self.assertTrue(all('close_verified_noop' in call.args[0] for call in gate.call_args_list))

    def test_empty_validation_cannot_be_noop(self):
        block = importlib.import_module('transformers.filter_incremental')
        with patch.object(block, 'execute') as execute, self.assertRaises(ValueError):
            block.filter_incremental({'batch_id': 42, 'files': []})
        execute.assert_not_called()

    def test_rejected_noop_closes_the_running_attempt_as_failed(self):
        block = importlib.import_module('transformers.filter_incremental')
        context = {'batch_id': 42, 'files': [{'action': 'SKIP_ALREADY_PROCESSED'}]}
        for reason in ('reconciliation history missing', 'prior cleanup incomplete'):
            with self.subTest(reason=reason), patch.object(
                block, 'execute', side_effect=[RuntimeError(reason), None]
            ) as execute:
                with self.assertRaisesRegex(RuntimeError, reason):
                    block.filter_incremental(context)
                self.assertIn('close_verified_noop', execute.call_args_list[0].args[0])
                self.assertIn("'NOOP_VALIDATION_FAILED'", execute.call_args.args[0])
                self.assertEqual(execute.call_args.args[1], {'batch': 42, 'error': reason})


if __name__ == '__main__':
    unittest.main()
