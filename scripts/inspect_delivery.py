"""Read-only aggregate incident diagnosis. Never print chat IDs or credentials."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
import db
import content_reserve


def main():
    db.init_db()
    checks={
        'attempt_outcomes': "SELECT status,coalesce(error_code,'none'),count(*) FROM delivery_attempts GROUP BY 1,2 ORDER BY 1,2",
        'recent_run_outcomes': "SELECT status,count(*) FROM delivery_runs WHERE finished_at>now()-interval '24 hours' GROUP BY 1",
        'ai_outcomes': "SELECT operation,model,status,count(*) FROM ai_usage WHERE created_at>now()-interval '24 hours' GROUP BY 1,2,3",
        'reserve_cooldowns': "SELECT level,learning_language,failures,retry_at>now() FROM reserve_backoff ORDER BY 1,2",
        'provider_cooldown': "SELECT split_part(provider,':',1),retry_at>now(),greatest(0,extract(epoch FROM retry_at-now()))::int FROM ai_provider_backoff",
    }
    with db.session() as conn,conn.cursor() as cur:
        for label,query in checks.items():
            cur.execute(query)
            print(f'::notice title={label}::{cur.fetchall()}',flush=True)
    for sub in db.due_subscribers(1440):
        print(f"::notice title=Inventory::{sub['level']}/{sub['learning_language']}: ready={content_reserve.stock(sub)}",flush=True)


if __name__=='__main__':
    main()
