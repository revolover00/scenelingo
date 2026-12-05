"""Bounded manual replenishment. Each pass releases the shared delivery lock."""
import os
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ai_observability import provider_ready
import content_reserve
import db


def snapshot():
    subscribers = [s for s in db.due_subscribers(1440) if db.still_due_with_settings(s, 1440)]
    rows = [(s['level'], s['learning_language'], content_reserve.stock(s)) for s in subscribers]
    for level, language, ready in rows:
        print(f'::notice title=Reserve inventory::{level}/{language}: ready={ready}, target={content_reserve.TARGET}', flush=True)
    return bool(rows) and all(ready >= content_reserve.TARGET for _, _, ready in rows)


def retry_deferred_once():
    """An explicit manual batch may retry current depleted groups once.

    Retain failure counts, and never override the shared provider cooldown.
    Subsequent pass failures use the ordinary group backoff again.
    """
    provider_ready()
    groups = {(s['level'], s['learning_language']) for s in db.due_subscribers(1440)
              if db.still_due_with_settings(s,1440) and content_reserve.stock(s)<content_reserve.TARGET}
    with db.session() as conn, conn.cursor() as cur:
        for level, language in sorted(groups):
            cur.execute('UPDATE reserve_backoff SET retry_at=now() WHERE level=%s AND learning_language=%s', (level,language))


def main():
    db.init_db()
    if os.environ.get('RESERVE_RETRY_DEFERRED') == 'true':
        retry_deferred_once()
    attempts = min(9, max(1, int(os.environ.get('RESERVE_PASSES', '6'))))
    for attempt in range(attempts):
        if snapshot():
            print('::notice title=Reserve complete::All current subscribers have target stock', flush=True)
            return
        print(f'::notice title=Reserve batch::Pass {attempt + 1}/{attempts}', flush=True)
        try:
            subprocess.run([sys.executable, 'scripts/refill_reserve.py'], timeout=240, check=False)
        except subprocess.TimeoutExpired:
            print('::warning title=Reserve timeout::Pass stopped after four minutes; no delivery schedule changed', flush=True)
        if attempt + 1 < attempts:
            time.sleep(30)
    if not snapshot():
        raise RuntimeError('Reserve still below target after bounded attempts; inspect inventory and source failures')


if __name__ == '__main__':
    main()
