"""NX custom features: registering a class's callbacks (the core library), owning native features as construction
features, reading and writing the feature data, and committing a feature (the UI library).

Follows the Siemens samples in UGOPEN/SampleNXOpenApplications:
- Python CompositeCurve: how a class is registered and how a feature is committed.
- C++ TelescopeMirror: construction features are created once in PreUpdate and found again by name.
- C++ BlockAndCylinder: an edit writes the edited feature's own data in place.

This module keeps the registered callbacks alive for the whole NX session, so the developer purge leaves it loaded
(`purge_banxopen_modules`).

A core library runs in a Python interpreter of its own, which NX starts when a part first needs the class. Keep its
import chain thin: NXOpen, this module and the feature's own building code; no services, configuration or data
loading. Never `import` an NXOpen namespace that has no .pyd of its own (`NXOpen.Features.SheetMetal` lives inside
NXOpen_Features.pyd): it can fail in that interpreter (`ModuleNotFoundError`) although it works in the dialog's. Take
such a type from the object instead, e.g. `type(builder).HeightSideOptions`."""

# NX 2412's Python stubs declare instance methods without `self`, type enum members as int and refuse None for a null
# object; these rules would only report those stub defects here.
# pyright: reportAttributeAccessIssue=false, reportArgumentType=false, reportReturnType=false
# pyright: reportCallIssue=false, reportGeneralTypeIssues=false

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from typing import Any

import NXOpen
import NXOpen.Features

from banxopen.foundation.codes import FoundationCodes
from banxopen.foundation.core.custom_features import ACCESSORS, run_guarded, value_problems
from banxopen.foundation.model.custom_features import (
    CustomAttributeKind,
    CustomAttributeSpec,
    CustomFeatureError,
    CustomFeatureSchema,
)
from banxopen.foundation.model.results import OperationResult
from banxopen.foundation.nx_adapters.errors import nx_error_detail
from banxopen.foundation.text import FoundationText

_log = logging.getLogger(__name__)

CustomFeatureCallback = Callable[[Any], None]
"""A callback body: takes the NX event, returns nothing, and raises (ideally `CustomFeatureError`) to fail."""

_registered: dict[str, list[Callable[[Any], int]]] = {}
"""Class name -> the wrappers handed to NX. Held here so they live as long as the session, and so a second
registration in one session is refused instead of every callback running twice."""


# ---- Core library: registration ----


def core_unload_option() -> int:
    """What a core library's `GetUnloadOption` returns: its callbacks must live as long as the session.
    (`LibraryUnloadOption` is missing from the NX 2412 stubs.)"""
    return int(NXOpen.Session.LibraryUnloadOption.AtTermination)


def register_custom_feature_class(
    class_name: str,
    *,
    pre_update: CustomFeatureCallback | None = None,
    internal_pre_update: CustomFeatureCallback | None = None,
    create_geometry: CustomFeatureCallback | None = None,
    information: CustomFeatureCallback | None = None,
) -> None:
    """Registers the callbacks of the class named `FeatureClass` in CustomFeatureConfiguration.xml. Call it once, from
    the core library's `main`.

    Each body runs guarded. A failure is logged at error level (with the traceback, unless it is a
    `CustomFeatureError`) and put on the feature with `LogDiagnostic`. The callback then returns 1 to NX. Bodies must
    follow NX's rules for each callback: for example, no rename, user attribute, undo mark or UI during an update."""
    if class_name in _registered:
        _log.warning(
            "Custom feature class '%s' is already registered in this session; its callbacks are not added again.",
            class_name,
        )
        return
    cf_class = NXOpen.Session.GetSession().CustomFeatureClassManager.GetClassFromName(class_name)
    wrappers: list[Callable[[Any], int]] = []
    for name, body, add in (
        ("pre-update", pre_update, cf_class.AddPreUpdateHandler),
        ("internal feature pre-update", internal_pre_update, cf_class.AddInternalFeaturePreUpdateHandler),
        ("create geometry", create_geometry, cf_class.AddCreateFeatureGeometryHandler),
        ("information", information, cf_class.AddInformationHandler),
    ):
        if body is not None:
            wrapper = _guarded(class_name, name, body)
            add(wrapper)
            wrappers.append(wrapper)
    _registered[class_name] = wrappers
    _log.info("Custom feature class '%s' registered (%d callbacks).", class_name, len(wrappers))


_running: set[tuple[str, str, int]] = set()
"""(class, callback, custom feature tag) of every callback body running now."""


def _guarded(class_name: str, what: str, body: CustomFeatureCallback) -> Callable[[Any], int]:
    """Also refuses re-entry. A PreUpdate that commits a construction feature runs an NX update, and that update can
    call the same callback for the same custom feature again before the first call has returned (NX 2606, a bead on a
    sketch drawn on the fly inside the dialog). The nested call found no construction feature yet and built a second
    one, which made the first fail. The nested call now returns 0 untouched: the running one finishes the work."""

    def run(event: Any) -> int:
        key = (class_name, what, _custom_feature_tag(event))
        if key in _running:
            _log.info(
                "%s %s of %s re-entered by NX's update; the call already running finishes it.",
                class_name,
                what,
                _custom_feature_label(event),
            )
            event.ErrorCode = 0
            return 0
        _running.add(key)
        try:
            return _run(event)
        finally:
            _running.discard(key)

    def _run(event: Any) -> int:
        _log.debug("%s %s: start", class_name, what)

        def report(ex: Exception) -> None:
            if isinstance(ex, CustomFeatureError):
                _log.error("%s %s failed: %s", class_name, what, ex)
            else:
                _log.error("%s %s failed unexpectedly.", class_name, what, exc_info=ex)
            _log_diagnostic(event, f"{what} failed: {ex}")

        error = run_guarded(lambda: body(event), report)
        event.ErrorCode = error  # deprecated in NX12.0.1, but the Python sample sets it as well as returning it
        _log.debug("%s %s: %s", class_name, what, "failed" if error else "done")
        return error

    return run


def _custom_feature_tag(event: Any) -> int:
    """0 when NX cannot say: such calls then share one key, so a nested one is still refused."""
    try:
        return int(event.GetCustomFeature().Tag)
    except NXOpen.NXException as ex:
        _log.warning("The custom feature of a callback could not be read: %s", nx_error_detail(ex))
        return 0


def _custom_feature_label(event: Any) -> str:
    try:
        return str(event.GetCustomFeature().JournalIdentifier)
    except NXOpen.NXException:
        return "a custom feature"


def _log_diagnostic(event: Any, message: str) -> None:
    """On the feature, where the user sees it. Warning is the highest `DiagnosticType` NX offers."""
    try:
        event.GetCustomFeature().LogDiagnostic(1, message, NXOpen.Features.Feature.DiagnosticType.Warning)
    except NXOpen.NXException as ex:
        _log.error("The failure could not be logged on the custom feature: %s", nx_error_detail(ex))


# ---- Core library: construction features ----


def find_construction_feature(owner: Any, name: str) -> NXOpen.Features.Feature | None:
    """The construction feature named `name`, of a custom feature or of a callback event (both have
    `GetConstructionFeatures`)."""
    for data in owner.GetConstructionFeatures():
        feature = data.GetFeature()
        if feature.Name == name:
            return feature
    return None


def ensure_construction_feature(
    event: Any,
    name: str,
    create: Callable[[], NXOpen.Features.Feature],
    *,
    show_in_graphics: bool = True,
) -> NXOpen.Features.Feature:
    """From a PreUpdate callback: the construction feature named `name`, created by `create` and named the first time.
    NX is handed the full list every time, because any construction feature left out is deleted, so the others are
    kept with their visibility."""
    kept: list[Any] = []
    found: NXOpen.Features.Feature | None = None
    for existing in event.GetConstructionFeatures():
        feature = existing.GetFeature()
        data = event.CreateConstructionFeatureData(feature)
        data.ShowInGraphicView = existing.ShowInGraphicView
        kept.append(data)
        if feature.Name == name:
            found = feature
    if found is None:
        found = create()
        found.SetName(name)
        data = event.CreateConstructionFeatureData(found)
        data.ShowInGraphicView = show_in_graphics
        kept.append(data)
        _log.debug("Construction feature '%s' created: %s", name, found.JournalIdentifier)
    event.SetConstructionFeatures(kept)
    return found


# ---- Feature data ----


def read_custom_attributes(feature: NXOpen.Features.CustomFeature, schema: CustomFeatureSchema) -> dict[str, Any]:
    """Every attribute of `schema`. Raises `CustomFeatureError` when the feature's data lacks one."""
    data = feature.FeatureData
    if data.ClassName != schema.class_name:
        raise CustomFeatureError(f"{feature.JournalIdentifier} is a '{data.ClassName}', not a '{schema.class_name}'.")
    values: dict[str, Any] = {}
    for spec in schema.attributes:
        accessors = ACCESSORS[spec.kind]
        if not data.HasCustomAttribute(spec.name, _attribute_type(spec)):
            raise CustomFeatureError(f"{feature.JournalIdentifier} has no {spec.kind} attribute '{spec.name}'.")
        attribute = getattr(data, accessors.by_name)(spec.name)
        values[spec.name] = attribute.Value
    return values


def create_custom_feature_data(
    part: NXOpen.Part, schema: CustomFeatureSchema, values: Mapping[str, Any]
) -> NXOpen.Features.CustomFeatureData:
    """New feature data for a create: every attribute of `schema`. An EXPRESSION is given as its formula and created
    as a system expression the feature owns. Raises ValueError for values that do not fit the schema (a coding
    error)."""
    _check(schema, values, partial=False)
    attributes = part.Features.CustomAttributeCollection
    created: list[Any] = []
    for spec in schema.attributes:
        properties = [NXOpen.Features.CustomAttribute.Property.MandatoryInput] if spec.mandatory_input else []
        attribute = getattr(attributes, ACCESSORS[spec.kind].create)(spec.name, properties)
        value = values[spec.name]
        if spec.kind is CustomAttributeKind.EXPRESSION:
            value = _create_expression(part, spec, value)
        attribute.Value = value
        created.append(attribute)
    cf_class = NXOpen.Session.GetSession().CustomFeatureClassManager.GetClassFromName(schema.class_name)
    return part.Features.CustomFeatureDataCollection.CreateData(cf_class, created)


def write_custom_attributes(
    feature: NXOpen.Features.CustomFeature, schema: CustomFeatureSchema, values: Mapping[str, Any]
) -> None:
    """For an edit: writes `values` (any subset of `schema`) into the edited feature's own data, as the BlockAndCylinder
    sample does. An EXPRESSION's formula is edited in place, so the feature keeps the same expression."""
    _check(schema, values, partial=True)
    data = feature.FeatureData
    for name, value in values.items():
        spec = schema.attribute(name)
        attribute = getattr(data, ACCESSORS[spec.kind].by_name)(name)
        if spec.kind is CustomAttributeKind.EXPRESSION:
            part = feature.OwningPart
            part.Expressions.EditExpressionWithUnits(attribute.Value, _unit(part, spec), value)
        else:
            attribute.Value = value


def _check(schema: CustomFeatureSchema, values: Mapping[str, Any], *, partial: bool) -> None:
    problems = value_problems(schema, values, partial=partial)
    if problems:
        raise ValueError(f"Values for custom feature '{schema.class_name}': {' '.join(problems)}")


def _attribute_type(spec: CustomAttributeSpec) -> Any:
    return getattr(NXOpen.Features.CustomAttribute.Type, ACCESSORS[spec.kind].type_member)


def _unit(part: NXOpen.Part, spec: CustomAttributeSpec) -> Any:
    return part.UnitCollection.GetBase(spec.unit) if spec.unit is not None else None


def _create_expression(part: NXOpen.Part, spec: CustomAttributeSpec, formula: str) -> NXOpen.Expression:
    if spec.unit is None:
        return part.Expressions.CreateSystemExpression(formula)
    return part.Expressions.CreateSystemExpressionWithUnits(formula, _unit(part, spec))


# ---- UI library ----


def edited_custom_feature(class_name: str) -> NXOpen.Features.CustomFeature | None:
    """The custom feature NX is editing (Edit with Rollback launched the UI library), or None when creating. Raises
    `CustomFeatureError` when a feature of another class is being edited."""
    edited = NXOpen.Session.GetSession().CustomFeatureClassManager.GetEditedCustomFeature()
    if edited is None:
        return None
    actual = edited.FeatureData.ClassName
    if actual != class_name:
        raise CustomFeatureError(f"{edited.JournalIdentifier} is a '{actual}', not a '{class_name}'.")
    return edited


def commit_custom_feature(
    part: NXOpen.Part,
    edited: NXOpen.Features.CustomFeature | None,
    data: NXOpen.Features.CustomFeatureData | None = None,
    text: FoundationText | None = None,
) -> OperationResult[NXOpen.Features.CustomFeature]:
    """Creates a feature from `data` (`edited` None), or commits the edit of `edited`, whose data was written in place
    (`data` None). Run it inside the caller's `UndoScope`."""
    if edited is None and data is None:
        raise ValueError("A new custom feature needs its feature data.")
    text = text or FoundationText.DEFAULT
    builder = part.Features.CreateCustomFeatureBuilder(edited)
    try:
        if data is not None:
            builder.FeatureData = data
        feature = builder.CommitFeature()
        _log.debug("Custom feature committed: %s", feature.JournalIdentifier)
        return OperationResult.success(feature)
    except NXOpen.NXException as ex:
        _log.error("Committing a custom feature failed: %s", nx_error_detail(ex))
        return OperationResult.fail(
            FoundationCodes.CUSTOM_FEATURE_COMMIT_FAILED, text.custom_feature_commit_failed(nx_error_detail(ex))
        )
    finally:
        builder.Destroy()
