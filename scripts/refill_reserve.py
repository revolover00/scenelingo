"""Replenish verified lessons between deliveries; never send Telegram messages."""
import sys
import signal
from functools import wraps
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import content_reserve
import daily_job
import db
import delivery_store
import preparation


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
            raise TimeoutError('Reserve provider exceeded its time budget') from None
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, previous)
    return call


def main():
    db.init_db()
    with delivery_store.worker_lock() as acquired:
        if not acquired:
            raise RuntimeError('Reserve worker could not acquire shared lock')
        preparation.cleanup()
        built, failed = content_reserve.refill(db.due_subscribers(1440),
            bounded(daily_job.select_localized_clip, 150), bounded(daily_job.localized_caption, 45))
        if failed:
            raise RuntimeError('Verified lesson reserve refill failed')


if __name__ == '__main__':
    main()
