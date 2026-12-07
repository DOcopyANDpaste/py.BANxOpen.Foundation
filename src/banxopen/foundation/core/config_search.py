"""Where every BANxOpen tool looks for its configuration: NX's own precedence, the user directory first, then the group
directory, then the site directory. One place, so the material libraries, the sheet metal standards and any later tool
find their files the same way. Pure: the environment is passed in, so it is tested without NX."""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

CONFIG_SEARCH_VARIABLES: Final = ("UGII_USER_DIR", "UGII_GROUP_DIR", "UGII_SITE_DIR")
"""In the order they are searched."""


@dataclass(frozen=True, slots=True)
class ConfigSearch:
    """The outcome of `find_config_root`: the folder found (None when none qualified) and every place tried, in order,
    for a message that says where it looked."""

    root: Path | None
    attempted: tuple[str, ...]


def find_config_root(
    folder: str, accept: Callable[[Path], bool], environ: Mapping[str, str] | None = None
) -> ConfigSearch:
    """The first `<directory>/<folder>` that `accept` takes, for each directory named by `CONFIG_SEARCH_VARIABLES` in
    turn. `accept` decides what makes the folder real (a settings file in it, a library file, ...). A variable that
    is not set is noted as such in `attempted`."""
    env = os.environ if environ is None else environ
    attempted: list[str] = []
    for variable in CONFIG_SEARCH_VARIABLES:
        directory = env.get(variable, "").strip()
        if not directory:
            attempted.append(f"{variable} (not set)")
            continue
        candidate = Path(directory) / folder
        attempted.append(str(candidate))
        if accept(candidate):
            return ConfigSearch(candidate, tuple(attempted))
    return ConfigSearch(None, tuple(attempted))
