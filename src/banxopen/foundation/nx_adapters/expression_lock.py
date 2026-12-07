"""Expressions a tool owns: found by name, locked against hand edits and unlocked only for the tool's own edit."""

# pyright: reportAttributeAccessIssue=false, reportArgumentType=false, reportReturnType=false
# pyright: reportCallIssue=false, reportGeneralTypeIssues=false

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import NXOpen


@contextmanager
def expression_unlocked(expression: NXOpen.Expression) -> Iterator[NXOpen.Expression]:
    """Unlock (`IsNoEdit`, the Expressions dialog's lock) for the block, then restore the previous state: an
    expression someone deliberately left unlocked stays unlocked.

        with expression_unlocked(expression):
            expressions.EditExpressionWithUnits(...)
    """
    was_locked = expression.IsNoEdit
    if was_locked:
        expression.IsNoEdit = False
    try:
        yield expression
    finally:
        if was_locked:
            expression.IsNoEdit = True


def lock_expression(expression: NXOpen.Expression) -> None:
    """Lock `expression` against hand edits."""
    expression.IsNoEdit = True


def find_expression(part: NXOpen.Part, name: str) -> NXOpen.Expression | None:
    """The part's expression named `name`, or None. By name rather than FindObject-and-catch: that catch would also
    swallow an unrelated failure."""
    return next((e for e in part.Expressions if e.Name == name), None)
