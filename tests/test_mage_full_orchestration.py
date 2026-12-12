"""Offline contract checks for the Mage-owned Source-to-DDS lifecycle."""

import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import MagicMock, patch


ROOT = Path(__file__).resolve().parents[1]


def load_block():
    decorators = types.ModuleType('utils.decorators')
    decorators.data_exporter = lambda function: function
    decorators.test = lambda function: function
    utils = types.ModuleType('utils')
    utils.__path__ = [str(ROOT / 'mage_project/utils')]
    utils.decorators = decorators
    path = ROOT / 'mage_project/data_exporters/run_dbt_and_cleanup.py'
    with patch.dict(sys.modules, {'utils': utils, 'utils.decorators': decorators}):
        spec = importlib.util.spec_from_file_location('mage_full_orchestration', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return module


class MageFullOrchestrationContract(unittest.TestCase):
    def test_pipeline_connects_verified_stage_to_one_downstream_block(self):
        metadata = (ROOT / 'mage_project/pipelines/pl_yellow_taxi_ingestion/metadata.yaml').read_text(encoding='utf-8')
        self.assertIn('name: verify_stage\n', metadata)
        self.assertIn('  - run_dbt_and_cleanup\n', metadata)
        self.assertIn('name: run_dbt_and_cleanup\n', metadata)
        self.assertIn('  - verify_stage\n  uuid: run_dbt_and_cleanup', metadata)

    def test_block_runs_commit_cleanup_and_parent_finalization_in_order(self):
        module = load_block()
        controller = MagicMock()
        controller.ensure_single_batch_backfill_tracking.return_value = 9
        controller.run_downstream.return_value = {'totals': {'fact_rows': 10}}
        controller.finalize_single_batch_backfill.return_value = 9
        parent = MagicMock()
        parent.attach_mock(controller.bind_mage_approved_replacement, 'bind_replacement')
        parent.attach_mock(controller.ensure_single_batch_backfill_tracking, 'track')
        parent.attach_mock(controller.run_downstream, 'downstream')
        parent.attach_mock(controller.clean_transient_storage, 'cleanup')
        parent.attach_mock(controller.finalize_single_batch_backfill, 'finalize')

        with patch.object(module, '_controller', return_value=controller):
            result = module.run_dbt_and_cleanup({'batch_id': 7, 'status': 'STAGED'})

        self.assertEqual(result['status'], 'SUCCESS')
        self.assertEqual(result['reconciliation_totals'], {'fact_rows': 10})
        self.assertEqual(
            [item[0] for item in parent.mock_calls],
            ['bind_replacement', 'track', 'downstream', 'cleanup', 'finalize'],
        )

    def test_block_refuses_unverified_staging(self):
        module = load_block()
        with self.assertRaisesRegex(RuntimeError, 'verified STAGED'):
            module.run_dbt_and_cleanup({'batch_id': 7, 'status': 'RUNNING'})

    def test_container_has_dbt_and_read_only_runtime_mounts(self):
        dockerfile = (ROOT / 'docker/mage/Dockerfile').read_text(encoding='utf-8')
        compose = (ROOT / 'docker-compose.yml').read_text(encoding='utf-8')
        self.assertIn('dbt-core==1.8.7 dbt-postgres==1.8.2', dockerfile)
        self.assertIn('./dbt_project:/home/src/dbt_project:ro', compose)
        self.assertIn('./deployment:/home/src/deployment:ro', compose)
        self.assertIn('./.dbt:/home/src/.dbt:ro', compose)
        self.assertIn('ALLOW_STAGING_CLEANUP: "1"', compose)


if __name__ == '__main__':
    unittest.main()
