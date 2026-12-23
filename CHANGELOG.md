# Changelog

All notable changes to the public API (`banxopen.foundation`, `banxopen.foundation.nx`, `banxopen.foundation.ui`). Versioning is semantic, measured on the public API.

## [1.1.0] - Unreleased

NX custom features, for the BA Bead and the custom features after it. One rename in 1.0.0's API, `RequirementDiff.to_replace` (see Changed); 1.0.0 is unreleased, so nothing shipped breaks.

### Added
- NX custom features, reusable by any tool that wraps its feature as one. Shaped on the Siemens samples (Python CompositeCurve; C++ TelescopeMirror and BlockAndCylinder):
  - pure: `CustomFeatureSchema`, `CustomAttributeSpec` (factories `string`, `logical`, `integer`, `double`, `expression`, `tag`), `CustomAttributeKind`, `CustomFeatureError`.
  - core library (`banxopen.foundation.nx`):
    - `register_custom_feature_class` runs every callback guarded. A failure is logged at error level, put on the feature with `LogDiagnostic` and returned to NX as 1.
    - A second registration in one session is refused with a warning.
    - `core_unload_option` (`AtTermination`).
    - `ensure_construction_feature`, `find_construction_feature`.
  - feature data:
    - `read_custom_attributes`.
    - `create_custom_feature_data`: an expression is given as its formula and created as a system expression the feature owns.
    - `write_custom_attributes` edits the edited feature's data in place.
  - UI library: `edited_custom_feature`, `commit_custom_feature` (code `CUSTOM_FEATURE_COMMIT_FAILED`, text `custom_feature_commit_failed`).
- `TreeBinding.read_states()` (ui kit): each node's value with the state NX holds now (`GetState`), to check that a state written in a callback is still there afterwards.
- `launch_dialog(..., edit=True|False)` (ui kit) launches in `DialogMode.Edit` / `Create`, for a custom feature's UI library.
- `RequirementDiff.to_reuse`: (unwanted, wanted) pairs of the same domain, aspect and value type. The store edits the unwanted requirement into the wanted one and renames it, instead of deleting one and creating the other.
- `StoredRequirement.nx_name` (empty when not known) and `holds_exactly(held, wanted)`: whether a refresh would write nothing, names included. A sync that compared only specs missed a requirement left under its old name.

### Fixed
- A requirement that changed (a second bead of a SPEC the part already holds, say) failed to write with "Requirement already exists". It was deleted and created again under the same name, and NX keeps a deleted requirement's name taken. A changed requirement is now edited in place: the same requirement and check (`RequirementDiff.to_update`, formerly `to_replace`), so nothing users attached to it is lost. Only one that nothing reuses is deleted.
- **NX crashed (signal 11) writing requirements after a delete.** A requirement is now deleted as NX's own journal deletes one: an undo mark, `Requirement.Delete`, then `UpdateManager.DoUpdate` on that mark, which takes its check with it. Checks are paired with their requirement by name, never through `RequirementCheck.ParentRequirement` (the crash, on a half-deleted check), and only `BA_REQ_*` objects are opened. A stray `BA_REQ_*_CHK` with no requirement of its name is deleted.
- **Renaming a requirement failed** with "NX 0: File not found" (`Requirement.SetName`, NX 2606), after the builder had committed the new values: the requirement was left under its old name. A requirement is now named through its builder, in the same commit as its values, and its check through `CheckName`.
- **A custom feature callback that NX re-enters for the same feature now returns at once.** A PreUpdate committing its construction feature runs an update, and on a bead drawn on a sketch made on the fly that update called the same PreUpdate again: the nested call built a second native bead, which made the first fail and left geometry with no feature.
- A requirement builder whose `Commit` failed reported "Invalid self parameter passed" from its `Destroy`, hiding NX's own error. The `Destroy` failure is now only a warning.

### Changed
- `RequirementDiff.to_replace` is now `to_update`: a changed requirement is edited in place, not replaced (see Fixed).

### Removed
- `PartRequirementStore.audit`, a troubleshooting aid nothing calls any more.
- `purge_banxopen_modules` (developer loop) keeps `nx_adapters.custom_feature` loaded: it holds the custom feature callbacks registered for the session.

## [1.0.0] - Unreleased (first release to users)

The first release of BANxOpen Foundation to users, shipped with the Material Assignment tool. From here on, versions follow semantic versioning measured on the public API.

### Added
- `find_settings_folder(...)`, `find_standards_folder(module, accept, expected, read_variable)`, `read_standards_settings()`, `StandardsSettings`, `FolderLocation`, `StandardsFolderError`, `VariableReader`, `STANDARDS_FILE` (pure): where every module finds its two folders. Its config files are in `%UGII_SITE_DIR%\Settings\<settings folder>`, and its standard files (libraries, standards files) in `%STANDARDS_DIR%\<standards folder>`. Both variables are set for the NX session. `standards.json`, deployed inside Foundation, holds one section per location (`settings`, `standards`): the variable, the `Settings` subfolder, and each module's folder name, which may differ between the two. A site can rename any of them without a code change. No fallback: an unset variable, a module with no folder, or a folder the module does not accept is an error naming the variable and the folder.
- `nx_environment_variable(name)` (`banxopen.foundation.nx`): an NX session environment variable through `Session.GetEnvironmentVariableValue`, for variables set only in the NX session; `os.environ` may not have them. Its assumptions are traced in the syslog with `[verify]` until confirmed in NX 2606.
- `find_expression(part, name)` (`banxopen.foundation.nx`): a part's expression by name, or None.
- `banxopen.foundation.testing.fake_nxopen()`: a stand-in for NXOpen, so tests import NX modules without NX and catch a wrong import name. It refuses an NXOpen namespace that has no .pyd of its own, as NX does.
- `TreeRow.expanded` (ui kit, default `False`): `TreeBinding.show` expands that node once its children are in. Used to open every level of a filtered tree.
- `guarded_handler(what, handler, fallback)` (ui kit): wraps a tree or list handler so an error is logged, its traceback written to the Listing Window and the user told, as `ui_callback` does for dialog callbacks.
- `existing_bitmap(path)` (ui kit, pure): the path when the file exists, else `""` with a warning naming it. NX reports a missing Label bitmap with its own "unable to load bitmap" message box rather than an exception, so the path has to be checked before it reaches `Label.Bitmap`.

### Fixed
- Creating a requirement failed in NX 2606 (`TypeError: First parameter is invalid. Expecting NXOpen.Validate.Requirement type, found NoneType`): `CreateRequirementBuilder(None)`. It passes `NXOpen.Validate.Requirement.Null` now, the typed null Siemens' samples use for builders. This broke the BA Bead's Apply and any requirement write from Material Assignment.
- `TreeBinding` could not draw a single row: it inserted root rows with `InsertNode(node, None, None, ...)`, and NX's Python binding needs `NXOpen.BlockStyler.Node.Null` for "no parent" and "no node to insert after" (as Siemens' TreeListDemo sample does). `None` raised `TypeError: Second parameter is invalid. Expecting NXOpen.BlockStyler.Node type, found NoneType`. `resolve` also treats `Node.Null` as no node.
- `TreeBinding.show` raises `TreeUnavailableError` when `CreateNode` returns `None` (a control that is not built). A `TypeError` from NX is not mapped to it: it is a coding error and surfaces as one.

### Changed
- **Breaking:** `BodyInfo.volume` removed. Nothing read it, and measuring it (`NewMassProperties` per solid) was the most expensive part of every body scan.
- **Breaking:** targets NX 2606 (Designcenter) and its embedded CPython 3.12. `requires-python` is now `==3.12.*` (was `==3.11.*`), and the code uses 3.12+ syntax (type-parameter generics such as `class OperationResult[T]`), so it no longer runs on NX 2412's Python 3.11.
- Every module starts with `from __future__ import annotations`, enforced by ruff (`required-imports`). Python 3.12 evaluates annotations as soon as the code is run, so a class naming itself in an annotation, or a name imported only under `TYPE_CHECKING`, raised `NameError` on import (for example `from banxopen.foundation.nx import NxSessionContext`). Multi-exception `except` clauses are parenthesised again (`except A, B:` needs Python 3.14).

## Pre-release history

Development versions before the first release to users; kept for reference.

### Pre-release 1.1.0 - 2026-10-28

#### Added
- ui-kit trees and menus, shared by the Material Assignment and Bead tools, which each had their own C# `TreeBinding`:
  - pure values: `TreeRow` (text, value, columns, children, checkbox `state`, `warning`), `MenuItem`, `SEPARATOR`,
    `CHECKED` / `UNCHECKED`;
  - NX: `TreeBinding` (`show`, `resolve`, `resolve_selected`, `resolve_selected_or`, `set_states`, `is_stale`),
    `TreeUnavailableError`, `show_menu`.

### Pre-release 1.0.1 - 2026-10-28

#### Fixed
- Ship the PEP 561 `py.typed` marker, so downstream repos (Materials) can type-check against Foundation in pyright strict mode.

### Pre-release 1.0.0 - 2026-10-28

#### Added
- Python port of C# BANxOpen.Foundation for NX 2412 (CPython 3.11).
- `OperationResult[T]` with a confirmation flow (`confirm`, `needs_confirmation`, `question`).
- ui-kit: `Messenger`, `run_with_confirmation`, `NxMessenger`, `ui_callback`, `launch_dialog`, `BlockReader`.
- Logging through the standard `logging` module: `install_nx_logging`, `install_batch_logging`.
- `FoundationCodes`: `NO_ACTIVE_SESSION`, `NO_WORK_PART`, `SESSION_UNAVAILABLE`, `CANCELLED`.
