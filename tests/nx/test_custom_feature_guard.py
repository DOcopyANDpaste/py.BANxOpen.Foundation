"""The custom feature callback wrapper refuses a callback NX re-enters for the same feature (NXOpen stand-in)."""

from __future__ import annotations

import importlib
from types import SimpleNamespace
from typing import Any

import pytest

from banxopen.foundation.testing import fake_nxopen


class _NxError(Exception):
    """Stands in for NXOpen.NXException, a MagicMock under the stand-in, which `except` cannot catch."""


def _event(tag: int) -> Any:
    feature = SimpleNamespace(Tag=tag, JournalIdentifier=f"BA Bead({tag})", LogDiagnostic=lambda *a: None)
    return SimpleNamespace(GetCustomFeature=lambda: feature, ErrorCode=None)


def test_a_callback_re_entered_for_the_same_feature_returns_without_running_again(monkeypatch: pytest.MonkeyPatch):
    """NX 2606: a PreUpdate committing its native bead ran an update that called the same PreUpdate again, and the
    nested call built a second bead (a bead on a sketch drawn on the fly in the dialog)."""
    with fake_nxopen():
        module = importlib.import_module("banxopen.foundation.nx_adapters.custom_feature")
        monkeypatch.setattr(module.NXOpen, "NXException", _NxError)
        runs: list[int] = []
        nested: list[int] = []
        wrapper: Any = None

        def body(event: Any) -> None:
            tag = event.GetCustomFeature().Tag
            runs.append(tag)
            if tag == 9 and len(runs) == 1:
                inner = _event(9)
                nested.append(wrapper(inner))  # NX's update, re-entering for the same feature
                assert inner.ErrorCode == 0
                nested.append(wrapper(_event(10)))  # another feature still runs

        wrapper = module._guarded("CLASS", "pre-update", body)
        assert wrapper(_event(9)) == 0

        assert runs == [9, 10]
        assert nested == [0, 0]
        assert not module._running  # released, even for the next update


def test_the_running_mark_is_released_when_the_body_fails(monkeypatch: pytest.MonkeyPatch):
    with fake_nxopen():
        module = importlib.import_module("banxopen.foundation.nx_adapters.custom_feature")
        monkeypatch.setattr(module.NXOpen, "NXException", _NxError)
        calls: list[int] = []

        def body(event: Any) -> None:
            calls.append(1)
            raise module.CustomFeatureError("no curves")

        wrapper = module._guarded("CLASS", "pre-update", body)
        assert wrapper(_event(9)) == 1
        assert wrapper(_event(9)) == 1  # not refused: the first call is over
        assert calls == [1, 1]
