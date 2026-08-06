import pytest
from pydantic import ValidationError

from scheme_assistant.engine.corpus import load_corpus
from scheme_assistant.models.scheme import Rule
from scheme_assistant.models.vocabulary import (
    EDUCATION_LEVELS,
    OCCUPATIONS,
    STATES,
    VOCABULARIES,
    at_least,
)


def test_vocabularies_cover_the_three_free_text_fields():
    assert set(VOCABULARIES) == {"occupation", "education_level", "state"}


def test_education_levels_are_ordered_lowest_first():
    assert EDUCATION_LEVELS.index("matriculation") < EDUCATION_LEVELS.index("undergraduate")
    assert EDUCATION_LEVELS[0] == "none"


def test_at_least_returns_the_level_and_everything_above():
    result = at_least("matriculation")
    assert "matriculation" in result
    assert "postgraduate" in result
    assert "primary" not in result


def test_at_least_rejects_an_unknown_level():
    with pytest.raises(ValueError, match="not an education level"):
        at_least("phd")


def test_all_values_are_lowercase_underscored():
    for values in VOCABULARIES.values():
        for value in values:
            assert value == value.lower()
            assert " " not in value


def test_states_include_a_known_state_and_union_territory():
    assert "gujarat" in STATES
    assert "delhi" in STATES


def test_rule_accepts_a_vocabulary_value():
    rule = Rule(field="occupation", op="in", value=["farmer"], source_quote="q")
    assert rule.value == ["farmer"]


def test_rule_rejects_a_value_outside_the_vocabulary():
    with pytest.raises(ValidationError, match="not a recognised occupation"):
        Rule(field="occupation", op="in", value=["cultivator"], source_quote="q")


def test_rule_rejects_an_unknown_education_level():
    with pytest.raises(ValidationError, match="not a recognised education_level"):
        Rule(field="education_level", op="in", value=["phd"], source_quote="q")


def test_unconstrained_fields_are_unaffected():
    rule = Rule(field="age", op=">=", value=18, source_quote="q")
    assert rule.value == 18


def test_existing_corpus_uses_only_vocabulary_values():
    """The committed corpus must not need editing to satisfy the new constraint."""
    for scheme in load_corpus():
        for rule in scheme.rules:
            if rule.field in VOCABULARIES:
                values = rule.value if isinstance(rule.value, list) else [rule.value]
                assert set(values) <= VOCABULARIES[rule.field], scheme.scheme_id


def test_occupations_include_the_categories_the_seed_corpus_needs():
    assert {"farmer", "student", "salaried", "self_employed"} <= OCCUPATIONS
