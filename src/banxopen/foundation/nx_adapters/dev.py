"""Developer loop helpers. No-ops unless BANXOPEN_DEV=1."""

from __future__ import annotations

import importlib
import os
import sys

_KEEP = frozenset({"banxopen.foundation.nx_adapters.custom_feature"})
"""Holds the custom feature callbacks registered for the session. Purging it would forget them, and a core library
loaded again would register every callback a second time."""


def purge_banxopen_modules() -> None:
    """Drop our cached modules so the next import reads fresh source, without restarting NX.

    NX keeps one interpreter for the whole session, so edited `.py` files are otherwise never re-read. Only
    `banxopen.*` is purged; NXOpen extension modules must never be reloaded. Custom feature callbacks already
    registered keep running the code they were registered with until NX restarts.
    """
    if os.environ.get("BANXOPEN_DEV") != "1":
        return
    for name in [m for m in sys.modules if (m == "banxopen" or m.startswith("banxopen.")) and m not in _KEEP]:
        del sys.modules[name]
    importlib.invalidate_caches()
