"""Detecting rule sets that no profile can ever satisfy.

The engine ANDs every rule, so two equality rules on the same field with
different values make a scheme match nobody. That failure is invisible:
the scheme simply never appears, and nothing looks broken.

Extraction produced exactly this for PM Vishwakarma, which proposed
`occupation == 'artisan'` and `occupation == 'self_employed'` from one
sentence. The correct encoding is a single membership rule.

Rules are duck-typed on .field/.op/.value so this module does not import
the Rule model, which would be circular.
"""

from collections import defaultdict
from typing import Any

_LOWER_BOUND_OPS = {">", ">="}
_UPPER_BOUND_OPS = {"<", "<="}


def _as_set(value: Any) -> set:
    if isinstance(value, list | tuple):
        return {str(v).casefold() for v in value}
    return {str(value).casefold()}


def _conflict_for_field(rules: list) -> str | None:
    equalities: list[Any] = []
    inequalities: list[Any] = []
    memberships: list[set] = []
    exclusions: list[set] = []
    lower: list[float] = []
    upper: list[float] = []

    for rule in rules:
        if rule.op == "==":
            equalities.append(rule.value)
        elif rule.op == "!=":
            inequalities.append(rule.value)
        elif rule.op == "in":
            memberships.append(_as_set(rule.value))
        elif rule.op == "not_in":
            exclusions.append(_as_set(rule.value))
        elif rule.op in _LOWER_BOUND_OPS and isinstance(rule.value, int | float):
            lower.append(float(rule.value))
        elif rule.op in _UPPER_BOUND_OPS and isinstance(rule.value, int | float):
            upper.append(float(rule.value))

    folded = {str(v).casefold() for v in equalities}
    if len(folded) > 1:
        joined = ", ".join(sorted(repr(v) for v in equalities))
        return f"requires equality with more than one value at once ({joined})"

    if folded:
        only = next(iter(folded))
        if only in {str(v).casefold() for v in inequalities}:
            return f"requires and forbids the same value ({only!r})"
        for allowed in memberships:
            if only not in allowed:
                return f"{only!r} is excluded by a membership rule on the same field"
        for banned in exclusions:
            if only in banned:
                return f"{only!r} is both required and excluded"

    if len(memberships) > 1:
        common = set.intersection(*memberships)
        if not common:
            return "membership rules on this field have no value in common"

    if lower and upper and max(lower) > min(upper):
        return f"lower bound {max(lower)} exceeds upper bound {min(upper)}"

    return None


def unsatisfiable_fields(rules) -> dict[str, str]:
    """Map each contradictory field to a human-readable reason."""
    by_field: dict[str, list] = defaultdict(list)
    for rule in rules:
        by_field[rule.field].append(rule)
    conflicts = {}
    for field, field_rules in by_field.items():
        if len(field_rules) < 2:
            continue
        reason = _conflict_for_field(field_rules)
        if reason:
            conflicts[field] = reason
    return conflicts
