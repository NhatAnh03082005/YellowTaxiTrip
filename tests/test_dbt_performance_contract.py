"""Offline guards for the reviewed minimal-DDS performance paths."""
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class DbtPerformanceContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.classified = (ROOT / 'dbt_project/models/intermediate/int_taxi_trip_classified.sql').read_text(encoding='utf-8')
        cls.scope = (ROOT / 'dbt_project/macros/minimal_scope.sql').read_text(encoding='utf-8')
        cls.materializations = (ROOT / 'dbt_project/macros/minimal_file_materializations.sql').read_text(encoding='utf-8')
        cls.duplicate_test = (ROOT / 'dbt_project/tests/singular/minimal_batch_duplicate.sql').read_text(encoding='utf-8')
        cls.partition_test = (ROOT / 'dbt_project/tests/singular/minimal_batch_partition.sql').read_text(encoding='utf-8')
        cls.controller = (ROOT / 'deployment/scripts/run_24_month_backfill.py').read_text(encoding='utf-8')
        cls.profile = (ROOT / 'dbt_project/profiles.yml.example').read_text(encoding='utf-8')

    def test_classification_is_recoverable_unlogged_workspace(self):
        self.assertIn("materialized='table', unlogged=true", self.classified)
        self.assertIn("minimal_invalidate_workspace()", self.classified)
        self.assertIn("minimal_record_workspace()", self.classified)
        self.assertIn("indexes=[{'columns':['source_record_key'],'unique':True}]", self.classified)
        self.assertIn("where primary_disposition in ('BUSINESS_QUARANTINE','DUPLICATE')", self.scope)

    def test_candidate_diagnostic_stays_in_single_streamed_window(self):
        self.assertIn('count(*) over(partition by d.candidate_trip_fingerprint)', self.classified)
        self.assertNotIn('candidate_matches as materialized', self.classified)

    def test_zero_duplicate_fast_path_is_summary_gated_and_fail_closed(self):
        for column in ('classified_rows', 'accepted_rows', 'business_rows', 'duplicate_rows'):
            self.assertIn(column, self.scope)
        self.assertIn("relation.identifier == 'duplicate_quarantine'", self.materializations)
        self.assertIn("select duplicate_rows", self.materializations)
        self.assertIn('requires exactly one trusted batch summary row', self.materializations)
        self.assertIn('if not skip_insert', self.materializations)

    def test_independent_duplicate_and_partition_tests_are_retained(self):
        self.assertIn('row_number() over', self.duplicate_test)
        self.assertIn('first_value(source_record_key) over', self.duplicate_test)
        self.assertIn('s.duplicate_rows is not distinct from', self.duplicate_test)
        for rule in ('SOURCE_PARTITION', 'CANONICAL_CLASSIFIED', 'CLASSIFIED_TARGET'):
            self.assertIn(rule, self.partition_test)

    def test_measured_session_tuning_is_scoped_and_configurable(self):
        self.assertIn("environment.get('DBT_WORK_MEM_MB', '64')", self.controller)
        self.assertIn("env_var('DBT_THREADS', '2') | int", self.profile)


if __name__ == '__main__':
    unittest.main()
