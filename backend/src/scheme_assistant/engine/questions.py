"""Choosing the next question to ask.

Asking about the field that blocks the most still-open schemes resolves
the candidate set fastest. Ties go to whichever question is easier for a
person to answer: age before exact household income.
"""

from collections import Counter

from scheme_assistant.engine.evaluator import SchemeEvaluation, Verdict

# Lower is easier to answer.
ANSWER_COST: dict[str, int] = {
    "age": 1,
    "gender": 1,
    "state": 1,
    "residence": 1,
    "category": 2,
    "occupation": 2,
    "family_size": 2,
    "ration_card": 2,
    "education_level": 2,
    "land_holding_ha": 3,
    "disability_pct": 3,
    "is_income_tax_payer": 3,
    "is_government_employee": 3,
    "annual_household_income": 4,
}


def select_next_question(evaluations: list[SchemeEvaluation]) -> str | None:
    blocking: Counter[str] = Counter()
    for evaluation in evaluations:
        if evaluation.verdict is Verdict.NEED_INFO:
            blocking.update(set(evaluation.unknown_fields))

    if not blocking:
        return None

    return min(
        blocking,
        key=lambda field: (-blocking[field], ANSWER_COST[field], field),
    )
