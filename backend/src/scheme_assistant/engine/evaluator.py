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


def evaluate_rule(rule: Rule, profile: UserProfile) -> Ternary:
    value = getattr(profile, rule.field)
    if value is None:
        return Ternary.UNKNOWN
    return Ternary.TRUE if OPERATORS[rule.op](value, rule.value) else Ternary.FALSE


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
