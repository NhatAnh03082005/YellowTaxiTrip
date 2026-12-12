"""Persistent lifecycle gates shared by independently executed Mage blocks."""
from functools import wraps


def bypass_verified_noop(function):
    @wraps(function)
    def wrapped(context, *args, **kwargs):
        if isinstance(context, dict) and context.get('status') == 'SKIPPED':
            from utils.database import execute
            # Recheck durable evidence on every independently invoked/rerun block.
            execute('SELECT control.close_verified_noop(%(batch)s);', {'batch': int(context['batch_id'])})
            return context
        return function(context, *args, **kwargs)
    return wrapped
