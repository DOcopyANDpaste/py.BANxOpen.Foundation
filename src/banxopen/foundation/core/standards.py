"""Where every BANxOpen module finds its standards folder (material libraries, sheet metal settings, ...): one
environment variable per module, set for the NX session. Which variable belongs to which module is not hardcoded: it is
read from `standards.json`, deployed with Foundation, so a site can rename the variables without a code change.

    standards.json        {"MATERIAL": "NX_ENV_MATERIAL", "SHEETMETAL": "NX_ENV_SHEETMETAL"}
    NX_ENV_MATERIAL       the MATERIALS folder itself, no subfolder is appended

No fallback: an unset variable or a folder that is not what the module needs is an error naming the variable, so a
tool never quietly reads another copy of the standards. Pure: the environment and the file are passed in, so it is
tested without NX."""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, Final

from banxopen.foundation.text import FoundationText

STANDARDS_FILE: Final = Path(__file__).resolve().parents[1] / "standards.json"
"""The deployed module-to-variable map."""


class StandardsFolderError(RuntimeError):
    """A module's standards folder cannot be found. The message is user-facing (`FoundationText`)."""


def standards_variable(
    module: str, config_path: str | os.PathLike[str] = STANDARDS_FILE, text: FoundationText | None = None
) -> str:
    """The environment variable naming `module`'s standards folder, from `config_path`. Module names match
    case-insensitively. Raises `StandardsFolderError` when the file is missing or invalid, or has no entry for
    `module`."""
    text = text or FoundationText.DEFAULT
    path = Path(config_path)
    try:
        document: Any = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError as ex:
        raise StandardsFolderError(text.standards_file_invalid(str(path), "the file does not exist")) from ex
    except json.JSONDecodeError as ex:
        raise StandardsFolderError(text.standards_file_invalid(str(path), str(ex))) from ex
    if not isinstance(document, dict):
        raise StandardsFolderError(text.standards_file_invalid(str(path), "the top level is not an object"))
    entries: dict[str, Any] = {str(k).upper(): v for k, v in document.items()}  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
    variable = entries.get(module.upper())
    if not isinstance(variable, str) or not variable.strip():
        raise StandardsFolderError(text.standards_module_not_configured(module, str(path)))
    return variable.strip()


def find_standards_folder(
    module: str,
    accept: Callable[[Path], bool],
    expected: str,
    environ: Mapping[str, str] | None = None,
    config_path: str | os.PathLike[str] = STANDARDS_FILE,
    text: FoundationText | None = None,
) -> Path:
    """`module`'s standards folder: the path its variable (`standards_variable`) holds. `accept` decides what makes
    the folder real (a settings file in it, a library file, ...); `expected` words that for the message when it does
    not. Raises `StandardsFolderError` when the variable is not set, or the folder is not accepted."""
    text = text or FoundationText.DEFAULT
    variable = standards_variable(module, config_path, text)
    env = os.environ if environ is None else environ
    value = env.get(variable, "").strip()
    if not value:
        raise StandardsFolderError(text.standards_variable_not_set(module, variable))
    folder = Path(value)
    if not accept(folder):
        raise StandardsFolderError(text.standards_folder_rejected(variable, value, expected))
    return folder
