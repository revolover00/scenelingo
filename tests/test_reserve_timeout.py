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
