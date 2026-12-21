"""The requirement store's writing, under the NXOpen stand-in with plain fake NX objects. Reading a part back is
checked in NX."""

from __future__ import annotations

import importlib
from dataclasses import replace
from types import SimpleNamespace
from typing import Any

import pytest

from banxopen.foundation.testing import fake_nxopen

from builders import spec


class _NxError(Exception):
    """Stands in for NXOpen.NXException, a MagicMock under the stand-in, which `except` cannot catch."""


class _Builder:
    """Stands in for a RequirementBuilder: records what is set and done."""

    def __init__(self, calls: list[Any], commit_error: Exception | None = None) -> None:
        self.calls = calls
        self._commit_error = commit_error

    def __setattr__(self, name: str, value: Any) -> None:
        if name in ("calls", "_commit_error"):
            object.__setattr__(self, name, value)
        else:
            self.calls.append(("set", name))

    def __getattr__(self, name: str) -> Any:
        return lambda *args: self.calls.append((name, args))

    def Commit(self) -> Any:  # noqa: N802  (NX's name)
        if self._commit_error is not None:
            raise self._commit_error
        self.calls.append(("Commit", ()))
        return SimpleNamespace(Tag=7)

    def Destroy(self) -> None:  # noqa: N802  (NX's name)
        raise _NxError("Invalid self parameter passed., Object no longer exists")


def _store(monkeypatch: pytest.MonkeyPatch, builder: _Builder) -> tuple[Any, list[Any]]:
    module = importlib.import_module("banxopen.foundation.nx_adapters.requirement_store")
    monkeypatch.setattr(module.NXOpen, "NXException", _NxError)
    created: list[Any] = []

    def create_builder(requirement: Any) -> _Builder:
        created.append(requirement)
        return builder

    part = SimpleNamespace(Requirements=SimpleNamespace(CreateRequirementBuilder=create_builder))
    store = module.NxPartRequirementStore(SimpleNamespace(work_part=part, is_alive=lambda tag: True))
    monkeypatch.setattr(store, "_resolve_objects", lambda keys, name: [SimpleNamespace(Tag=int(k)) for k in keys])
    return store, created


def test_a_changed_requirement_is_edited_in_place_not_deleted_and_created_again(monkeypatch: pytest.MonkeyPatch):
    """A second bead of the same SPEC: NX keeps a deleted requirement's name taken, so re-creating it collided."""
    with fake_nxopen():
        calls: list[Any] = []
        store, created = _store(monkeypatch, _Builder(calls))
        module = importlib.import_module("banxopen.foundation.nx_adapters.requirement_store")
        check_calls: list[Any] = []
        check = SimpleNamespace(
            Formula="expr",
            SetFormula=lambda f: check_calls.append(("SetFormula", f)),
            SetUpdateControl=lambda t: check_calls.append(("SetUpdateControl",)),
            SetAssociatedObjects=lambda objs: check_calls.append(("SetAssociatedObjects", [o.Tag for o in objs])),
        )
        requirement = SimpleNamespace(Tag=5, Delete=lambda: pytest.fail("an edit must not delete"))
        held = spec(objects=("101",))
        owned = module._Owned(held, None, requirement, check, "BA_REQ_D_K_A")

        store._update(owned, replace(held, associated_object_keys=("101", "102")))

        assert created == [requirement]  # a builder on the existing requirement, never on Null
        assert ("Commit", ()) in calls and ("set", "Name") not in calls
        assert ("SetAssociatedObjects", [101, 102]) in check_calls
        assert not any(c[0] == "SetFormula" for c in check_calls)  # the formula did not change


def test_a_failed_commit_reports_its_own_error_not_the_destroy_after_it(monkeypatch: pytest.MonkeyPatch):
    with fake_nxopen():
        store, _ = _store(monkeypatch, _Builder([], commit_error=_NxError("Requirement already exists.")))
        with pytest.raises(_NxError, match="Requirement already exists"):
            store._create(spec())


def test_refresh_updates_a_changed_requirement_and_deletes_only_unwanted_ones(monkeypatch: pytest.MonkeyPatch):
    with fake_nxopen():
        store, _ = _store(monkeypatch, _Builder([]))
        module = importlib.import_module("banxopen.foundation.nx_adapters.requirement_store")
        changed, unwanted = spec(key="changed"), spec(key="unwanted")
        owned = [
            module._Owned(s, None, SimpleNamespace(Tag=i), None, module.requirement_name(s))
            for i, s in enumerate((changed, unwanted))
        ]
        done: list[tuple[str, str]] = []
        monkeypatch.setattr(store, "_read_owned", lambda domain: (owned, []))
        monkeypatch.setattr(store, "_evaluate", lambda domain: None)
        monkeypatch.setattr(store, "_delete", lambda o: done.append(("delete", o.spec.key)))
        monkeypatch.setattr(store, "_update", lambda o, s: done.append(("update", s.key)))
        monkeypatch.setattr(store, "_create", lambda s: done.append(("create", s.key)))

        result = store.refresh("D", [replace(changed, associated_object_keys=("101", "103")), spec(key="new")])

        assert result.ok
        assert done == [("delete", "unwanted"), ("update", "changed"), ("create", "new")]
