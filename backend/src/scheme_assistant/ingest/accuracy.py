"""Scoring LLM extraction against hand-verified ground truth.

This is spec evaluation item 2. Rules are matched on
(field, operator, value) and never on the quote - two different sentences
can justify the same criterion, and the criterion is what accuracy is
about.

Value normalisation matters: ["farmer"] and "farmer" express the same
criterion two ways, and scoring them as a mismatch would understate
accuracy.
"""

from typing import Any

from pydantic import BaseModel

from scheme_assistant.models.scheme import Rule, Scheme

# A one-element membership test is the same criterion as an equality test.
# Scoring them apart double-penalises a formatting difference: one false
# negative and one false positive for a rule that is actually correct.
_SINGLETON_EQUIVALENT = {"in": "==", "not_in": "!="}


def _normalise_value(value: Any) -> Any:
    if isinstance(value, list | tuple):
        items = sorted(str(v).casefold() for v in value)
        return items[0] if len(items) == 1 else tuple(items)
    return str(value).casefold()


def rule_key(rule: Rule) -> tuple:
    op = rule.op
    if (
        op in _SINGLETON_EQUIVALENT
        and isinstance(rule.value, list | tuple)
        and len(rule.value) == 1
    ):
        op = _SINGLETON_EQUIVALENT[op]
    return (rule.field, op, _normalise_value(rule.value))


class AccuracyReport(BaseModel):
    true_positives: int
    false_positives: int
    false_negatives: int
    precision: float
    recall: float
    f1: float


def score(extracted: list[Scheme], gold: list[Scheme]) -> AccuracyReport:
    by_id_extracted = {s.scheme_id: s for s in extracted}
    tp = fp = fn = 0

    for gold_scheme in gold:
        gold_keys = {rule_key(r) for r in gold_scheme.rules}
        found = by_id_extracted.pop(gold_scheme.scheme_id, None)
        found_keys = {rule_key(r) for r in found.rules} if found else set()
        tp += len(gold_keys & found_keys)
        fn += len(gold_keys - found_keys)
        fp += len(found_keys - gold_keys)

    # Schemes extracted with no gold counterpart are entirely false positives.
    for leftover in by_id_extracted.values():
        fp += len(leftover.rules)

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0

    return AccuracyReport(
        true_positives=tp,
        false_positives=fp,
        false_negatives=fn,
        precision=precision,
        recall=recall,
        f1=f1,
    )
