"""A full clarification walkthrough over the real seed corpus."""

from scheme_assistant.engine.corpus import load_corpus
from scheme_assistant.engine.evaluator import Verdict, evaluate_scheme
from scheme_assistant.engine.questions import select_next_question
from scheme_assistant.models.profile import UserProfile


def evaluate_all(profile: UserProfile):
    return [evaluate_scheme(s, profile) for s in load_corpus()]


def verdict_for(evaluations, scheme_id: str) -> Verdict:
    return next(e.verdict for e in evaluations if e.scheme_id == scheme_id)


def test_empty_profile_asks_a_question():
    assert select_next_question(evaluate_all(UserProfile())) is not None


def test_young_farmer_qualifies_for_pm_kisan_after_disclosure():
    profile = UserProfile(
        age=34,
        occupation="farmer",
        land_holding_ha=1.5,
        is_income_tax_payer=False,
    )
    evaluations = evaluate_all(profile)
    assert verdict_for(evaluations, "pm-kisan") is Verdict.PENDING_CLAUSE_CHECK
    assert verdict_for(evaluations, "post-matric-scholarship-sc") is Verdict.NOT_ELIGIBLE


def test_large_landholder_is_ruled_out_of_pm_kisan():
    profile = UserProfile(occupation="farmer", land_holding_ha=4.0, is_income_tax_payer=False)
    evaluations = evaluate_all(profile)
    result = next(e for e in evaluations if e.scheme_id == "pm-kisan")
    assert result.verdict is Verdict.NOT_ELIGIBLE
    assert [r.field for r in result.failed_rules] == ["land_holding_ha"]


def test_landless_applicant_is_ruled_out_of_pm_kisan():
    """The benefit goes to land holding farmer families, so zero land is not a candidate."""
    profile = UserProfile(occupation="farmer", land_holding_ha=0.0, is_income_tax_payer=False)
    result = next(e for e in evaluate_all(profile) if e.scheme_id == "pm-kisan")
    assert result.verdict is Verdict.NOT_ELIGIBLE
    assert [r.field for r in result.failed_rules] == ["land_holding_ha"]


def test_elderly_bpl_applicant_clears_ignoaps():
    profile = UserProfile(age=67, ration_card="bpl")
    assert verdict_for(evaluate_all(profile), "ignoaps") is Verdict.ELIGIBLE


def test_declining_every_question_still_terminates():
    """A user who answers nothing must not be asked the same thing forever."""
    profile = UserProfile()
    declined: set[str] = set()

    for _ in range(len(UserProfile.model_fields) + 1):
        field = select_next_question(evaluate_all(profile), skip_fields=declined)
        if field is None:
            break
        assert field not in declined, f"{field} was asked again after being declined"
        declined.add(field)
    else:
        raise AssertionError("declined questions did not terminate the loop")


def test_questions_strictly_decrease_and_terminate():
    """Answering the asked question must always make progress."""
    answers = {
        "age": 34,
        "occupation": "farmer",
        "land_holding_ha": 1.5,
        "is_income_tax_payer": False,
        "category": "obc",
        "ration_card": "apl",
        "annual_household_income": 180000,
    }
    profile = UserProfile()
    asked: list[str] = []

    for _ in range(len(answers) + 1):
        field = select_next_question(evaluate_all(profile))
        if field is None:
            break
        assert field not in asked, f"{field} was asked twice"
        asked.append(field)
        profile = profile.model_copy(update={field: answers[field]})
    else:
        raise AssertionError("question loop did not terminate")

    assert select_next_question(evaluate_all(profile)) is None
    # Ruled-out schemes contribute no unknowns, so category, ration_card and
    # annual_household_income are never asked once this farmer is identified.
    assert len(asked) <= 4, asked
