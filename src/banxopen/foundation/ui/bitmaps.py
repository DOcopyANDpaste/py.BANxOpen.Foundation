"""What a Label's `Bitmap` may be given. Pure: no NX import, so it is tested without NX."""

from __future__ import annotations

import logging
from pathlib import Path

_log = logging.getLogger(__name__)


def existing_bitmap(path: str | None) -> str:
    """`path` when it names an existing file, else `""` (no bitmap).

    NX reports a bitmap path it cannot find with its own "unable to load bitmap" message box, not with an exception, so
    a caller's try/except never sees it: a missing file has to be kept from NX instead. It is logged as a warning,
    naming the path, so a missing image is fixed rather than hidden."""
    if path is None or not path.strip():
        return ""
    if not Path(path).is_file():
        _log.warning("Bitmap '%s' does not exist; the label is shown without it.", path)
        return ""
    return path
