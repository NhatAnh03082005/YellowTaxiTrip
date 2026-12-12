import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from deployment.scripts import run_olap_reporting as reporting


class ReportingGates(unittest.TestCase):
    def test_demo_scope_contains_exactly_four_catalog_files(self):
        selected = reporting.read_catalog_scope('demo4')
        self.assertEqual([row.month for row in selected],
                         ['2024-05', '2024-06', '2025-05', '2025-06'])
        self.assertEqual([row.filename for row in selected],
                         [f'yellow_tripdata_{row.month}.parquet' for row in selected])
        self.assertEqual(len(reporting.read_catalog_scope('full24')), 24)

    def test_checkpoint_uses_the_next_month_and_requires_all_months_to_publish(self):
        months = list(reporting.MONTHS['full24'])
        state = {'snapshot_schema': 'olap_run_test', 'completed_months': months[:2],
                 'published_at': None}
        self.assertEqual(reporting.checkpoint_progress('qa', None)['next_month'], '2024-01')
        progress = reporting.checkpoint_progress('qa', state)
        self.assertEqual((progress['completed'], progress['next_month']), (2, '2024-03'))
        with self.assertRaisesRegex(RuntimeError, 'sequence'):
            reporting.checkpoint_progress('qa', {**state, 'completed_months': [months[1]]})
        with self.assertRaisesRegex(RuntimeError, 'publication'):
            reporting.checkpoint_progress('qa', {**state, 'published_at': '2026-12-12'})
        with self.assertRaisesRegex(RuntimeError, 'publication'):
            reporting.checkpoint_progress('qa', {**state, 'completed_months': months})
        finished = reporting.checkpoint_progress('qa', {
            **state, 'completed_months': months, 'published_at': '2026-12-12',
        })
        self.assertTrue(finished['published'])
        self.assertIsNone(finished['next_month'])

    def test_checkpoint_rejects_changed_dds_inputs_before_candidate_writes(self):
        cursor = Mock()
        state = {'snapshot_schema': 'olap_run_test', 'completed_months': ['2024-01'],
                 'published_at': None, 'source_digest': 'old-inputs', 'definition_digest': 'same'}
        with (
            patch.object(reporting, 'lock_dds'),
            patch.object(reporting, 'read_checkpoint', return_value=state),
            patch.object(reporting, 'get_dds_manifest', return_value=[{'file_version_id': 2}]),
            patch.object(reporting, 'checkpoint_definition_digest', return_value='same'),
        ):
            with self.assertRaisesRegex(RuntimeError, 'DDS inputs or OLAP definitions changed'):
                reporting.build_checkpoint_month(cursor, 'qa', 'olap_run_unused', 'dds',
                                                  Path('unused'), 'dbt', {}, None)
        cursor.execute.assert_not_called()

    def test_dbt_success_with_zero_tests_does_not_allow_publication(self):
        with TemporaryDirectory() as directory:
            artifact = Path(directory) / 'run_results.json'
            artifact.write_text('{"results":[]}', encoding='utf-8')
            with self.assertRaisesRegex(RuntimeError, 'No test'):
                reporting.verify_dbt_results(artifact, 'test')

    def test_dbt_gate_rejects_skipped_tests_and_missing_required_test(self):
        with TemporaryDirectory() as directory:
            artifact = Path(directory) / 'run_results.json'
            node = 'test.yellow_taxi_bi.olap_core_parity'
            artifact.write_text(json.dumps({'results': [
                {'unique_id': node, 'status': 'skipped'},
            ]}), encoding='utf-8')
            with self.assertRaisesRegex(RuntimeError, 'skipped'):
                reporting.verify_dbt_results(artifact, 'test', {node})
            artifact.write_text(json.dumps({'results': [
                {'unique_id': node, 'status': 'pass'},
            ]}), encoding='utf-8')
            with self.assertRaisesRegex(RuntimeError, 'missing'):
                reporting.verify_dbt_results(artifact, 'test', {'test.yellow_taxi_bi.other'})

    def test_successful_batch_with_pending_cleanup_stays_ineligible(self):
        file = reporting.read_catalog_scope('demo4')[0]
        cursor = Mock()
        cursor.fetchall.return_value = [{
            'source_file': file.filename, 'source_year_month': file.month,
            'source_file_sha256': file.sha256, 'schema_fingerprint': file.schema_fingerprint,
            'schema_version': file.schema_version, 'content_length': file.content_length,
            'file_version_id': 101, 'batch_id': 101, 'successful_batch_id': 101,
            'measure_details': {}, 'cleanup_scope_ok': True, 'cleanup_pending': True,
        }]
        with self.assertRaisesRegex(RuntimeError, 'still needs cleanup'):
            reporting.get_dds_manifest(cursor, [file])

    def test_same_money_different_fact_attempt_is_ineligible(self):
        cursor = Mock()
        cursor.fetchall.return_value = [{
            'file_version_id': 101, 'fact_rows': 2, 'fact_total_amount': '24.50',
            'unverified_batch_rows': 1,
        }]
        manifest = [{
            'file_version_id': 101, 'successful_batch_id': 101,
            'source_file': 'yellow_tripdata_2024-05.parquet',
        }]
        with self.assertRaisesRegex(RuntimeError, 'different attempt'):
            reporting.verify_dds_manifest(cursor, manifest)

    def test_export_rejects_a_published_snapshot_with_different_provenance(self):
        cursor = Mock()
        cursor.fetchone.return_value = {
            'snapshot_schema': 'olap_run_fixture',
            'manifest': {'data_kind': 'synthetic_fixture'},
        }
        with self.assertRaisesRegex(RuntimeError, 'Published data kind differs'):
            reporting.export_publication(cursor, 'demo4', Path('unused'), 'dds')
        cursor.copy_expert.assert_not_called()

    def test_reconciliation_checks_money_exactly_and_rejects_missing_evidence(self):
        details = dict(fact_rows=2, fact_fare_amount='20.00', fact_tip_amount='2.50',
                       fact_total_amount='24.50', revenue_amount='24.50')
        for field in ('fare', 'tip', 'total'):
            for side in ('source', 'trusted'):
                details[f'{side}_{field}_eligible_delta'] = 0
                details[f'{side}_{field}_delta'] = '0.01'
        persisted = {'file_version_id': 1, 'source_row_delta': 0, 'trusted_row_delta': 0,
                     'fact_rows': 2, 'measure_details': details}
        current = {'fact_rows': 2, 'fact_fare_amount': '20', 'fact_tip_amount': '2.5',
                   'fact_total_amount': '24.5', 'revenue_amount': '24.50'}
        reporting.verify_fact_reconciliation(persisted, current)
        with self.assertRaisesRegex(RuntimeError, 'fact_tip_amount'):
            reporting.verify_fact_reconciliation(persisted, {**current, 'fact_tip_amount': '2.51'})
        with self.assertRaisesRegex(RuntimeError, 'missing'):
            reporting.verify_fact_reconciliation({**persisted, 'measure_details': {}}, current)
        with self.assertRaisesRegex(RuntimeError, 'source_fare_eligible_delta'):
            reporting.verify_fact_reconciliation(
                {**persisted, 'measure_details': {**details, 'source_fare_eligible_delta': 1}},
                current,
            )


if __name__ == '__main__':
    unittest.main()
