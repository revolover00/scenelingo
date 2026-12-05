import importlib.util
from pathlib import Path
from unittest.mock import Mock

import pytest

spec=importlib.util.spec_from_file_location('reserve_batch',Path('scripts/refill_reserve_batch.py'))
batch=importlib.util.module_from_spec(spec)
spec.loader.exec_module(batch)


def setup(monkeypatch):
    monkeypatch.setattr(batch.db,'init_db',Mock())
    monkeypatch.setattr(batch.subprocess,'run',Mock())
    monkeypatch.setattr(batch.time,'sleep',Mock())


def test_full_inventory_never_starts_generation(monkeypatch):
    setup(monkeypatch)
    monkeypatch.setattr(batch,'snapshot',lambda:True)
    batch.main()
    batch.subprocess.run.assert_not_called()


def test_partial_inventory_stops_after_budget_and_reports_failure(monkeypatch):
    setup(monkeypatch)
    monkeypatch.setenv('RESERVE_PASSES','2')
    monkeypatch.setattr(batch,'snapshot',lambda:False)
    with pytest.raises(RuntimeError,match='below target'):
        batch.main()
    assert batch.subprocess.run.call_count==2
    assert batch.subprocess.run.call_args.kwargs['timeout']==240


def test_manual_retry_cannot_bypass_provider_cooldown(monkeypatch):
    from ai_observability import ProviderCoolingDown
    def cooling():
        raise ProviderCoolingDown('wait')
    monkeypatch.setattr(batch,'provider_ready',cooling)
    session=Mock()
    monkeypatch.setattr(batch.db,'session',session)
    with pytest.raises(ProviderCoolingDown):
        batch.retry_deferred_once()
    session.assert_not_called()


def test_manual_retry_runs_only_once_before_batch_passes(monkeypatch):
    setup(monkeypatch)
    monkeypatch.setenv('RESERVE_RETRY_DEFERRED','true')
    monkeypatch.setenv('RESERVE_PASSES','2')
    retry=Mock()
    monkeypatch.setattr(batch,'retry_deferred_once',retry)
    monkeypatch.setattr(batch,'snapshot',lambda:False)
    with pytest.raises(RuntimeError):
        batch.main()
    retry.assert_called_once()
    assert batch.subprocess.run.call_count==2
