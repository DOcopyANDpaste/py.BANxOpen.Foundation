"""Where every BANxOpen module finds its standards folder (material libraries, sheet metal settings, ...): one root
variable for the NX session, and one folder per module under it. Neither the variable nor the folder names are
hardcoded: they are read from `standards.json`, deployed with Foundation, so a site renames them without a code change.

    standards.json        {"variable": "STANDARDS_DIR", "folders": {"MATERIAL": "MATERIAL", "SHEETMETAL": "SHEETMETAL"}}
    %STANDARDS_DIR%\\MATERIAL\\     the material module's folder

The variable is set for the NX session only, so it is read through NX
(`banxopen.foundation.nx.nx_environment_variable`), not `os.environ`. The reader is passed in: this module stays
pure and is tested without NX.

No fallback: an unset variable, a module missing from the file, or a folder that is not what the module needs is an
error naming the variable and the folder, so a tool never quietly reads another copy of the standards."""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from banxopen.foundation.text import FoundationText

STANDARDS_FILE: Final = Path(__file__).resolve().parents[1] / "standards.json"
"""The deployed standards settings: the root variable and each module's folder."""

_VARIABLE_KEY: Final = "VARIABLE"
_FOLDERS_KEY: Final = "FOLDERS"

VariableReader = Callable[[str], str | None]
"""Reads one environment variable: its value, or None when it is not set."""


class StandardsFolderError(RuntimeError):
    """A module's standards folder cannot be found. The message is user-facing (`FoundationText`)."""


@dataclass(frozen=True, slots=True)
class StandardsSettings:
    """`standards.json`: the variable holding the standards root, and each module's folder name under it (keyed by
    upper-cased module name)."""

    variable: str
    folders: Mapping[str, str]

    def folder_of(self, module: str, source: str = "standards.json", text: FoundationText | None = None) -> str:
        """`module`'s folder name (case-insensitive). Raises `StandardsFolderError` when it has none."""
        folder = self.folders.get(module.upper())
        if folder is None:
            raise StandardsFolderError((text or FoundationText.DEFAULT).standards_module_not_configured(module, source))
        return folder


def read_standards_settings(
    config_path: str | os.PathLike[str] = STANDARDS_FILE, text: FoundationText | None = None
) -> StandardsSettings:
    """Reads `config_path`. Keys match case-insensitively. Raises `StandardsFolderError` when the file is missing, is
    not JSON, or has no usable `variable` or `folders`."""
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
    entries: dict[str, Any] = {str(k).upper(): v for k, v in document.items()}  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]

    variable = entries.get(_VARIABLE_KEY)
    if not isinstance(variable, str) or not variable.strip():
        raise invalid('"variable" must name the environment variable holding the standards root')
    folders = entries.get(_FOLDERS_KEY)
    if not isinstance(folders, dict):
        raise invalid('"folders" must map each module to its folder name')
    names: dict[str, str] = {}
    for module, folder in folders.items():  # pyright: ignore[reportUnknownVariableType]
        if not isinstance(folder, str) or not folder.strip():
            raise invalid(f'the folder of "{module}" must be a folder name')
        names[str(module).upper()] = folder.strip()  # pyright: ignore[reportUnknownArgumentType]
    return StandardsSettings(variable.strip(), names)


def find_standards_folder(
    module: str,
    accept: Callable[[Path], bool],
    expected: str,
    read_variable: VariableReader,
    config_path: str | os.PathLike[str] = STANDARDS_FILE,
    text: FoundationText | None = None,
) -> Path:
    """`module`'s standards folder: `<root variable>\\<module's folder>`, as `config_path` names them. `read_variable`
    reads the root variable (NX's environment in a tool; a dict's `get` in a test). `accept` decides what makes the
    folder real (a settings file in it, a library file, ...); `expected` words that for the message when it does not.
    Raises `StandardsFolderError` when the file is unusable, the variable is not set, or the folder is not accepted."""
    text = text or FoundationText.DEFAULT
    settings = read_standards_settings(config_path, text)
    folder_name = settings.folder_of(module, str(config_path), text)
    root = (read_variable(settings.variable) or "").strip()
    if not root:
        raise StandardsFolderError(text.standards_variable_not_set(settings.variable))
    folder = Path(root) / folder_name
    if not accept(folder):
        raise StandardsFolderError(text.standards_folder_rejected(settings.variable, root, str(folder), expected))
    return folder
