"""Record reported API usage only, never prompts, transcripts, keys or prices."""
import hashlib
import logging
import time

from config import config

log = logging.getLogger(__name__)


class ProviderCoolingDown(RuntimeError):
    pass


def provider_scope():
    # Opaque credential-specific identity, never log it or persist the secret.
    key = getattr(config, 'groq_api_key', '')
    return 'groq:' + hashlib.sha256(key.encode()).hexdigest() if key else 'groq'


def provider_ready():
    if not (config.database_url and config.bot_token):
        return
    import db
    with db.session() as conn, conn.cursor() as cur:
        cur.execute("SELECT 1 FROM ai_provider_backoff WHERE provider=%s AND retry_at>now()", (provider_scope(),))
        if cur.fetchone():
            raise ProviderCoolingDown('AI provider is cooling down after throttling')


def defer_provider(error):
    if not (config.database_url and config.bot_token):
        return
    # Honor Retry-After within a conservative bounded range; no tight retry loop.
    headers = getattr(getattr(error, 'response', None), 'headers', {})
    try:
        seconds = min(86400, max(300, int(float(headers.get('retry-after', 900)))))
    except (ValueError, TypeError):
        seconds = 900
    import db
    with db.session() as conn, conn.cursor() as cur:
        cur.execute("""INSERT INTO ai_provider_backoff(provider,retry_at)
            VALUES(%s,now()+make_interval(secs=>%s))
            ON CONFLICT(provider) DO UPDATE SET retry_at=GREATEST(ai_provider_backoff.retry_at,EXCLUDED.retry_at)""", (provider_scope(), seconds))


def tracked(operation, request, **kwargs):
    try:
        provider_ready()
    except ProviderCoolingDown:
        raise
    except Exception:
        log.warning('Provider cooldown lookup unavailable')
    started = time.monotonic()
    response = None
    status = 'failed'
    try:
        response = request(**kwargs)
        status = 'ok'
        return response
    except Exception as error:
        if getattr(error, 'status_code', None) == 429:
            status = 'failed'
            try:
                defer_provider(error)
            except Exception:
                log.warning('Could not persist provider cooldown')
        raise
    finally:
        if config.database_url and config.bot_token:
            try:
                import db
                usage = getattr(response, 'usage', None)
                def count(name):
                    value = getattr(usage, name, None)
                    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None
                with db.session() as conn, conn.cursor() as cur:
                    cur.execute('''INSERT INTO ai_usage(operation,model,status,prompt_tokens,completion_tokens,duration_seconds)
                        VALUES(%s,%s,%s,%s,%s,%s)''', (operation,kwargs.get('model','unknown'),status,
                        count('prompt_tokens'),count('completion_tokens'),time.monotonic()-started))
            except Exception:  # noqa: BLE001 - telemetry must never mask the primary API result
                # Observability failure must never mask an API response or its original error.
                log.warning('AI usage recording unavailable')
