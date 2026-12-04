"""The NXOpen stand-in: NX modules import under it, a namespace NX has no .pyd for does not, and nothing leaks."""

from __future__ import annotations

import importlib
import sys

import pytest

from banxopen.foundation.testing import fake_nxopen


def test_nx_namespaces_with_a_pyd_import_and_their_names_resolve():
    with fake_nxopen():
        features = importlib.import_module("NXOpen.Features")
        assert features.CustomFeature is features.CustomFeature  # created once, then kept
        assert importlib.import_module("NXOpen").Features is features


def test_a_namespace_inside_another_pyd_cannot_be_imported():
    with fake_nxopen(), pytest.raises(ModuleNotFoundError, match=r"NXOpen_Features_SheetMetal\.pyd"):
        importlib.import_module("NXOpen.Features.SheetMetal")


def test_modules_imported_inside_are_unloaded_afterwards():
    with fake_nxopen():
        importlib.import_module("banxopen.foundation.nx_adapters.custom_feature")
    assert "NXOpen" not in sys.modules
    assert "banxopen.foundation.nx_adapters.custom_feature" not in sys.modules


def test_every_nx_module_of_foundation_imports():
    with fake_nxopen():
        for module in (
            "banxopen.foundation.nx_adapters.body_resolver",
            "banxopen.foundation.nx_adapters.custom_feature",
            "banxopen.foundation.nx_adapters.expression_lock",
            "banxopen.foundation.nx_adapters.requirement_store",
            "banxopen.foundation.nx_adapters.session_context",
            "banxopen.foundation.nx_adapters.undo_scope",
        ):
            importlib.import_module(module)
