"""Standardised undo-mark wrapper: rollback is automatic unless `commit()` is reached."""

# pyright: reportAttributeAccessIssue=false, reportArgumentType=false, reportReturnType=false
# pyright: reportCallIssue=false, reportGeneralTypeIssues=false

from __future__ import annotations

import logging
from types import TracebackType

import NXOpen

from banxopen.foundation.nx_adapters.errors import nx_error_detail

_log = logging.getLogger(__name__)


class UndoScope:
    """Use with `with`: any exception or early exit before `commit()` rolls the part back to the mark.

    `UndoToMark`'s second parameter is the mark name and must be the same name passed to `SetUndoMark`, so it is kept.

        with UndoScope(ctx.session, "Apply Material Assignment") as undo:
            ...
            undo.commit()
    """

    def __init__(self, session: NXOpen.Session, name: str) -> None:
        self._session = session
        self._name = name
        self._mark: int | None = None
        self._committed = False

    def __enter__(self) -> UndoScope:
        self._mark = self._session.SetUndoMark(NXOpen.Session.MarkVisibility.Visible, self._name)
        return self

    def commit(self) -> None:
        self._committed = True

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> bool:
        if not self._committed and self._mark is not None:
            try:
                self._session.UndoToMark(self._mark, self._name)
            except NXOpen.NXException as ex:
                _log.error("Undo to mark '%s' failed: %s", self._name, nx_error_detail(ex))
        return False  # never swallow the exception


def trace_undo_marks(session: NXOpen.Session, when: str) -> None:
    """TRACE (temporary): every undo mark NX holds, oldest first, as `id visibility 'name'`. For finding which step of a
    dialog's Apply deletes the marks the dialog framework set. A trace must never fail the operation it watches."""
    try:
        marks: list[tuple[int, str]] = []
        empty = 0
        for visibility in (NXOpen.Session.MarkVisibility.Visible, NXOpen.Session.MarkVisibility.Invisible):
            for m in session.GetAllUndoMarks(visibility) or []:
                if m is None:  # NX 2606 lists None entries after a requirement write cleared the undo list
                    empty += 1
                else:
                    marks.append((m.Id, str(visibility).rsplit(".", 1)[-1]))
        lines = [f"  ({empty} empty entries)"] if empty else []
        for mark_id, visibility in sorted(marks):
            try:
                name = session.GetUndoMarkName(mark_id)
            except NXOpen.NXException as ex:
                name = f"<name unreadable: {nx_error_detail(ex)}>"
            lines.append(f"  {mark_id} {visibility} '{name}'")
        _log.debug("TRACE undo marks %s: %d\n%s", when, len(marks), "\n".join(lines))
    except Exception as ex:  # noqa: BLE001 - a trace must never fail
        _log.debug("TRACE undo marks %s: could not be listed: %s", when, ex)
