"""Deterministic eligibility evaluation.

No LLM is involved. A scheme with any violated rule is ruled out
immediately and contributes no questions, which is what keeps the
clarification loop short.
"""

from enum import Enum

from pydantic import BaseModel

from scheme_assistant.engine.operators import OPERATORS
from scheme_assistant.engine.ternary import Ternary
from scheme_assistant.models.profile import UserProfile
from scheme_assistant.models.scheme import Rule, Scheme


class Verdict(Enum):
    ELIGIBLE = "eligible"
    NOT_ELIGIBLE = "not_eligible"
    NEED_INFO = "need_info"
    PENDING_CLAUSE_CHECK = "pending_clause_check"


class SchemeEvaluation(BaseModel):
    scheme_id: str
    verdict: Verdict
    failed_rules: list[Rule]
    unknown_fields: list[str]
    passed_rules: list[Rule]


def _fold(value: object) -> object:
    """Compare free-text answers case-insensitively.

    Corpus rule values are lowercase literals. Telling someone who typed
    'Farmer' that they do not qualify would be an affirmative — and wrong —
    claim of ineligibility, and a ruled-out scheme asks no further
    questions, so nothing later could correct it.
    """
    if isinstance(value, str):
        return value.strip().casefold()
    if isinstance(value, list | tuple):
        return [_fold(item) for item in value]
    return value


def evaluate_rule(rule: Rule, profile: UserProfile) -> Ternary:
    value = getattr(profile, rule.field)
    if value is None:
        return Ternary.UNKNOWN
    satisfied = OPERATORS[rule.op](_fold(value), _fold(rule.value))
    return Ternary.TRUE if satisfied else Ternary.FALSE


def evaluate_scheme(scheme: Scheme, profile: UserProfile) -> SchemeEvaluation:
    failed: list[Rule] = []
    passed: list[Rule] = []
    unknown: list[str] = []

    for rule in scheme.rules:
        outcome = evaluate_rule(rule, profile)
        if outcome is Ternary.FALSE:
            failed.append(rule)
        elif outcome is Ternary.TRUE:
            passed.append(rule)
        elif rule.field not in unknown:
            unknown.append(rule.field)

    if failed:
        # Already ruled out: suppress unknowns so this scheme asks nothing.
        return SchemeEvaluation(
            scheme_id=scheme.scheme_id,
            verdict=Verdict.NOT_ELIGIBLE,
            failed_rules=failed,
            unknown_fields=[],
            passed_rules=passed,
        )

    if unknown:
        verdict = Verdict.NEED_INFO
    elif scheme.unstructured_clauses:
        verdict = Verdict.PENDING_CLAUSE_CHECK
    else:
        verdict = Verdict.ELIGIBLE

    return SchemeEvaluation(
        scheme_id=scheme.scheme_id,
        verdict=verdict,
        failed_rules=[],
        unknown_fields=unknown,
        passed_rules=passed,
    )
