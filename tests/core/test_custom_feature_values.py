from __future__ import annotations

import pytest

from banxopen.foundation import CustomAttributeKind, CustomAttributeSpec, CustomFeatureSchema
from banxopen.foundation.core.custom_features import ACCESSORS, run_guarded, value_problems

SCHEMA = CustomFeatureSchema(
    "C",
    (
        CustomAttributeSpec.tag("section"),
        CustomAttributeSpec.string("spec_id"),
        CustomAttributeSpec.expression("height"),
        CustomAttributeSpec.logical("flipped"),
        CustomAttributeSpec.integer("count"),
        CustomAttributeSpec.double("ratio"),
        CustomAttributeSpec.tag_array("curves"),
    ),
)
VALID = {
    "section": object(),
    "spec_id": "B1",
    "height": "Bead_B1_Depth",
    "flipped": False,
    "count": 2,
    "ratio": 0.5,
    "curves": [object(), object()],
}


def test_every_kind_has_nx_accessors():
    assert set(ACCESSORS) == set(CustomAttributeKind)
    for kind, accessors in ACCESSORS.items():
        assert accessors.create.startswith("CreateCustom") and accessors.create.endswith("Attribute"), kind
        assert accessors.by_name.endswith("AttributeByName"), kind


def test_valid_values_have_no_problems():
    assert value_problems(SCHEMA, VALID) == []


def test_an_int_is_a_valid_double():
    assert value_problems(SCHEMA, {**VALID, "ratio": 1}) == []


def test_a_full_write_needs_every_attribute():
    values = {k: v for k, v in VALID.items() if k != "height"}
    assert value_problems(SCHEMA, values) == ["'height' is missing."]


def test_a_partial_write_may_leave_attributes_out():
    assert value_problems(SCHEMA, {"flipped": True}, partial=True) == []


def test_unknown_names_are_reported():
    assert value_problems(SCHEMA, {"depth": "x"}, partial=True) == ["'depth' is not an attribute of C."]


@pytest.mark.parametrize(
    ("name", "value", "expected"),
    [
        ("spec_id", 1, "'spec_id' must be a str (got int)."),
        ("flipped", 0, "'flipped' must be a bool (got int)."),
        ("count", True, "'count' must be an int (got bool)."),
        ("count", 1.0, "'count' must be an int (got float)."),
        ("ratio", False, "'ratio' must be a float (got bool)."),
        ("ratio", "0.5", "'ratio' must be a float (got str)."),
        ("height", "  ", "'height' must be a non-empty formula (got str)."),
        ("height", 3.0, "'height' must be a non-empty formula (got float)."),
        ("section", None, "'section' must be an NX object (got NoneType)."),
    ],
)
def test_wrong_kinds_are_reported(name: str, value: object, expected: str):
    assert value_problems(SCHEMA, {name: value}, partial=True) == [expected]


def test_run_guarded_returns_zero_when_the_body_returns():
    reported: list[Exception] = []
    assert run_guarded(lambda: None, reported.append) == 0
    assert reported == []


def test_run_guarded_reports_and_returns_one_when_the_body_raises():
    reported: list[Exception] = []
    error = RuntimeError("bead failed")

    def body() -> None:
        raise error

    assert run_guarded(body, reported.append) == 1
    assert reported == [error]


def test_a_tag_array_is_a_non_empty_list_of_nx_objects():
    assert value_problems(SCHEMA, {**VALID, "curves": (object(),)}) == []
    expected = "must be a non-empty list of NX objects"
    for bad in ([], [object(), None], object()):
        problems = value_problems(SCHEMA, {**VALID, "curves": bad})
        assert len(problems) == 1 and expected in problems[0], bad


def test_a_tag_array_is_a_mandatory_input_by_default():
    spec = CustomAttributeSpec.tag_array("curves")
    assert spec.kind is CustomAttributeKind.TAG_ARRAY and spec.mandatory_input
    assert ACCESSORS[spec.kind].type_member == "TagVla"
