"""Bound synchronous provider work on the Linux worker main thread."""
import signal
from functools import wraps

class ReserveDeadline(BaseException):
    """Escape provider retry handlers, then convert at the deadline boundary."""


def bounded(function, seconds):
    """Interrupt source/provider stalls inside refill's failure/backoff handler."""
    @wraps(function)
    def call(*args, **kwargs):
        def expired(signum, frame):
            raise ReserveDeadline()
        previous = signal.signal(signal.SIGALRM, expired)
        signal.alarm(seconds)
        try:
            return function(*args, **kwargs)
        except ReserveDeadline:
            raise TimeoutError('Content provider exceeded its time budget') from None
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, previous)
    return call
