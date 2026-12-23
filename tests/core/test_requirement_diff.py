from __future__ import annotations

from dataclasses import replace

from banxopen.foundation import (
    EqualsValueRule,
    RequirementDiff,
    RequirementStatus,
    SetOfValuesRule,
    StoredRequirement,
    holds_exactly,
)
from banxopen.foundation.core.requirement_naming import requirement_name

from builders import spec


def test_compute_creates_missing_deletes_unwanted_leaves_equivalent_alone():
    kept = spec(key="kept")
    gone = spec(key="gone", aspect="OTHER")  # nothing to reuse it for
    added = spec(key="added")

    diff = RequirementDiff.compute([kept, gone], [replace(kept), added])

    assert diff.to_create == (added,)
    assert diff.to_update == ()
    assert diff.to_reuse == ()
    assert diff.to_delete == (gone,)
    assert diff.errors == ()


def test_compute_reuses_an_unwanted_requirement_for_a_new_one_of_the_same_kind():
    """A bead edited from SPEC -2 to -3: no delete, the -2 requirement is turned into the -3 one."""
    old, new = spec(key="STD|B-2"), spec(key="STD|B-3")

    diff = RequirementDiff.compute([old], [new])

    assert diff.to_reuse == ((old, new),)
    assert diff.to_create == () and diff.to_delete == ()
    assert not diff.is_empty


def test_compute_reuses_only_as_many_as_it_creates_and_deletes_the_rest():
    a, b, c = spec(key="a"), spec(key="b"), spec(key="c")
    new = spec(key="new")

    diff = RequirementDiff.compute([a, b, c], [new])

    assert diff.to_reuse == ((a, new),)
    assert diff.to_delete == (b, c)


def test_compute_never_reuses_across_domains_or_aspects():
    old = spec(key="old", domain="OTHER")

    diff = RequirementDiff.compute([old], [spec(key="new")])

    assert diff.to_reuse == ()
    assert len(diff.to_create) == 1 and diff.to_delete == (old,)


def test_compute_updates_when_anything_nx_would_show_changed():
    existing = spec(rule=EqualsValueRule(0.04, 0.0005))

    for changed in (
        replace(existing, rule=EqualsValueRule(0.05, 0.0005)),
        replace(existing, description=("other",)),
        replace(existing, associated_object_keys=("101",)),
        replace(existing, checked_formula="other"),
    ):
        assert len(RequirementDiff.compute([existing], [changed]).to_update) == 1


def test_compute_ignores_associated_object_order_and_number_round_trip_noise():
    existing = spec(rule=EqualsValueRule(0.04, 0.0005), objects=["101", "102"])
    wanted = replace(existing, rule=EqualsValueRule(0.04 + 1e-15, 0.0005), associated_object_keys=("102", "101"))

    assert RequirementDiff.compute([existing], [wanted]).is_empty


def test_compute_value_order_matters_because_nx_shows_it_in_that_order():
    existing = spec(rule=SetOfValuesRule(("a", "b")))

    diff = RequirementDiff.compute([existing], [replace(existing, rule=SetOfValuesRule(("b", "a")))])

    assert len(diff.to_update) == 1


def test_compute_matches_by_identity_so_a_stem_only_on_the_wanted_spec_changes_nothing():
    # Read back from NX, a spec has no stem; the same requirement wanted again has one.
    existing = spec(key="STD|B1")
    wanted = replace(existing, name_stem="BEAD_B1")

    assert RequirementDiff.compute([existing], [wanted]).is_empty


def test_compute_refuses_stems_that_collapse_to_one_name():
    diff = RequirementDiff.compute(
        [],
        [replace(spec(key="STD1|B1"), name_stem="BEAD_B1"), replace(spec(key="STD2|B1"), name_stem="BEAD_B1")],
    )

    assert diff.errors


def test_compute_refuses_keys_that_collapse_to_one_name():
    diff = RequirementDiff.compute([], [spec(key="A-1"), spec(key="A_1")])

    assert diff.errors
    assert diff.is_empty


def test_compute_deletes_extra_copies_of_a_wanted_requirement():
    first = spec(key="dup")
    copy = spec(key="dup", description=["copied by hand"])

    diff = RequirementDiff.compute([first, copy], [replace(first)])

    assert len(diff.to_delete) == 1
    assert diff.to_delete[0] is copy  # identity: the store deletes the NX object behind this exact read
    assert diff.to_update == ()


def test_compute_deletes_every_copy_of_an_unwanted_requirement():
    first = spec(key="dup")
    copy = spec(key="dup", description=["copied by hand"])

    diff = RequirementDiff.compute([first, copy], [])

    assert len(diff.to_delete) == 2


def _stored(s, nx_name=""):
    return StoredRequirement(s, RequirementStatus.UNKNOWN, nx_name)


def test_holds_exactly_when_the_same_requirements_carry_their_own_names():
    a = spec(key="STD|B-1")
    assert holds_exactly([_stored(a, requirement_name(a))], [a])
    assert holds_exactly([_stored(a)], [a])  # a name not known is not held against it


def test_holds_exactly_sees_a_new_identity_left_under_its_old_name():
    """An edit -3 -> -1 whose rename NX refused after the builder committed: the specs agree, the name does not."""
    one, three = spec(key="STD|B-1"), spec(key="STD|B-3")
    assert not holds_exactly([_stored(one, requirement_name(three))], [one])


def test_holds_exactly_is_false_on_any_difference_in_the_specs():
    a = spec(key="STD|B-1")
    assert not holds_exactly([], [a])
    assert not holds_exactly([_stored(a)], [])
