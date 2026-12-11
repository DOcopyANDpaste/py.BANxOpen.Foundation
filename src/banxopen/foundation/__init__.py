"""BANxOpen Foundation: pure public API. Safe to import without NX.

NX operations are in `banxopen.foundation.nx`; the Block UI kit is in `banxopen.foundation.ui`.
"""

from __future__ import annotations

from banxopen.foundation.codes import FoundationCodes
from banxopen.foundation.core.gate_rule import GateRule
from banxopen.foundation.core.requirement_diff import RequirementDiff
from banxopen.foundation.core.requirement_store import PartRequirementStore
from banxopen.foundation.core.standards import (
    STANDARDS_FILE,
    StandardsFolderError,
    find_standards_folder,
    standards_variable,
)
from banxopen.foundation.model.bodies import BodyInfo, BodyKind
from banxopen.foundation.model.ids import BodyId
from banxopen.foundation.model.requirements import (
    EqualsValueRule,
    RequirementRead,
    RequirementRule,
    RequirementSeverity,
    RequirementSpec,
    RequirementStatus,
    RequirementValueType,
    SetOfValuesRule,
    StoredRequirement,
)
from banxopen.foundation.model.results import OperationResult
from banxopen.foundation.model.rules import RuleDecision, RuleOutcome
from banxopen.foundation.text import FoundationText

__version__ = "1.0.0"

__all__ = [
    "STANDARDS_FILE",
    "BodyId",
    "BodyInfo",
    "BodyKind",
    "EqualsValueRule",
    "FoundationCodes",
    "FoundationText",
    "GateRule",
    "OperationResult",
    "PartRequirementStore",
    "RequirementDiff",
    "RequirementRead",
    "RequirementRule",
    "RequirementSeverity",
    "RequirementSpec",
    "RequirementStatus",
    "RequirementValueType",
    "RuleDecision",
    "RuleOutcome",
    "SetOfValuesRule",
    "StandardsFolderError",
    "StoredRequirement",
    "__version__",
    "find_standards_folder",
    "standards_variable",
]
