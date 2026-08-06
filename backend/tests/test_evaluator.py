from scheme_assistant.engine.evaluator import (
    SchemeEvaluation,
    Verdict,
    evaluate_rule,
    evaluate_scheme,
)
from scheme_assistant.engine.ternary import Ternary
from scheme_assistant.models.profile import UserProfile
from scheme_assistant.models.scheme import Rule, Scheme


def make_scheme(rules, clauses=None) -> Scheme:
    return Scheme(
        scheme_id="test-scheme",
        name={"en": "Test"},
        ministry="M",
        benefit="B",
        verified=True,
        source_url="https://example.gov.in",
        rules=rules,
        unstructured_clauses=clauses or [],
        documents_required=[],
        apply_url="https://example.gov.in/apply",
    )


def test_rule_is_unknown_when_field_is_none():
    rule = Rule(field="age", op=">=", value=18, source_quote="q")
    assert evaluate_rule(rule, UserProfile()) is Ternary.UNKNOWN


def test_rule_is_true_when_satisfied():
    rule = Rule(field="age", op=">=", value=18, source_quote="q")
    assert evaluate_rule(rule, UserProfile(age=25)) is Ternary.TRUE


def test_rule_is_false_when_violated():
    rule = Rule(field="age", op=">=", value=18, source_quote="q")
    assert evaluate_rule(rule, UserProfile(age=12)) is Ternary.FALSE


def test_boundary_value_is_inclusive_for_lte():
    rule = Rule(field="land_holding_ha", op="<=", value=2.0, source_quote="q")
    assert evaluate_rule(rule, UserProfile(land_holding_ha=2.0)) is Ternary.TRUE


def test_false_field_value_is_not_treated_as_missing():
    """is_income_tax_payer=False is a real answer, not an absent one."""
    rule = Rule(field="is_income_tax_payer", op="==", value=False, source_quote="q")
    assert evaluate_rule(rule, UserProfile(is_income_tax_payer=False)) is Ternary.TRUE


def test_zero_income_is_not_treated_as_missing():
    rule = Rule(field="annual_household_income", op="<=", value=250000, source_quote="q")
    assert evaluate_rule(rule, UserProfile(annual_household_income=0)) is Ternary.TRUE


def test_string_equality_ignores_case_and_surrounding_space():
    """'Farmer' is the same answer as 'farmer'; a casing slip must not rule anyone out."""
    rule = Rule(field="occupation", op="==", value="farmer", source_quote="q")
    assert evaluate_rule(rule, UserProfile(occupation=" Farmer ")) is Ternary.TRUE


def test_membership_ignores_case():
    rule = Rule(field="state", op="in", value=["bihar", "odisha"], source_quote="q")
    assert evaluate_rule(rule, UserProfile(state="Bihar")) is Ternary.TRUE


def test_negated_membership_ignores_case():
    rule = Rule(field="state", op="not_in", value=["bihar"], source_quote="q")
    assert evaluate_rule(rule, UserProfile(state="BIHAR")) is Ternary.FALSE


def test_case_folding_does_not_collapse_different_answers():
    rule = Rule(field="occupation", op="==", value="farmer", source_quote="q")
    assert evaluate_rule(rule, UserProfile(occupation="student")) is Ternary.FALSE


def test_scheme_not_eligible_short_circuits_on_any_false():
    scheme = make_scheme(
        [
            Rule(field="age", op=">=", value=60, source_quote="must be 60+"),
            Rule(field="category", op="==", value="sc", source_quote="SC only"),
        ]
    )
    result = evaluate_scheme(scheme, UserProfile(age=30))
    assert result.verdict is Verdict.NOT_ELIGIBLE
    assert [r.field for r in result.failed_rules] == ["age"]
    # category is still unknown, but the scheme is already ruled out,
    # so it must not contribute a question.
    assert result.unknown_fields == []


def test_scheme_needs_info_when_no_failures_but_gaps_remain():
    scheme = make_scheme(
        [
            Rule(field="age", op=">=", value=18, source_quote="18+"),
            Rule(field="category", op="==", value="sc", source_quote="SC only"),
        ]
    )
    result = evaluate_scheme(scheme, UserProfile(age=30))
    assert result.verdict is Verdict.NEED_INFO
    assert result.unknown_fields == ["category"]
    assert [r.field for r in result.passed_rules] == ["age"]


def test_scheme_eligible_when_all_rules_pass_and_no_clauses():
    scheme = make_scheme([Rule(field="age", op=">=", value=18, source_quote="18+")])
    result = evaluate_scheme(scheme, UserProfile(age=30))
    assert result.verdict is Verdict.ELIGIBLE


def test_scheme_pending_clause_check_when_clauses_exist():
    scheme = make_scheme(
        [Rule(field="age", op=">=", value=18, source_quote="18+")],
        clauses=["Institutional landholders are excluded"],
    )
    result = evaluate_scheme(scheme, UserProfile(age=30))
    assert result.verdict is Verdict.PENDING_CLAUSE_CHECK


def test_need_info_outranks_pending_clause_check():
    """An unfinished profile is not ready for a clause check, and must keep asking."""
    scheme = make_scheme(
        [
            Rule(field="age", op=">=", value=18, source_quote="18+"),
            Rule(field="category", op="==", value="sc", source_quote="SC only"),
        ],
        clauses=["Institutional landholders are excluded"],
    )
    result = evaluate_scheme(scheme, UserProfile(age=30))
    assert result.verdict is Verdict.NEED_INFO
    assert result.unknown_fields == ["category"]


def test_ruled_out_scheme_still_reports_the_rules_that_passed():
    """Explaining a rejection needs the passing rules and their source quotes too."""
    scheme = make_scheme(
        [
            Rule(field="age", op=">=", value=18, source_quote="18+"),
            Rule(field="category", op="==", value="sc", source_quote="SC only"),
        ]
    )
    result = evaluate_scheme(scheme, UserProfile(age=30, category="obc"))
    assert result.verdict is Verdict.NOT_ELIGIBLE
    assert [r.field for r in result.failed_rules] == ["category"]
    assert [r.source_quote for r in result.passed_rules] == ["18+"]


def test_scheme_with_no_rules_and_no_clauses_is_eligible():
    result = evaluate_scheme(make_scheme([]), UserProfile())
    assert result.verdict is Verdict.ELIGIBLE


def test_unknown_fields_are_deduplicated_and_ordered():
    scheme = make_scheme(
        [
            Rule(field="category", op="==", value="sc", source_quote="q"),
            Rule(field="age", op=">=", value=18, source_quote="q"),
            Rule(field="category", op="!=", value="general", source_quote="q"),
        ]
    )
    result = evaluate_scheme(scheme, UserProfile())
    assert result.unknown_fields == ["category", "age"]


def test_evaluation_is_a_pydantic_model():
    result = evaluate_scheme(make_scheme([]), UserProfile())
    assert isinstance(result, SchemeEvaluation)
    assert result.scheme_id == "test-scheme"
