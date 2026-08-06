import pytest
from pydantic import ValidationError

from scheme_assistant.engine.corpus import load_corpus
from scheme_assistant.models.consistency import unsatisfiable_fields
from scheme_assistant.models.scheme import Rule, Scheme


def rule(field, op, value):
    return Rule(field=field, op=op, value=value, source_quote="q")


def make_scheme(rules):
    return Scheme(
        scheme_id="test",
        name={"en": "Test"},
        ministry="M",
        benefit="B",
        verified=False,
        source_url="https://example.gov.in",
        rules=rules,
        unstructured_clauses=[],
        documents_required=[],
        apply_url="https://example.gov.in/apply",
    )


def test_two_equalities_on_one_field_are_unsatisfiable():
    """The PM Vishwakarma case: nobody can be both at once."""
    conflicts = unsatisfiable_fields(
        [rule("occupation", "==", "artisan"), rule("occupation", "==", "self_employed")]
    )
    assert "occupation" in conflicts
    assert "more than one value" in conflicts["occupation"]


def test_equality_and_inequality_on_the_same_value_conflict():
    conflicts = unsatisfiable_fields(
        [rule("category", "==", "sc"), rule("category", "!=", "sc")]
    )
    assert "category" in conflicts


def test_equality_outside_a_membership_set_conflicts():
    conflicts = unsatisfiable_fields(
        [rule("occupation", "==", "farmer"), rule("occupation", "in", ["student", "salaried"])]
    )
    assert "occupation" in conflicts


def test_equality_inside_a_membership_set_is_fine():
    assert unsatisfiable_fields(
        [rule("occupation", "==", "farmer"), rule("occupation", "in", ["farmer", "student"])]
    ) == {}


def test_equality_matching_an_exclusion_conflicts():
    conflicts = unsatisfiable_fields(
        [rule("occupation", "==", "farmer"), rule("occupation", "not_in", ["farmer"])]
    )
    assert "occupation" in conflicts


def test_disjoint_membership_sets_conflict():
    conflicts = unsatisfiable_fields(
        [rule("occupation", "in", ["farmer"]), rule("occupation", "in", ["student"])]
    )
    assert "no value in common" in conflicts["occupation"]


def test_overlapping_membership_sets_are_fine():
    assert unsatisfiable_fields(
        [
            rule("occupation", "in", ["farmer", "student"]),
            rule("occupation", "in", ["student", "salaried"]),
        ]
    ) == {}


def test_crossed_numeric_bounds_conflict():
    conflicts = unsatisfiable_fields([rule("age", ">=", 60), rule("age", "<=", 40)])
    assert "lower bound" in conflicts["age"]


def test_a_valid_age_band_is_fine():
    """Atal Pension's real 18-40 band must not be flagged."""
    assert unsatisfiable_fields([rule("age", ">=", 18), rule("age", "<=", 40)]) == {}


def test_a_single_rule_per_field_is_never_flagged():
    assert unsatisfiable_fields([rule("age", ">=", 60), rule("category", "==", "sc")]) == {}


def test_no_rules_is_fine():
    assert unsatisfiable_fields([]) == {}


def test_scheme_model_rejects_an_unsatisfiable_rule_set():
    with pytest.raises(ValidationError, match="occupation"):
        make_scheme([rule("occupation", "==", "artisan"), rule("occupation", "==", "student")])


def test_scheme_model_accepts_a_consistent_rule_set():
    scheme = make_scheme([rule("age", ">=", 18), rule("age", "<=", 40)])
    assert len(scheme.rules) == 2


def test_the_committed_corpus_has_no_unsatisfiable_schemes():
    for scheme in load_corpus():
        assert unsatisfiable_fields(scheme.rules) == {}, scheme.scheme_id
