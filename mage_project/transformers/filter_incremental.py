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
        execute('SELECT control.close_verified_noop(%(batch)s);', {'batch': int(validation_context['batch_id'])})
        return {**validation_context, 'status': 'SKIPPED', 'files': [],
                'process_file_count': 0, 'skipped_file_count': len(skipped),
                'skipped_file': skipped[0], 'dds_committed': False, 'staging_cleaned': False}
    return {
        **validation_context, 'files': process_files,
        'process_file_count': len(process_files), 'skipped_file_count': len(skipped),
    }
