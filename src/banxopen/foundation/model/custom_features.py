"""What a custom feature stores: its class and the attributes on its feature data. Pure; the NX side is
`banxopen.foundation.nx` (`register_custom_feature_class`, `create_custom_feature_data`, ...)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class CustomAttributeKind(StrEnum):
    """The custom attribute types a schema can declare (NX's `CustomAttribute.Type`, scalar members only)."""

    STRING = "string"
    LOGICAL = "logical"
    INTEGER = "integer"
    DOUBLE = "double"
    EXPRESSION = "expression"
    """An expression the custom feature owns. Written as a formula (str); read back as the `NXOpen.Expression`."""
    TAG = "tag"
    """Any NX object, e.g. a Section. Read and written as the object."""
    TAG_ARRAY = "tag_array"
    """A list of NX objects, e.g. a feature's input curves (as Siemens' TelescopeMirror stores them). Read and written
    as a list. Prefer it to a Section built in code: such a Section cannot be re-evaluated once NX has rolled the model
    back ("Missing section string")."""


@dataclass(frozen=True, slots=True)
class CustomAttributeSpec:
    """One attribute. `mandatory_input` is NX's `MandatoryInput` property (the feature cannot update without it), as
    the Siemens samples put on the selected inputs. `unit` is the base unit an EXPRESSION is created in
    (`UnitCollection.GetBase`), or None for a unitless one."""

    name: str
    kind: CustomAttributeKind
    mandatory_input: bool = False
    unit: str | None = None

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("A custom attribute needs a name.")
        if self.unit is not None and self.kind is not CustomAttributeKind.EXPRESSION:
            raise ValueError(f"Custom attribute '{self.name}': only an expression has a unit.")

    @staticmethod
    def string(name: str) -> CustomAttributeSpec:
        return CustomAttributeSpec(name, CustomAttributeKind.STRING)

    @staticmethod
    def logical(name: str) -> CustomAttributeSpec:
        return CustomAttributeSpec(name, CustomAttributeKind.LOGICAL)

    @staticmethod
    def integer(name: str) -> CustomAttributeSpec:
        return CustomAttributeSpec(name, CustomAttributeKind.INTEGER)

    @staticmethod
    def double(name: str) -> CustomAttributeSpec:
        return CustomAttributeSpec(name, CustomAttributeKind.DOUBLE)

    @staticmethod
    def expression(name: str, unit: str | None = "Length") -> CustomAttributeSpec:
        return CustomAttributeSpec(name, CustomAttributeKind.EXPRESSION, unit=unit)

    @staticmethod
    def tag(name: str, *, mandatory_input: bool = True) -> CustomAttributeSpec:
        return CustomAttributeSpec(name, CustomAttributeKind.TAG, mandatory_input=mandatory_input)

    @staticmethod
    def tag_array(name: str, *, mandatory_input: bool = True) -> CustomAttributeSpec:
        return CustomAttributeSpec(name, CustomAttributeKind.TAG_ARRAY, mandatory_input=mandatory_input)


@dataclass(frozen=True, slots=True)
class CustomFeatureSchema:
    """A custom feature class and its attributes. `class_name` is `FeatureClass` in CustomFeatureConfiguration.xml,
    which NX's schema says cannot contain white space."""

    class_name: str
    attributes: tuple[CustomAttributeSpec, ...]

    def __post_init__(self) -> None:
        if not self.class_name or any(c.isspace() for c in self.class_name):
            raise ValueError(f"Custom feature class name '{self.class_name}' must be non-empty, without white space.")
        names = [a.name for a in self.attributes]
        duplicates = sorted({n for n in names if names.count(n) > 1})
        if duplicates:
            raise ValueError(f"Custom feature '{self.class_name}' declares {', '.join(duplicates)} more than once.")

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(a.name for a in self.attributes)

    def attribute(self, name: str) -> CustomAttributeSpec:
        for spec in self.attributes:
            if spec.name == name:
                return spec
        raise KeyError(f"Custom feature '{self.class_name}' has no attribute '{name}'.")


class CustomFeatureError(Exception):
    """An expected failure inside a custom feature callback (e.g. an internal feature failed to update). Raise it
    from a callback registered with `register_custom_feature_class`: the message is logged and put on the feature
    with `LogDiagnostic`, and the callback reports failure to NX. Any other exception is reported the same way, with
    its traceback."""
