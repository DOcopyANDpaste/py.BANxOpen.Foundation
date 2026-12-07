"""The NX-free part of custom features: which NX calls serve each attribute kind, checking values against a schema,
and the guard every custom feature callback runs in."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from banxopen.foundation.model.custom_features import CustomAttributeKind, CustomFeatureSchema


@dataclass(frozen=True, slots=True)
class AttributeAccessors:
    """For one kind: the `CustomAttributeCollection` factory, the `CustomFeatureData` getter and the
    `CustomAttribute.Type` member."""

    create: str
    by_name: str
    type_member: str


ACCESSORS: Mapping[CustomAttributeKind, AttributeAccessors] = {
    CustomAttributeKind.STRING: AttributeAccessors(
        "CreateCustomStringAttribute", "CustomStringAttributeByName", "String"
    ),
    CustomAttributeKind.LOGICAL: AttributeAccessors(
        "CreateCustomLogicalAttribute", "CustomLogicalAttributeByName", "Bool"
    ),
    CustomAttributeKind.INTEGER: AttributeAccessors(
        "CreateCustomIntegerAttribute", "CustomIntegerAttributeByName", "Integer"
    ),
    CustomAttributeKind.DOUBLE: AttributeAccessors(
        "CreateCustomDoubleAttribute", "CustomDoubleAttributeByName", "Double"
    ),
    CustomAttributeKind.EXPRESSION: AttributeAccessors(
        "CreateCustomExpressionAttribute", "CustomExpressionAttributeByName", "Expression"
    ),
    CustomAttributeKind.TAG: AttributeAccessors("CreateCustomTagAttribute", "CustomTagAttributeByName", "Tag"),
    CustomAttributeKind.TAG_ARRAY: AttributeAccessors(
        "CreateCustomTagArrayAttribute", "CustomTagArrayAttributeByName", "TagVla"
    ),
}


def value_problems(schema: CustomFeatureSchema, values: Mapping[str, object], *, partial: bool = False) -> list[str]:
    """Why `values` cannot be written to a feature of `schema`, or an empty list. A full write (create) needs every
    attribute; a partial write (edit in place) may leave some out. An EXPRESSION is written as a non-empty formula."""
    problems = [f"'{name}' is not an attribute of {schema.class_name}." for name in values if name not in schema.names]
    for spec in schema.attributes:
        if spec.name not in values:
            if not partial:
                problems.append(f"'{spec.name}' is missing.")
            continue
        value = values[spec.name]
        problem = _kind_problem(spec.kind, value)
        if problem is not None:
            problems.append(f"'{spec.name}' {problem} (got {type(value).__name__}).")
    return problems


def _kind_problem(kind: CustomAttributeKind, value: object) -> str | None:
    match kind:
        case CustomAttributeKind.STRING:
            return None if isinstance(value, str) else "must be a str"
        case CustomAttributeKind.LOGICAL:
            return None if isinstance(value, bool) else "must be a bool"
        case CustomAttributeKind.INTEGER:
            return None if isinstance(value, int) and not isinstance(value, bool) else "must be an int"
        case CustomAttributeKind.DOUBLE:
            ok = isinstance(value, int | float) and not isinstance(value, bool)
            return None if ok else "must be a float"
        case CustomAttributeKind.EXPRESSION:
            return None if isinstance(value, str) and value.strip() else "must be a non-empty formula"
        case CustomAttributeKind.TAG:
            return None if value is not None else "must be an NX object"
        case CustomAttributeKind.TAG_ARRAY:
            ok = isinstance(value, list | tuple) and len(value) > 0 and all(v is not None for v in value)  # pyright: ignore[reportUnknownArgumentType, reportUnknownVariableType]
            return None if ok else "must be a non-empty list of NX objects"


def run_guarded(body: Callable[[], None], on_error: Callable[[Exception], None]) -> int:
    """Runs one custom feature callback: 0 when `body` returns, 1 when it raises, after `on_error` has reported the
    exception. Nothing escapes into NX's update. `on_error` must not raise."""
    try:
        body()
    except Exception as ex:  # noqa: BLE001  (boundary: an exception must not escape into NX's model update)
        on_error(ex)
        return 1
    return 0
