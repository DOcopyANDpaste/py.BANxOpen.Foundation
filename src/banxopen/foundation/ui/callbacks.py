"""The outermost UI boundary: dialog callbacks and launches never let an error crash NX."""

# pyright: reportAttributeAccessIssue=false, reportArgumentType=false, reportReturnType=false
# pyright: reportCallIssue=false, reportGeneralTypeIssues=false

from __future__ import annotations

import functools
import logging
import traceback
from collections.abc import Callable
from typing import Any, ParamSpec, Protocol

import NXOpen
import NXOpen.BlockStyler

from banxopen.foundation.nx_adapters.dialog_text import NxDialogText
from banxopen.foundation.ui.nx_messenger import NxMessenger

P = ParamSpec("P")
_log = logging.getLogger(__name__)


class LaunchableDialog(Protocol):
    theDialog: Any  # noqa: N815  (Styler-generated name: the NXOpen.BlockStyler.BlockDialog)

    def Launch(self) -> Any: ...  # noqa: N802  (Styler-generated name)
    def Dispose(self) -> None: ...  # noqa: N802


def ui_callback(what: str) -> Callable[[Callable[P, int]], Callable[P, int]]:
    """Decorator for a dialog callback: an unexpected error is logged, its traceback written to the Listing Window,
    and the user shown `NxDialogText.handler_failed`. The callback then returns 1 (the dialog stays open)."""

    def decorate(fn: Callable[P, int]) -> Callable[P, int]:
        @functools.wraps(fn)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> int:
            try:
                return fn(*args, **kwargs)
            except Exception as ex:  # noqa: BLE001  (boundary: last line of defence for UI callbacks)
                _report(what, ex)
                return 1

        return wrapper

    return decorate


def guarded_handler(what: str, handler: Callable[..., Any], fallback: Any = None) -> Callable[..., Any]:
    """A Block UI handler (tree, list) that reports an error as `ui_callback` does and returns `fallback`."""

    def run(*args: Any) -> Any:
        try:
            return handler(*args)
        except Exception as ex:  # noqa: BLE001  (boundary)
            _report(what, ex)
            return fallback

    return run


def launch_dialog(dialog_factory: Callable[[], LaunchableDialog], tool: str, *, edit: bool | None = None) -> None:
    """Create, launch and always dispose a Styler-generated dialog. A failure to start is shown as
    `NxDialogText.could_not_start(tool, ...)`.

    `edit` launches a custom feature's UI library in `DialogMode.Edit` (True) or `Create` (False), as the Siemens
    custom feature samples do; None is a plain `Launch()`."""
    dialog: LaunchableDialog | None = None
    try:
        dialog = dialog_factory()
        if edit is None:
            dialog.Launch()
        else:
            modes = NXOpen.BlockStyler.BlockDialog.DialogMode
            dialog.theDialog.LaunchInDialogMode(modes.Edit if edit else modes.Create)
    except Exception as ex:  # noqa: BLE001  (boundary)
        _log.exception("%s could not start", tool)
        NxMessenger().show_error(NxDialogText.DEFAULT.could_not_start(tool, str(ex)))
    finally:
        if dialog is not None:
            dialog.Dispose()


def _report(what: str, ex: Exception) -> None:
    _log.exception("An error occurred handling '%s'", what)
    try:
        lw = NXOpen.Session.GetSession().ListingWindow
        if not lw.IsOpen:
            lw.Open()
        lw.WriteLine("".join(traceback.format_exception(ex)))
    except NXOpen.NXException:
        _log.warning("The traceback could not be written to the Listing Window.")
    NxMessenger().show_error(NxDialogText.DEFAULT.handler_failed(what, str(ex)))
