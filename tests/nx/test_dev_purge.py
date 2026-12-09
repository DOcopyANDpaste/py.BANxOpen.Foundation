from __future__ import annotations

import sys
import types

import pytest

from banxopen.foundation.nx.dev import purge_banxopen_modules

KEPT = "banxopen.foundation.nx_adapters.custom_feature"
PURGED = "banxopen.fake_purge_target"


@pytest.fixture
def fake_modules(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setitem(sys.modules, KEPT, types.ModuleType(KEPT))
    monkeypatch.setitem(sys.modules, PURGED, types.ModuleType(PURGED))


def test_purge_is_off_without_the_dev_flag(monkeypatch: pytest.MonkeyPatch, fake_modules: None):
    monkeypatch.delenv("BANXOPEN_DEV", raising=False)
    purge_banxopen_modules()
    assert PURGED in sys.modules


def test_purge_keeps_the_custom_feature_registry(monkeypatch: pytest.MonkeyPatch, fake_modules: None):
    monkeypatch.setenv("BANXOPEN_DEV", "1")
    saved = {name: module for name, module in sys.modules.items() if name.startswith("banxopen")}
    try:
        purge_banxopen_modules()
        assert KEPT in sys.modules
        assert PURGED not in sys.modules
    finally:
        sys.modules.update(saved)  # the rest of the suite keeps its imported modules
