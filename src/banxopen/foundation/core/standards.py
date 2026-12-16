"""Where every BANxOpen module finds its two folders: its config files (settings) and its standard files (material
libraries, the sheet metal standards file, ...). Each location is one root variable, set for the NX session, with a
folder per module under it. Neither the variables nor the folder names are hardcoded: they are read from
`standards.json`, deployed with Foundation, so a site renames them without a code change.

    standards.json
      "settings":  {"variable": "UGII_SITE_DIR", "folder": "Settings", "folders": {"MATERIAL": "MATERIAL", ...}}
      "standards": {"variable": "STANDARDS_DIR", "folders": {"MATERIAL": "MATERIAL", ...}}

    %UGII_SITE_DIR%\\Settings\\MATERIAL\\     the material module's config files (find_settings_folder)
    %STANDARDS_DIR%\\MATERIAL\\               the material module's standard files (find_standards_folder)

A module's folder name may differ between the two sections. The variables are set for the NX session only, so they
are read through NX (`banxopen.foundation.nx.nx_environment_variable`), not `os.environ`. The reader is passed in:
this module stays pure and is tested without NX.

No fallback: an unset variable, a module missing from the file, or a folder that is not what the module needs is an
error naming the variable and the folder, so a tool never quietly reads another copy."""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from banxopen.foundation.text import FoundationText

STANDARDS_FILE: Final = Path(__file__).resolve().parents[1] / "standards.json"
"""The deployed locations: the settings and standards variables and each module's folders."""

SETTINGS_SECTION: Final = "settings"
STANDARDS_SECTION: Final = "standards"

VariableReader = Callable[[str], str | None]
"""Reads one environment variable: its value, or None when it is not set."""


class StandardsFolderError(RuntimeError):
    """A module's settings or standards folder cannot be found. The message is user-facing (`FoundationText`)."""


@dataclass(frozen=True, slots=True)
class FolderLocation:
    """One section of `standards.json`: `<variable>\\<subfolder>\\<module's folder>`. `subfolder` is "" when the
    module folders sit directly under the variable. `folders` is keyed by upper-cased module name."""

    section: str
    variable: str
    subfolder: str
    folders: Mapping[str, str]

    def folder_of(self, module: str, source: str = "standards.json", text: FoundationText | None = None) -> str:
        """`module`'s folder name in this section (case-insensitive). Raises `StandardsFolderError` when it has
        none."""
        folder = self.folders.get(module.upper())
        if folder is None:
            text = text or FoundationText.DEFAULT
            raise StandardsFolderError(text.standards_module_not_configured(module, self.section, source))
        return folder

    def path_under(self, root: str | os.PathLike[str], module: str, source: str = "standards.json") -> Path:
        base = Path(root) / self.subfolder if self.subfolder else Path(root)
        return base / self.folder_of(module, source)


@dataclass(frozen=True, slots=True)
class StandardsSettings:
    """`standards.json`: where config files live (`settings`) and where standard files live (`standards`)."""

    settings: FolderLocation
    standards: FolderLocation


def read_standards_settings(
    config_path: str | os.PathLike[str] = STANDARDS_FILE, text: FoundationText | None = None
) -> StandardsSettings:
    """Reads `config_path`. Keys match case-insensitively. Raises `StandardsFolderError` when the file is missing, is
    not JSON, or either section is missing or malformed."""
    text = text or FoundationText.DEFAULT
    path = Path(config_path)

    def invalid(detail: str) -> StandardsFolderError:
        return StandardsFolderError(text.standards_file_invalid(str(path), detail))

    try:
        document: Any = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError as ex:
        raise invalid("the file does not exist") from ex
    except json.JSONDecodeError as ex:
        raise invalid(str(ex)) from ex
    if not isinstance(document, dict):
        raise invalid("the top level is not an object")
    entries = _upper_keys(document)  # pyright: ignore[reportUnknownArgumentType]
    return StandardsSettings(
        _location(entries, SETTINGS_SECTION, invalid, with_subfolder=True),
        _location(entries, STANDARDS_SECTION, invalid, with_subfolder=False),
    )


def find_settings_folder(
    module: str,
    accept: Callable[[Path], bool],
    expected: str,
    read_variable: VariableReader,
    config_path: str | os.PathLike[str] = STANDARDS_FILE,
    text: FoundationText | None = None,
) -> Path:
    """`module`'s config files folder: `<settings variable>\\<settings folder>\\<module's settings folder>`
    (`%UGII_SITE_DIR%\\Settings\\MATERIAL` as deployed). See `find_standards_folder` for the rest."""
    text = text or FoundationText.DEFAULT
    location = read_standards_settings(config_path, text).settings
    return _find(location, module, accept, expected, read_variable, str(config_path), text)


def find_standards_folder(
    module: str,
    accept: Callable[[Path], bool],
    expected: str,
    read_variable: VariableReader,
    config_path: str | os.PathLike[str] = STANDARDS_FILE,
    text: FoundationText | None = None,
) -> Path:
    """`module`'s standard files folder: `<standards variable>\\<module's standards folder>`
    (`%STANDARDS_DIR%\\MATERIAL` as deployed). `read_variable` reads the variable: NX's environment in a tool, a
    dict's `get` in a test. `accept` decides what makes the folder real (a settings file in it, a library file, ...);
    `expected` words that for the message when it does not. Raises `StandardsFolderError` when the file is unusable,
    the module has no folder, the variable is not set, or the folder is not accepted."""
    text = text or FoundationText.DEFAULT
    location = read_standards_settings(config_path, text).standards
    return _find(location, module, accept, expected, read_variable, str(config_path), text)


def _find(
    location: FolderLocation,
    module: str,
    accept: Callable[[Path], bool],
    expected: str,
    read_variable: VariableReader,
    source: str,
    text: FoundationText,
) -> Path:
    location.folder_of(module, source, text)  # a module with no folder is reported before the variable is read
    root = (read_variable(location.variable) or "").strip()
    if not root:
        raise StandardsFolderError(text.standards_variable_not_set(location.variable))
    folder = location.path_under(root, module, source)
    if not accept(folder):
        raise StandardsFolderError(text.standards_folder_rejected(location.variable, root, str(folder), expected))
    return folder


def _upper_keys(document: Mapping[Any, Any]) -> dict[str, Any]:
    return {str(key).upper(): value for key, value in document.items()}


def _location(
    entries: Mapping[str, Any],
    section: str,
    invalid: Callable[[str], StandardsFolderError],
    *,
    with_subfolder: bool,
) -> FolderLocation:
    raw = entries.get(section.upper())
    if not isinstance(raw, dict):
        raise invalid(f'"{section}" must be an object with "variable" and "folders"')
    body = _upper_keys(raw)  # pyright: ignore[reportUnknownArgumentType]

    variable = body.get("VARIABLE")
    if not isinstance(variable, str) or not variable.strip():
        raise invalid(f'"{section}.variable" must name the environment variable holding its root')
    subfolder = ""
    if with_subfolder:
        folder = body.get("FOLDER")
        if not isinstance(folder, str) or not folder.strip():
            raise invalid(f'"{section}.folder" must name the folder under {variable.strip()}')
        subfolder = folder.strip()
    folders = body.get("FOLDERS")
    if not isinstance(folders, dict):
        raise invalid(f'"{section}.folders" must map each module to its folder name')
    names: dict[str, str] = {}
    for module, name in _upper_keys(folders).items():  # pyright: ignore[reportUnknownArgumentType]
        if not isinstance(name, str) or not name.strip():
            raise invalid(f'the {section} folder of "{module}" must be a folder name')
        names[module] = name.strip()
    return FolderLocation(section, variable.strip(), subfolder, names)
