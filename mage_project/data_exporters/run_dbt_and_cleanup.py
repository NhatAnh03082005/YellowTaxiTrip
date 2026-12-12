"""Complete the production DDS lifecycle after Mage has verified Staging.

OLAP is intentionally outside this pipeline. The block reuses the reviewed
controller so host-driven backfills and Mage schedules have identical dbt,
reconciliation, watermark and cleanup gates.
"""

import os
import sys
from utils.lifecycle import bypass_verified_noop
from pathlib import Path

if 'data_exporter' not in globals():
    from utils.decorators import data_exporter
if 'test' not in globals():
    from utils.decorators import test


def _controller():
    project_root = Path(os.environ.get('PROJECT_ROOT', '/home/src')).resolve()
    root_text = str(project_root)
    if root_text not in sys.path:
        sys.path.insert(0, root_text)
    from deployment.scripts import run_24_month_backfill
    return run_24_month_backfill


@data_exporter
@bypass_verified_noop
def run_dbt_and_cleanup(stage_result, *args, **kwargs):
    if stage_result.get('status') != 'STAGED':
        raise RuntimeError('DDS orchestration requires a verified STAGED result')
    batch_id = int(stage_result['batch_id'])
    controller = _controller()

    controller.bind_mage_approved_replacement(batch_id)
    backfill_run_id = controller.ensure_single_batch_backfill_tracking(batch_id)
    downstream = controller.run_downstream(batch_id)
    controller.clean_transient_storage(batch_id)
    finalized_run_id = controller.finalize_single_batch_backfill(batch_id)
    if finalized_run_id != backfill_run_id:
        raise RuntimeError('Mage parent run changed during downstream execution')

    return {
        'batch_id': batch_id,
        'backfill_run_id': backfill_run_id,
        'status': 'SUCCESS',
        'dds_committed': True,
        'staging_cleaned': True,
        'already_committed': bool(downstream.get('already_committed', False)),
        'reconciliation_totals': downstream.get('totals'),
    }


@test
def test_output(output, *args):
    assert output['batch_id'] > 0
    if output['status'] == 'SKIPPED':
        assert output['dds_committed'] is False
        return
    assert output['backfill_run_id'] > 0
    assert output['status'] == 'SUCCESS'
    assert output['dds_committed'] is True
    assert output['staging_cleaned'] is True
