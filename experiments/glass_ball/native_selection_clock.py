"""A scoped selection clock, not a claim/review timestamp or authentication.
Protected callers authenticate the original selection time before using it.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone

_CLOCK=ContextVar('native_selection_clock',default=None)

def parse(value):
    if not isinstance(value,str):raise ValueError('exact UTC selection timestamp required')
    parsed=datetime.strptime(value,'%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
    if parsed.strftime('%Y-%m-%dT%H:%M:%SZ')!=value:
        raise ValueError('noncanonical selection timestamp')
    return parsed

def now():
    return _CLOCK.get() or datetime.now(timezone.utc)

@contextmanager
def at(value):
    token=_CLOCK.set(parse(value))
    try:yield
    finally:_CLOCK.reset(token)
