from __future__ import annotations

import pytest

from banxopen.foundation import CustomAttributeKind, CustomAttributeSpec, CustomFeatureSchema


def schema() -> CustomFeatureSchema:
    return CustomFeatureSchema(
        "BANxOpen.CustomFeature.Test",
        (
            CustomAttributeSpec.tag("section"),
            CustomAttributeSpec.string("spec_id"),
            CustomAttributeSpec.expression("height"),
            CustomAttributeSpec.logical("flipped"),
        ),
    )


def test_factories_set_kind_and_defaults():
    assert CustomAttributeSpec.tag("s") == CustomAttributeSpec("s", CustomAttributeKind.TAG, mandatory_input=True)
    assert CustomAttributeSpec.expression("h").unit == "Length"
    assert CustomAttributeSpec.expression("n", unit=None).unit is None
    assert not CustomAttributeSpec.string("x").mandatory_input
    assert CustomAttributeSpec.integer("i").kind is CustomAttributeKind.INTEGER
    assert CustomAttributeSpec.double("d").kind is CustomAttributeKind.DOUBLE


def test_attribute_needs_a_name():
    with pytest.raises(ValueError, match="needs a name"):
        CustomAttributeSpec.string("  ")


def test_only_an_expression_has_a_unit():
    with pytest.raises(ValueError, match="only an expression has a unit"):
        CustomAttributeSpec("x", CustomAttributeKind.DOUBLE, unit="Length")


@pytest.mark.parametrize("name", ["", "Has Space", "Tab\tName"])
def test_class_name_without_white_space(name: str):
    with pytest.raises(ValueError, match="without white space"):
        CustomFeatureSchema(name, ())


def test_duplicate_attribute_names_are_refused():
    with pytest.raises(ValueError, match="'C' declares a more than once"):
        CustomFeatureSchema("C", (CustomAttributeSpec.string("a"), CustomAttributeSpec.logical("a")))


def test_names_and_lookup():
    s = schema()
    assert s.names == ("section", "spec_id", "height", "flipped")
    assert s.attribute("height").kind is CustomAttributeKind.EXPRESSION
    with pytest.raises(KeyError, match="has no attribute 'depth'"):
        s.attribute("depth")
