"""Test support: a stand-in for NXOpen, so a test can import modules that need NX and catch a wrong import without NX.

    with fake_nxopen():
        importlib.import_module("banxopen.bead.feature")

Inside the block, `import NXOpen` and `import NXOpen.<Namespace>` give modules whose every attribute is a `MagicMock`,
so a module's top level runs. A wrong import still fails: a name missing from one of our packages raises `ImportError`
as usual. The stand-in also follows NX's own rule for its namespaces: only those with a .pyd of their own
(`NXBIN/python/NXOpen_<Namespace>.pyd`) can be imported. `NXOpen.Features.SheetMetal`, for example, lives inside
NXOpen_Features.pyd. Importing it works in the first interpreter that loads NXOpen_Features, but fails in a custom
feature's core library, which runs in an interpreter of its own. Here it always fails.

On leaving the block, every module imported inside it is unloaded again, so the next test sees a clean `sys.modules`.
"""

from __future__ import annotations

import importlib.abc
import importlib.machinery
import importlib.util
import sys
import types
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Final
from unittest.mock import MagicMock

PYD_NAMESPACES: Final = frozenset(
    "NXOpen." + name
    for name in [
        "AECDesign",
        "Annotations",
        "Appearance",
        "Assemblies",
        "BlockStyler",
        "BodyDes",
        "CADCAEPrep",
        "CAE",
        "CAM",
        "CableRouter",
        "CaeDseWorkflow",
        "CollaborationApplication",
        "ContactlessInspection",
        "DMU",
        "DSE",
        "DSEDesignWorkflow",
        "DSEPlatform",
        "DesignSimulation",
        "Diagramming",
        "DiagrammingLibraryAuthor",
        "Die",
        "Display",
        "Drafting",
        "Drawings",
        "ElectricalRouting",
        "Facet",
        "Features",
        "Fields",
        "Formboard",
        "GCTools",
        "Gateway",
        "GeometricAnalysis",
        "GeometricUtilities",
        "Implicit",
        "Issue",
        "Layer",
        "Layout2d",
        "MBD",
        "MFGViewMaker",
        "MPA",
        "Markup",
        "MechanicalRouting",
        "Mechatronics",
        "MendixReporting",
        "MenuBar",
        "ModlDirect",
        "ModlUtils",
        "MoldCooling",
        "Motion",
        "Newapp",
        "OpenXml",
        "Optimization",
        "Options",
        "PDM",
        "PLAS",
        "PartFamily",
        "PcbExchange",
        "PhysMat",
        "Placement",
        "PlasticDesigner",
        "Positioning",
        "Preferences",
        "RegionRecognition",
        "Report",
        "Routing",
        "RoutingCommon",
        "Rule",
        "SIM",
        "Schematic",
        "Select",
        "ShapeSearch",
        "SheetMetal",
        "ShipDesign",
        "StructureDesign",
        "Sustainability",
        "TDP",
        "Tooling",
        "UF",
        "UIStyler",
        "UserDefinedObjects",
        "UserDefinedTemplate",
        "Validate",
        "VisualReporting",
        "Weld",
    ]
) | {"NXOpen"}
"""The NXOpen namespaces with a .pyd of their own (NX 2412's NXBIN/python; NX 2606 has the same scheme)."""


class _FakeNxModule(types.ModuleType):
    def __getattr__(self, name: str) -> object:
        if name.startswith("__"):
            raise AttributeError(name)
        value = MagicMock(name=f"{self.__name__}.{name}")
        setattr(self, name, value)
        return value


class _FakeNxLoader(importlib.abc.Loader):
    def create_module(self, spec: importlib.machinery.ModuleSpec) -> types.ModuleType:
        return _FakeNxModule(spec.name)

    def exec_module(self, module: types.ModuleType) -> None:
        module.__path__ = []  # a package, so its namespaces can be imported under it


class _FakeNxFinder(importlib.abc.MetaPathFinder):
    def find_spec(
        self, fullname: str, path: Sequence[str] | None, target: types.ModuleType | None = None
    ) -> importlib.machinery.ModuleSpec | None:
        if fullname != "NXOpen" and not fullname.startswith("NXOpen."):
            return None
        if fullname not in PYD_NAMESPACES:
            raise ModuleNotFoundError(
                f"No module named '{fullname}': NX has no {fullname.replace('.', '_')}.pyd. Import its parent "
                "namespace and take the type from an object (e.g. type(builder).HeightSideOptions).",
                name=fullname,
            )
        return importlib.util.spec_from_loader(fullname, _FakeNxLoader())


@contextmanager
def fake_nxopen() -> Iterator[None]:
    """NXOpen stood in for, for the block; every module imported inside it is unloaded afterwards."""
    before = set(sys.modules)
    finder = _FakeNxFinder()
    sys.meta_path.insert(0, finder)
    try:
        yield
    finally:
        sys.meta_path.remove(finder)
        for name in set(sys.modules) - before:
            del sys.modules[name]
