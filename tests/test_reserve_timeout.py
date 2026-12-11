import importlib.util
from pathlib import Path
from unittest.mock import Mock

import pytest

spec=importlib.util.spec_from_file_location('reserve_script',Path('scripts/refill_reserve.py'))
worker=importlib.util.module_from_spec(spec)
spec.loader.exec_module(worker)


def test_source_timeout_is_catchable_and_restores_previous_handler(monkeypatch):
    handlers=[]
    def register(sig, handler):
        handlers.append(handler)
        return 'previous'
    monkeypatch.setattr(worker.signal,'signal',register)
    alarm=Mock()
    monkeypatch.setattr(worker.signal,'alarm',alarm)
    def stalled():
        handlers[0](None,None)
    with pytest.raises(TimeoutError):
        worker.bounded(stalled,150)()
    assert handlers[-1]=='previous'
    assert alarm.call_args_list[0].args==(150,)
    assert alarm.call_args.args==(0,)


def test_deadline_escapes_broad_provider_retry_handler(monkeypatch):
    import provider_deadline
    handler=[]
    monkeypatch.setattr(provider_deadline.signal,'signal',lambda sig,fn: handler.append(fn))
    monkeypatch.setattr(provider_deadline.signal,'alarm',lambda seconds:None)
    swallowed=[]
    def provider():
        try:
            handler[0](None,None)
        except Exception:
            swallowed.append(True)
    with pytest.raises(TimeoutError):
        provider_deadline.bounded(provider,1)()
    assert swallowed==[]


def test_due_generation_and_lookahead_are_bounded_without_wrapping_telegram():
    text=Path('daily_job.py').read_text()
    assert 'Bot(token=config.bot_token), bounded(select_localized_clip, 150)' in text
    assert 'bounded(localized_caption, 45), bounded(restore_clip, 90)' in text
    assert "], bounded(select_localized_clip, 150), bounded(localized_caption, 45))" in text
