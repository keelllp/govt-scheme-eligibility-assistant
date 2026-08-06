from scheme_assistant.engine.evaluator import SchemeEvaluation, Verdict
from scheme_assistant.engine.questions import ANSWER_COST, select_next_question
from scheme_assistant.models.profile import UserProfile


def need_info(scheme_id: str, fields: list[str]) -> SchemeEvaluation:
    return SchemeEvaluation(
        scheme_id=scheme_id,
        verdict=Verdict.NEED_INFO,
        failed_rules=[],
        unknown_fields=fields,
        passed_rules=[],
    )


def resolved(scheme_id: str, verdict: Verdict) -> SchemeEvaluation:
    return SchemeEvaluation(
        scheme_id=scheme_id,
        verdict=verdict,
        failed_rules=[],
        unknown_fields=[],
        passed_rules=[],
    )


def test_answer_cost_covers_every_profile_field():
    assert set(ANSWER_COST) == set(UserProfile.model_fields)


def test_returns_none_when_nothing_needs_info():
    evaluations = [
        resolved("a", Verdict.ELIGIBLE),
        resolved("b", Verdict.NOT_ELIGIBLE),
    ]
    assert select_next_question(evaluations) is None


def test_returns_none_for_empty_input():
    assert select_next_question([]) is None


def test_picks_field_blocking_most_schemes():
    evaluations = [
        need_info("a", ["category", "age"]),
        need_info("b", ["category"]),
        need_info("c", ["category"]),
    ]
    assert select_next_question(evaluations) == "category"


def test_ignores_fields_from_ruled_out_schemes():
    """A NOT_ELIGIBLE scheme carries no unknowns, so it cannot skew selection."""
    evaluations = [
        need_info("a", ["age"]),
        resolved("b", Verdict.NOT_ELIGIBLE),
    ]
    assert select_next_question(evaluations) == "age"


def test_tie_breaks_toward_the_easier_question():
    """age and annual_household_income each block one scheme; ask for age."""
    evaluations = [
        need_info("a", ["annual_household_income"]),
        need_info("b", ["age"]),
    ]
    assert select_next_question(evaluations) == "age"
    assert ANSWER_COST["age"] < ANSWER_COST["annual_household_income"]


def test_tie_breaks_alphabetically_at_equal_cost():
    evaluations = [need_info("a", ["state"]), need_info("b", ["gender"])]
    assert ANSWER_COST["state"] == ANSWER_COST["gender"]
    assert select_next_question(evaluations) == "gender"


def test_counts_each_scheme_once_per_field():
    """A field listed once per scheme must not be double counted."""
    evaluations = [
        need_info("a", ["age", "category"]),
        need_info("b", ["age"]),
    ]
    assert select_next_question(evaluations) == "age"
