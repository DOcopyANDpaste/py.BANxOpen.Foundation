"""The port a domain uses to read and write its requirements in the work part."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from banxopen.foundation.model.requirements import RequirementRead, RequirementSpec
from banxopen.foundation.model.results import OperationResult


class PartRequirementStore(Protocol):
    """Reads and writes the requirements a domain holds in the work part.

    The NX implementation (`banxopen.foundation.nx.create_requirement_store`) writes native NX Requirements and
    Requirement Checks, so NX itself re-evaluates them on every change, including changes made with no BANxOpen tool
    loaded. A domain only ever sees and touches its own requirements (`RequirementSpec.domain`).
    """

    def read(self, domain: str) -> RequirementRead:
        """Everything `domain` holds in the part, with NX's last verdict on each."""
        ...

    def refresh(self, domain: str, current: Sequence[RequirementSpec]) -> OperationResult[None]:
        """Makes the part hold exactly `current` for `domain`, writing only what differs: a changed requirement is
        edited in place, one no longer wanted is reused for a new one where it can be, and only what nothing reuses is
        deleted, its check with it. Each one ends under the name its spec gives (`requirement_name`), and every check
        written or kept is evaluated.

        A failure part-way leaves the part half-written: a caller that needs all or nothing holds an `UndoScope`.
        Never refresh from a failed read: an empty list deletes everything the domain owns.
        """
        ...
