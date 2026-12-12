from utils.profiling import profiled
from utils.database import execute
if 'transformer' not in globals():
    from utils.decorators import transformer


@transformer
@profiled
def filter_incremental(validation_context, *args, **kwargs):
    process_actions = {'PROCESS', 'REPROCESS_IDEMPOTENTLY'}
    process_files = [
        item for item in validation_context['files']
        if item['action'] in process_actions
    ]
    skipped = [
        item for item in validation_context['files']
        if item['action'] == 'SKIP_ALREADY_PROCESSED'
    ]
    if not process_files:
        if not skipped or len(skipped) != len(validation_context['files']):
            raise ValueError('Empty or incomplete validation is not a legitimate no-op')
        batch_id = int(validation_context['batch_id'])
        try:
            execute('SELECT control.close_verified_noop(%(batch)s);', {'batch': batch_id})
        except Exception as exception:
            execute('''
                SELECT control.fail_batch(%(batch)s, 'NOOP_VALIDATION_FAILED', %(error)s)
                WHERE EXISTS (SELECT 1 FROM control.etl_batch WHERE batch_id=%(batch)s AND status='RUNNING');
            ''', {'batch': batch_id, 'error': str(exception)[:2000]})
            raise
        return {**validation_context, 'status': 'SKIPPED', 'files': [],
                'process_file_count': 0, 'skipped_file_count': len(skipped),
                'skipped_file': skipped[0], 'dds_committed': False, 'staging_cleaned': False}
    return {
        **validation_context, 'files': process_files,
        'process_file_count': len(process_files), 'skipped_file_count': len(skipped),
    }
