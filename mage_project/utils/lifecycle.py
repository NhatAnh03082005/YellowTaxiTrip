"""Persistent lifecycle gates shared by independently executed Mage blocks."""
from functools import wraps


def bypass_verified_noop(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        # Mage injects a global `context` keyword independently of upstream data.
        context = args[0] if args else None
        if isinstance(context, dict) and context.get('status') == 'SKIPPED':
            from utils.database import execute
            # Recheck durable evidence on every independently invoked/rerun block.
            execute('SELECT control.close_verified_noop(%(batch)s);', {'batch': int(context['batch_id'])})
            return context
        return function(*args, **kwargs)
    return wrapped
