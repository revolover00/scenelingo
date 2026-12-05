from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import ai_observability as usage
import db


def setup(monkeypatch):
    monkeypatch.setattr(usage,'config',SimpleNamespace(database_url='configured',bot_token='configured'))
    conn=MagicMock()
    conn.__enter__.return_value=conn
    cur=conn.cursor.return_value.__enter__.return_value
    cur.fetchone.return_value=None
    monkeypatch.setattr(db,'connect',lambda:conn)
    return cur


def test_record_reported_counts_without_prompt_or_response_content(monkeypatch):
    cur=setup(monkeypatch)
    response=SimpleNamespace(usage=SimpleNamespace(prompt_tokens=12,completion_tokens=34),secret='never store')
    assert usage.tracked('explanation',lambda **_:response,model='test') is response
    params=cur.execute.call_args.args[1]
    assert params[:5]==('explanation','test','ok',12,34)
    assert 'never store' not in str(cur.execute.call_args)


def test_audio_unknown_token_usage_is_null_not_fabricated(monkeypatch):
    cur=setup(monkeypatch)
    usage.tracked('transcription',lambda **_:SimpleNamespace(),model='audio')
    assert cur.execute.call_args.args[1][3:5]==(None,None)


def test_metrics_failure_never_masks_original_error(monkeypatch):
    setup(monkeypatch)
    monkeypatch.setattr(db,'connect',lambda:(_ for _ in ()).throw(RuntimeError('db unavailable')))
    with pytest.raises(ValueError,match='original'):
        usage.tracked('explanation',lambda **_:(_ for _ in ()).throw(ValueError('original')),model='test')


def test_shared_cooldown_blocks_request_without_spending_tokens(monkeypatch):
    cur=setup(monkeypatch)
    cur.fetchone.return_value=(1,)
    request=MagicMock()
    with pytest.raises(usage.ProviderCoolingDown):
        usage.tracked('transcription',request,model='audio')
    request.assert_not_called()


@pytest.mark.parametrize('header,expected',[('60',300),('1200',1200),('999999',86400),('invalid',900)])
def test_throttling_persists_bounded_retry_after_and_preserves_error(monkeypatch,header,expected):
    cur=setup(monkeypatch)
    class Throttled(Exception):
        status_code=429
        response=SimpleNamespace(headers={'retry-after':header})
    error=Throttled('quota')
    def request(**kwargs):
        raise error
    with pytest.raises(Throttled) as caught:
        usage.tracked('explanation',request,model='test')
    assert caught.value is error
    calls=[c for c in cur.execute.call_args_list if 'INSERT INTO ai_provider_backoff' in c.args[0]]
    assert calls[0].args[1]==('groq',expected)
    assert cur.execute.call_args.args[1][2]=='failed'


def test_rotated_credentials_have_independent_cooldown_scopes(monkeypatch):
    monkeypatch.setattr(usage,'config',SimpleNamespace(groq_api_key='fixture-one'))
    first=usage.provider_scope()
    assert 'fixture-one' not in first
    monkeypatch.setattr(usage,'config',SimpleNamespace(groq_api_key='fixture-two'))
    assert usage.provider_scope()!=first
    monkeypatch.setattr(usage,'config',SimpleNamespace(groq_api_key='fixture-one'))
    assert usage.provider_scope()==first
