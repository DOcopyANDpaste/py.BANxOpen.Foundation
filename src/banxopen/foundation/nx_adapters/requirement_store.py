"""Holds `RequirementSpec`s in the work part as native NX Requirements.

Each requirement is linked to its checked expression by a Requirement Check (`Requirement.NewCheck`). NX re-evaluates
the checks on every change (`Validation.UpdateTime.EveryChange`), so a requirement keeps watching the part after the
tool that wrote it has closed, and with no BANxOpen code loaded at all.

Three rules keep NX standing (NX 2606 crashed with signal 11 when they were broken):

- Only our own objects are opened, found by name (`BA_REQ_*`, `BA_REQ_*_CHK`). A check is paired with its requirement by
  name, never through `RequirementCheck.ParentRequirement`: on a check whose requirement was half-deleted, that call
  is the crash.
- A requirement is deleted the way NX's own journal deletes one: an undo mark, `Requirement.Delete()`, then
  `UpdateManager.DoUpdate` on that mark, which finishes the delete (the child check included). Nothing reads the
  requirement collections in between.
- A requirement no longer wanted is reused for one wanted (edited in place and renamed) before anything is deleted, and
  a changed one is edited in place, never deleted and created again.
"""

# pyright: reportAttributeAccessIssue=false, reportArgumentType=false, reportReturnType=false
# pyright: reportCallIssue=false, reportGeneralTypeIssues=false

from __future__ import annotations

import logging
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import NXOpen
import NXOpen.Validate

from banxopen.foundation.codes import FoundationCodes
from banxopen.foundation.core.requirement_diff import RequirementDiff
from banxopen.foundation.core.requirement_naming import (
    check_name,
    description_with_metadata,
    is_tool_check_name,
    is_tool_requirement_name,
    requirement_name,
    split_description,
)
from banxopen.foundation.model.requirements import (
    EqualsValueRule,
    RequirementRead,
    RequirementRule,
    RequirementSeverity,
    RequirementSpec,
    RequirementStatus,
    RequirementValueType,
    SetOfValuesRule,
    StoredRequirement,
)
from banxopen.foundation.model.results import OperationResult
from banxopen.foundation.nx_adapters.dialog_text import NxDialogText
from banxopen.foundation.nx_adapters.errors import nx_error_detail
from banxopen.foundation.nx_adapters.session_context import NxSessionContext
from banxopen.foundation.text import FoundationText

_log = logging.getLogger(__name__)

_Builder = NXOpen.Validate.RequirementBuilder

_DELETE_REQUIREMENT_MARK = "Delete Requirement"
_DELETE_CHECK_MARK = "Delete Check"
"""The undo mark names NX's own journal uses for these deletes."""


@dataclass(frozen=True, slots=True, eq=False)
class _Owned:
    spec: RequirementSpec
    status: RequirementStatus
    requirement: NXOpen.Validate.Requirement
    check: NXOpen.Validate.RequirementCheck | None
    nx_name: str


@dataclass(frozen=True, slots=True)
class _Scan:
    """One pass over the part's requirements and checks, keeping only the tool's own, by name."""

    owned: list[_Owned]
    errors: list[str]
    orphan_checks: list[tuple[str, NXOpen.Validate.RequirementCheck]]
    """Tool checks whose requirement is not in the part (left by a delete NX never finished)."""


class NxPartRequirementStore:
    """Implements `PartRequirementStore`. Create it through `banxopen.foundation.nx.create_requirement_store`."""

    def __init__(self, context: NxSessionContext, text: FoundationText | None = None) -> None:
        self._context = context
        self._text = text or FoundationText.DEFAULT

    @property
    def _work_part(self) -> NXOpen.Part:
        return self._context.work_part

    # ---- PartRequirementStore ----

    def read(self, domain: str) -> RequirementRead:
        scan = self._scan(domain)
        return RequirementRead(
            tuple(StoredRequirement(o.spec, o.status, o.nx_name) for o in scan.owned), tuple(scan.errors)
        )

    def refresh(self, domain: str, current: Sequence[RequirementSpec]) -> OperationResult[None]:
        foreign = [requirement_name(s) for s in current if s.domain != domain]
        if foreign:
            return OperationResult.fail(
                FoundationCodes.REQUIREMENT_WRONG_DOMAIN, self._text.requirements_wrong_domain(foreign, domain)
            )

        scan = self._scan(domain)
        if scan.errors:
            # Never write over what could not be read: an unreadable requirement would look absent and be
            # duplicated, or look unwanted and be deleted without anyone knowing what it said.
            return OperationResult.fail(
                FoundationCodes.REQUIREMENTS_UNREADABLE, self._text.requirements_unreadable(scan.errors)
            )
        owned = scan.owned

        diff = RequirementDiff.compute([o.spec for o in owned], current, self._text)
        if diff.errors:
            return OperationResult.fail(
                FoundationCodes.REQUIREMENT_NAME_CONFLICT, self._text.requirement_name_conflict(diff.errors)
            )
        _log.debug(
            "Requirements for '%s': %d held, %d to create, %d to update, %d to reuse, %d to delete, %d stray check(s).",
            domain,
            len(owned),
            len(diff.to_create),
            len(diff.to_update),
            len(diff.to_reuse),
            len(diff.to_delete),
            len(scan.orphan_checks),
        )

        step = "start"
        checks: list[tuple[str, NXOpen.Validate.RequirementCheck]] = []
        renamed = 0
        try:
            # Deletes first, in the order of NX's own journal (checks, then requirements, each requirement finished by
            # its own update), before any other write touches the requirements.
            for name, check in scan.orphan_checks:
                step = f"delete stray check '{name}'"
                self._delete_check(name, check)
            for spec in diff.to_delete:
                kept = self._owned_for(owned, spec)
                step = f"delete requirement '{kept.nx_name}'"
                self._delete(kept)

            written: set[int] = set()
            for existing, wanted in diff.to_update:
                kept = self._owned_for(owned, existing)
                name = requirement_name(wanted)
                step = f"update requirement '{kept.nx_name}'"
                checks.append((name, self._update(kept, wanted, name)))
                written.add(id(kept))
            for unwanted, wanted in diff.to_reuse:
                kept = self._owned_for(owned, unwanted)
                name = requirement_name(wanted)
                step = f"reuse requirement '{kept.nx_name}' as '{name}'"
                checks.append((name, self._update(kept, wanted, name)))
                written.add(id(kept))
            for spec in diff.to_create:
                name = requirement_name(spec)
                step = f"create requirement '{name}'"
                checks.append((name, self._create(spec)))

            # Unchanged ones still take the current naming (a part written before name_stem existed, say). Ownership
            # is the description's identity line, so renaming loses nothing.
            for spec in current:
                kept = next((o for o in owned if _same_identity(o.spec, spec)), None)
                if kept is None or id(kept) in written:
                    continue
                name = requirement_name(spec)
                step = f"rename '{kept.nx_name}' to '{name}'"
                check = kept.check
                if kept.nx_name != name:
                    check = self._rename(kept, name)
                    renamed += 1
                if check is not None:
                    checks.append((name, check))
        except NXOpen.NXException as ex:
            _log.error("Writing requirements for '%s' failed at %s: %s", domain, step, nx_error_detail(ex))
            return OperationResult.fail(
                FoundationCodes.REQUIREMENT_WRITE_FAILED,
                self._text.requirement_write_failed(NxDialogText.DEFAULT.nx_error(ex)),
            )

        if not diff.is_empty or renamed or scan.orphan_checks:
            _log.debug(
                "Requirements for '%s': %d created, %d updated, %d reused, %d deleted, %d renamed, %d stray check(s) "
                "deleted.",
                domain,
                len(diff.to_create),
                len(diff.to_update),
                len(diff.to_reuse),
                len(diff.to_delete),
                renamed,
                len(scan.orphan_checks),
            )

        self._evaluate(checks)
        return OperationResult.success()

    def audit(self, domain: str) -> list[str]:
        """One line per requirement `domain` owns: its check's result and every object the check is associated with,
        alive or not. A dead tag held by a check is what NX refuses on save ("an invalid tag was passed to the tag
        module"). Stray tool checks (no requirement of their name) are listed too."""
        scan = self._scan(domain)
        lines = [f"read error: {e}" for e in scan.errors]
        for o in scan.owned:
            line = o.nx_name
            check = o.check
            if check is None:
                lines.append(f"{line}, no check")
                continue
            line += f", check result {_safe_result(check)}"
            try:
                objects = check.GetAssociatedObjects() or []
                described = ["null" if obj is None else f"{obj.Tag} {self._object_status(obj.Tag)}" for obj in objects]
                line += f", associated [{', '.join(described)}]"
            except NXOpen.NXException as ex:
                line += f", associated objects unreadable: {nx_error_detail(ex)}"
            lines.append(line)
        lines.extend(f"stray check {name} (no requirement of its name)" for name, _ in scan.orphan_checks)
        return lines

    # ---- Evaluating ----

    @staticmethod
    def _evaluate(checks: Iterable[tuple[str, NXOpen.Validate.RequirementCheck]]) -> None:
        """Evaluates the checks the refresh wrote or kept, as it holds them: the part is not read again. A check NX
        has never evaluated reports Unknown until something it watches changes, and a check on an expression outside
        the update graph may never see a change. One that fails to evaluate is logged; the rest still run."""
        for name, check in checks:
            try:
                check.Evaluate()
                _log.debug("Requirement check '%s' evaluated: %s.", name, _safe_result(check))
            except NXOpen.NXException as ex:
                _log.warning("Requirement check '%s' could not be evaluated: %s", name, nx_error_detail(ex))

    def _object_status(self, tag: int) -> str:
        """For the features a check holds. Not for requirements or checks: UF reports them as not alive."""
        return "alive" if self._context.is_alive(tag) else "DEAD"

    # ---- Reading ----

    def _scan(self, domain: str) -> _Scan:
        owned: list[_Owned] = []
        errors: list[str] = []
        orphans: list[tuple[str, NXOpen.Validate.RequirementCheck]] = []
        try:
            requirements = [
                (r, name) for r in self._work_part.Requirements if is_tool_requirement_name(name := _safe_name(r))
            ]
            checks = [
                (c, name) for c in self._work_part.RequirementChecks if is_tool_check_name(name := _safe_check_name(c))
            ]
        except NXOpen.NXException as ex:
            errors.append(self._text.requirements_not_listed(NxDialogText.DEFAULT.nx_error(ex)))
            return _Scan(owned, errors, orphans)

        check_by_name: dict[str, NXOpen.Validate.RequirementCheck] = {}
        for check, name in checks:
            check_by_name.setdefault(name, check)  # a duplicate name is NX's to keep; the first one is ours
        paired = {check_name(name) for _, name in requirements}
        orphans = [(name, check) for check, name in checks if name not in paired]

        for requirement, name in requirements:
            try:
                read = self._read_spec(requirement, name, check_by_name.get(check_name(name)))
                if read is not None and read.spec.domain == domain:
                    owned.append(read)
            except NXOpen.NXException as ex:
                errors.append(self._text.requirement_unreadable(name, NxDialogText.DEFAULT.nx_error(ex)))
            except ValueError as ex:
                errors.append(self._text.requirement_value_unreadable(name, str(ex)))
        return _Scan(owned, errors, orphans)

    def _read_spec(
        self, requirement: NXOpen.Validate.Requirement, name: str, check: NXOpen.Validate.RequirementCheck | None
    ) -> _Owned | None:
        """None for a requirement carrying no BANxOpen identity line: not ours to read or to touch."""
        builder = self._work_part.Requirements.CreateRequirementBuilder(requirement)
        try:
            description, identity = split_description(builder.GetRequirementDescription() or [])
            if identity is None:
                return None

            rule: RequirementRule
            if builder.DefinitionMethodOption == _Builder.DefinitionMethodOptions.SetOfValues:
                rule = SetOfValuesRule(tuple(builder.GetValidValues() or []))
            else:
                rule = EqualsValueRule(float(builder.SingleSidedValue), builder.RequirementTolerance)

            domain, key, aspect = identity
            spec = RequirementSpec(
                domain=domain,
                key=key,
                aspect=aspect,
                value_type=(
                    RequirementValueType.STRING
                    if builder.DataTypeOption == _Builder.DataTypeOptions.String
                    else RequirementValueType.NUMBER
                ),
                rule=rule,
                severity=_severity_from_nx(builder.SeverityOption),
                checked_formula=(check.Formula or "") if check is not None else "",
                description=description,
                associated_object_keys=self._associated_keys(check),
            )
            status = RequirementStatus.UNKNOWN if check is None else _status_from_nx(check.GetCheckResult())
            return _Owned(spec, status, requirement, check, name)
        finally:
            builder.Destroy()

    def _associated_keys(self, check: NXOpen.Validate.RequirementCheck | None) -> tuple[str, ...]:
        """The check's associated objects that are still alive. A deleted feature the check still holds is left out,
        so the read no longer matches what is wanted and the next refresh rewrites the check without it."""
        if check is None:
            return ()
        everything = list(check.GetAssociatedObjects() or [])
        alive = [o for o in everything if o is not None and self._context.is_alive(o.Tag)]
        if len(alive) != len(everything):
            _log.warning(
                "Requirement check '%s' holds %d deleted object(s); its next refresh drops them.",
                _safe_check_name(check),
                len(everything) - len(alive),
            )
        return tuple(str(o.Tag) for o in alive)

    # ---- Writing ----

    @staticmethod
    def _owned_for(owned: Sequence[_Owned], spec: RequirementSpec) -> _Owned:
        return next(o for o in owned if o.spec is spec)

    def _delete(self, owned: _Owned) -> None:
        """As NX's journal deletes a requirement: an undo mark, `Delete`, then `DoUpdate` on the mark, which finishes
        the delete and takes the child check with it."""
        session = self._context.session
        mark = session.SetUndoMark(NXOpen.Session.MarkVisibility.Invisible, _DELETE_REQUIREMENT_MARK)
        owned.requirement.Delete()
        errors = session.UpdateManager.DoUpdate(mark)
        if errors:
            _log.warning("NX reported %s update error(s) deleting requirement '%s'.", errors, owned.nx_name)
        _log.debug("Requirement '%s' deleted.", owned.nx_name)

    def _delete_check(self, name: str, check: NXOpen.Validate.RequirementCheck) -> None:
        """As NX's journal deletes a check on its own: an undo mark, then `Delete`."""
        self._context.session.SetUndoMark(NXOpen.Session.MarkVisibility.Invisible, _DELETE_CHECK_MARK)
        check.Delete()
        _log.debug("Stray requirement check '%s' deleted.", name)

    def _rename(self, owned: _Owned, name: str) -> NXOpen.Validate.RequirementCheck | None:
        """Gives a kept requirement, and its check, `name`, changing nothing else. Returns its check."""
        builder = self._work_part.Requirements.CreateRequirementBuilder(owned.requirement)
        try:
            builder.Name = name
            builder.Commit()
        finally:
            _destroy_builder(builder, name)
        _name_check(owned.check, name)
        _log.debug("Requirement '%s' renamed to '%s'.", owned.nx_name, name)
        return owned.check

    def _create(self, spec: RequirementSpec) -> NXOpen.Validate.RequirementCheck:
        name = requirement_name(spec)
        # A typed null, not None: the Python binding refuses None here ("Expecting NXOpen.Validate.Requirement type,
        # found NoneType"), as Siemens' samples show for builders (CreateNodeBuilder(NXOpen.Schematic.Node.Null)).
        # The stubs leave `.Null` out.
        builder = self._work_part.Requirements.CreateRequirementBuilder(NXOpen.Validate.Requirement.Null)
        try:
            builder.RequirementTypeOption = _Builder.RequirementTypeOptions.ValidationLimit
            builder.Name = name
            _fill_builder(builder, spec)
            requirement = builder.Commit()
        finally:
            _destroy_builder(builder, name)

        check = requirement.NewCheck(check_name(name), spec.checked_formula)
        check.SetUpdateControl(NXOpen.Validation.UpdateTime.EveryChange)
        objects = self._resolve_objects(spec.associated_object_keys, name)
        if objects:
            check.SetAssociatedObjects(objects)
        _log.debug("Requirement '%s' created.", name)
        return check

    def _update(self, owned: _Owned, spec: RequirementSpec, name: str) -> NXOpen.Validate.RequirementCheck:
        """The same requirement and check, edited to `spec` and named `name`: its values, severity, description and
        name in one commit of a builder on it, then the check's name, formula and associated objects. Returns its check.

        The name goes through the builder, as `_create` sets it: `Requirement.SetName` fails on NX 2606 ("NX 0: File
        not found"), and once failed after the builder had committed, it left the new identity under the old name."""
        builder = self._work_part.Requirements.CreateRequirementBuilder(owned.requirement)
        try:
            if name != owned.nx_name:
                builder.Name = name
            _fill_builder(builder, spec)
            builder.Commit()
        finally:
            _destroy_builder(builder, name)

        check = owned.check
        if check is None:
            check = owned.requirement.NewCheck(check_name(name), spec.checked_formula)
        else:
            _name_check(check, name)
            if (check.Formula or "") != spec.checked_formula:
                check.SetFormula(spec.checked_formula)
        check.SetUpdateControl(NXOpen.Validation.UpdateTime.EveryChange)
        check.SetAssociatedObjects(self._resolve_objects(spec.associated_object_keys, name))
        return check

    def _resolve_objects(self, keys: Iterable[str], requirement_name: str) -> list[NXOpen.NXObject]:
        """A key that no longer resolves (the feature was deleted since the inventory was read) is left out with a
        warning: the check still guards the part, it just highlights one object fewer."""
        objects: list[NXOpen.NXObject] = []
        for key in keys:
            found: NXOpen.NXObject | None = None
            try:
                # Alive first: a tag of a deleted object can still come back from the manager, and handing it to the
                # check leaves a dead reference in the part that fails its save.
                tag = int(key)
                if self._context.is_alive(tag):
                    obj = NXOpen.TaggedObjectManager.GetTaggedObject(tag)
                    found = obj if isinstance(obj, NXOpen.NXObject) else None
            except (ValueError, NXOpen.NXException):
                found = None

            if found is None:
                _log.warning(
                    "Requirement '%s': object %s no longer exists and is not highlighted by its check.",
                    requirement_name,
                    key,
                )
            else:
                objects.append(found)
        return objects


def _fill_builder(builder: _Builder, spec: RequirementSpec) -> None:
    """Every field a requirement takes from its spec, the name and requirement type aside: the same for a new
    requirement and one edited in place."""
    builder.DataTypeOption = (
        _Builder.DataTypeOptions.String
        if spec.value_type is RequirementValueType.STRING
        else _Builder.DataTypeOptions.Number
    )
    builder.SeverityOption = _severity_to_nx(spec.severity)
    match spec.rule:
        case SetOfValuesRule(values=values):
            builder.DefinitionMethodOption = _Builder.DefinitionMethodOptions.SetOfValues
            builder.SetValidValues(list(values))
        case EqualsValueRule(value=value, tolerance=tolerance):
            builder.DefinitionMethodOption = _Builder.DefinitionMethodOptions.SingleSidedComparison
            builder.RelationalOperatorOption = _Builder.RelationalOperatorOptions.Equal
            builder.SingleSidedValue = repr(value)  # shortest round-trip form
            builder.RequirementTolerance = tolerance
    builder.SetRequirementDescription(list(description_with_metadata(spec)))


def _name_check(check: NXOpen.Validate.RequirementCheck | None, name: str) -> None:
    """The check takes its requirement's name `name` (`check_name`): the scan pairs them by it. `CheckName` is
    settable."""
    if check is not None and _safe_check_name(check) != check_name(name):
        check.CheckName = check_name(name)


def _destroy_builder(builder: _Builder, name: str) -> None:
    """A builder whose Commit failed may already be gone: its Destroy failing must not hide the Commit's own error."""
    try:
        builder.Destroy()
    except NXOpen.NXException as ex:
        _log.warning("Destroying the requirement builder of '%s' failed: %s", name, nx_error_detail(ex))


def _same_identity(a: RequirementSpec, b: RequirementSpec) -> bool:
    return (a.domain, a.key, a.aspect) == (b.domain, b.key, b.aspect)


def _safe_name(requirement: NXOpen.Validate.Requirement) -> str:
    """Empty when NX cannot say: such a requirement is not ours and is never opened."""
    try:
        return requirement.Name or ""
    except NXOpen.NXException:
        return ""


def _safe_check_name(check: NXOpen.Validate.RequirementCheck) -> str:
    try:
        return check.CheckName or ""
    except NXOpen.NXException:
        return ""


def _safe_result(check: NXOpen.Validate.RequirementCheck) -> str:
    try:
        return _status_from_nx(check.GetCheckResult()).value
    except NXOpen.NXException as ex:
        return f"unreadable (NX {getattr(ex, 'ErrorCode', '?')})"


def _severity_to_nx(severity: RequirementSeverity) -> _Builder.SeverityOptions:
    if severity is RequirementSeverity.ERROR:
        return _Builder.SeverityOptions.Error
    if severity is RequirementSeverity.INFORMATION:
        return _Builder.SeverityOptions.Information
    return _Builder.SeverityOptions.Warning


def _severity_from_nx(severity: _Builder.SeverityOptions) -> RequirementSeverity:
    if severity == _Builder.SeverityOptions.Error:
        return RequirementSeverity.ERROR
    if severity == _Builder.SeverityOptions.Information:
        return RequirementSeverity.INFORMATION
    return RequirementSeverity.WARNING


def _status_from_nx(result: NXOpen.Validation.Result) -> RequirementStatus:
    results = NXOpen.Validation.Result
    mapping = {
        results.Pass: RequirementStatus.PASS,
        results.Information: RequirementStatus.INFORMATION,
        results.Warning: RequirementStatus.WARNING,
        results.Failed: RequirementStatus.FAILED,
        results.Skipped: RequirementStatus.SKIPPED,
    }
    return mapping.get(result, RequirementStatus.UNKNOWN)
