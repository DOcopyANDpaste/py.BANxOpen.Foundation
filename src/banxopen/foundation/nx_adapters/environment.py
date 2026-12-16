"""NX session environment variables, read through NX rather than `os.environ`: a variable set for the NX session only
(STANDARDS_DIR, UGII_SITE_DIR) may not be in the Python process's environment.

Not verified in NX 2606 yet; each point is traced at info level with "[verify]" so the syslog answers it:
  1. `Session.GetEnvironmentVariableValue` is an instance method (the stub declares it without `self`).
  2. What it does for a variable that is not set: returns "" (assumed), or raises NXException.
  3. Whether NX sees variables that Python's `os.environ` does not (the reason this exists).
  4. That NX returns UGII_SITE_DIR whether it comes from the launch .bat or from NX's own ugii_env.
Once verified, drop the traces that are no longer needed.
"""

# pyright: reportAttributeAccessIssue=false, reportCallIssue=false

from __future__ import annotations

import logging
import os
from typing import TYPE_CHECKING, Final

from banxopen.foundation.nx_adapters.errors import nx_error_detail

if TYPE_CHECKING:
    import NXOpen

_log = logging.getLogger(__name__)

VERIFY: Final = "[verify]"
"""Marks a trace line that checks an assumption about NX; search the syslog for it."""


def nx_environment_variable(name: str, session: NXOpen.Session | None = None) -> str | None:
    """The value of NX environment variable `name`, or None when it is not set (empty). An NXException is treated as
    not set, logged as a warning with NX's message, so the caller's "not set" error follows rather than a crash."""
    import NXOpen

    nx_session = session if session is not None else NXOpen.Session.GetSession()
    try:
        value = nx_session.GetEnvironmentVariableValue(name)
    except NXOpen.NXException as ex:
        _log.warning(
            "%s GetEnvironmentVariableValue(%r) raised (assumed to mean not set): %s", VERIFY, name, nx_error_detail(ex)
        )
        return None
    _log.info(
        "%s GetEnvironmentVariableValue(%r) returned %r (type %s); os.environ has %r",
        VERIFY,
        name,
        value,
        type(value).__name__,
        os.environ.get(name),
    )
    text = "" if value is None else str(value).strip()
    return text or None
