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
            CheckName="BA_REQ_D_K_A_CHK",
            Formula="expr",
            SetFormula=lambda f: check_calls.append(("SetFormula", f)),
            SetUpdateControl=lambda t: check_calls.append(("SetUpdateControl",)),
            SetAssociatedObjects=lambda objs: check_calls.append(("SetAssociatedObjects", [o.Tag for o in objs])),
        )
        requirement = SimpleNamespace(Tag=5, Delete=lambda: pytest.fail("an edit must not delete"))
        held = spec(objects=("101",))
        owned = module._Owned(held, None, requirement, check, "BA_REQ_D_K_A")

        store._update(owned, replace(held, associated_object_keys=("101", "102")), "BA_REQ_D_K_A")

        assert created == [requirement]  # a builder on the existing requirement, never on Null
        assert ("Commit", ()) in calls and ("set", "Name") not in calls
        assert ("SetAssociatedObjects", [101, 102]) in check_calls
        assert not any(c[0] == "SetFormula" for c in check_calls)  # the formula did not change


def test_a_failed_commit_reports_its_own_error_not_the_destroy_after_it(monkeypatch: pytest.MonkeyPatch):
    with fake_nxopen():
        store, _ = _store(monkeypatch, _Builder([], commit_error=_NxError("Requirement already exists.")))
        with pytest.raises(_NxError, match="Requirement already exists"):
            store._create(spec())


def _module() -> Any:
    return importlib.import_module("banxopen.foundation.nx_adapters.requirement_store")


def _scripted_refresh(
    monkeypatch: pytest.MonkeyPatch, held: list[Any], orphans: list[Any] | None = None
) -> tuple[Any, list[Any]]:
    """A store whose scan returns `held` (specs) and `orphans` ((name, check)), with every NX write recorded."""
    store, _ = _store(monkeypatch, _Builder([]))
    module = _module()
    owned = [
        module._Owned(s, None, SimpleNamespace(Tag=i), None, module.requirement_name(s)) for i, s in enumerate(held)
    ]
    done: list[Any] = []
    monkeypatch.setattr(store, "_scan", lambda domain: module._Scan(owned, [], list(orphans or [])))
    monkeypatch.setattr(store, "_evaluate", lambda checks: done.append(("evaluate", [n for n, _ in checks])))
    monkeypatch.setattr(store, "_delete", lambda o: done.append(("delete", o.spec.key)))
    monkeypatch.setattr(store, "_delete_check", lambda name, check: done.append(("delete check", name)))
    monkeypatch.setattr(store, "_create", lambda s: done.append(("create", s.key)) or f"check {s.key}")

    def update(o: Any, s: Any, name: str) -> str:
        done.append(("update", o.spec.key, s.key, name))
        return f"check {s.key}"

    monkeypatch.setattr(store, "_update", update)
    monkeypatch.setattr(store, "_rename", lambda o, name: done.append(("rename", o.nx_name, name)) or o.check)
    return store, done


def test_refresh_updates_a_changed_requirement_in_place(monkeypatch: pytest.MonkeyPatch):
    with fake_nxopen():
        changed = spec(key="changed")
        store, done = _scripted_refresh(monkeypatch, [changed])

        assert store.refresh("D", [replace(changed, associated_object_keys=("101", "103"))]).ok

        assert ("update", "changed", "changed", _module().requirement_name(changed)) in done
        assert not any(d[0] in ("delete", "create") for d in done)


def test_refresh_reuses_an_unwanted_requirement_for_a_new_one_instead_of_deleting(monkeypatch: pytest.MonkeyPatch):
    """A bead edited from SPEC -2 to -3: the -2 requirement becomes the -3 one; nothing is deleted."""
    with fake_nxopen():
        old, new = spec(key="STD|B-2"), spec(key="STD|B-3")
        store, done = _scripted_refresh(monkeypatch, [old])

        assert store.refresh("D", [new]).ok

        module = _module()
        # One builder commit takes the new values and the new name: no separate rename to fail after it.
        assert done[0] == ("update", "STD|B-2", "STD|B-3", module.requirement_name(new))
        assert not any(d[0] in ("delete", "create", "rename") for d in done)
        assert done[-1] == ("evaluate", [module.requirement_name(new)])


def test_refresh_deletes_only_what_nothing_reuses_and_deletes_first(monkeypatch: pytest.MonkeyPatch):
    with fake_nxopen():
        kept, gone_a, gone_b = spec(key="kept"), spec(key="gone-a"), spec(key="gone-b")
        stray = ("BA_REQ_X_CHK", SimpleNamespace())
        store, done = _scripted_refresh(monkeypatch, [kept, gone_a, gone_b], [stray])

        assert store.refresh("D", [replace(kept), spec(key="new")]).ok

        kinds = [d[0] for d in done]
        assert done[0] == ("delete check", "BA_REQ_X_CHK")  # stray checks, then requirements, as NX's journal does
        assert done[1] == ("delete", "gone-b")  # gone-a was reused for "new"
        assert ("update", "gone-a", "new", _module().requirement_name(spec(key="new"))) in done
        assert "create" not in kinds
        assert kinds.index("delete") < kinds.index("update")


class _Check:
    """A fake RequirementCheck whose ParentRequirement is the NX 2606 crash."""

    def __init__(self, name: str) -> None:
        self.CheckName = name

    @property
    def ParentRequirement(self) -> Any:  # noqa: N802  (NX's name)
        pytest.fail("ParentRequirement crashed NX on a half-deleted check: it must never be read")


class _Requirement:
    def __init__(self, tag: int, name: str | None) -> None:
        self.Tag = tag
        self._name = name

    @property
    def Name(self) -> str:  # noqa: N802  (NX's name)
        if self._name is None:
            raise _NxError("Invalid string size")
        return self._name


def test_scan_pairs_checks_by_name_opens_only_tool_requirements_and_finds_stray_checks(monkeypatch: pytest.MonkeyPatch):
    with fake_nxopen():
        module = _module()
        monkeypatch.setattr(module.NXOpen, "NXException", _NxError)
        requirements = [
            _Requirement(1, "BA_REQ_BEAD_B1_PAIR"),
            _Requirement(2, "SOMEONE_ELSES"),
            _Requirement(3, None),  # a name NX cannot read: the half-deleted object of the crash
            _Requirement(4, ""),
        ]
        ours, stray, foreign = _Check("BA_REQ_BEAD_B1_PAIR_CHK"), _Check("BA_REQ_BEAD_B2_PAIR_CHK"), _Check("OTHER")
        part = SimpleNamespace(Requirements=requirements, RequirementChecks=[ours, stray, foreign])
        store = module.NxPartRequirementStore(SimpleNamespace(work_part=part, is_alive=lambda tag: True))
        opened: list[Any] = []

        def read_spec(requirement: Any, name: str, check: Any) -> Any:
            opened.append((requirement.Tag, name, check))
            return module._Owned(spec(), None, requirement, check, name)

        monkeypatch.setattr(store, "_read_spec", read_spec)

        scan = store._scan("D")

        assert opened == [(1, "BA_REQ_BEAD_B1_PAIR", ours)]
        assert scan.orphan_checks == [("BA_REQ_BEAD_B2_PAIR_CHK", stray)]
        assert scan.errors == []


def test_delete_follows_nx_journal_mark_then_delete_then_update(monkeypatch: pytest.MonkeyPatch):
    with fake_nxopen():
        module = _module()
        calls: list[Any] = []
        session = SimpleNamespace(
            SetUndoMark=lambda visibility, name: calls.append(("mark", name)) or 42,
            UpdateManager=SimpleNamespace(DoUpdate=lambda mark: calls.append(("DoUpdate", mark)) or 0),
        )
        store = module.NxPartRequirementStore(SimpleNamespace(work_part=None, session=session, is_alive=lambda t: True))
        requirement = SimpleNamespace(Delete=lambda: calls.append(("Delete",)))
        store._delete(module._Owned(spec(), None, requirement, None, "BA_REQ_D_K_A"))

        assert calls == [("mark", "Delete Requirement"), ("Delete",), ("DoUpdate", 42)]


def test_an_update_renames_through_the_builder_and_the_check_by_its_name(monkeypatch: pytest.MonkeyPatch):
    """NX 2606 refused Requirement.SetName ("NX 0: File not found") after the builder had committed the new values."""
    with fake_nxopen():
        calls: list[Any] = []
        store, _ = _store(monkeypatch, _Builder(calls))
        module = _module()
        check = SimpleNamespace(
            CheckName="BA_REQ_OLD_CHK",
            Formula="expr",
            SetUpdateControl=lambda t: None,
            SetAssociatedObjects=lambda objs: None,
        )
        requirement = SimpleNamespace(Tag=5, SetName=lambda n: pytest.fail("Requirement.SetName fails in NX"))
        held = spec()
        owned = module._Owned(held, None, requirement, check, "BA_REQ_OLD")

        store._update(owned, held, "BA_REQ_NEW")

        assert calls.index(("set", "Name")) < calls.index(("Commit", ()))
        assert check.CheckName == "BA_REQ_NEW_CHK"


def test_a_rename_alone_commits_only_the_name(monkeypatch: pytest.MonkeyPatch):
    with fake_nxopen():
        calls: list[Any] = []
        store, created = _store(monkeypatch, _Builder(calls))
        module = _module()
        check = SimpleNamespace(CheckName="BA_REQ_OLD_CHK")
        requirement = SimpleNamespace(Tag=5, SetName=lambda n: pytest.fail("Requirement.SetName fails in NX"))

        assert store._rename(module._Owned(spec(), None, requirement, check, "BA_REQ_OLD"), "BA_REQ_NEW") is check

        assert created == [requirement]
        assert calls == [("set", "Name"), ("Commit", ())]
        assert check.CheckName == "BA_REQ_NEW_CHK"
