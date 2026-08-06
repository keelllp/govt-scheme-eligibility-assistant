from scheme_assistant.ingest.accuracy import AccuracyReport, rule_key, score
from scheme_assistant.models.scheme import Rule, Scheme


def make_scheme(scheme_id: str, rules) -> Scheme:
    return Scheme(
        scheme_id=scheme_id,
        name={"en": scheme_id},
        ministry="M",
        benefit="B",
        verified=True,
        source_url="https://example.gov.in",
        rules=rules,
        unstructured_clauses=[],
        documents_required=[],
        apply_url="https://example.gov.in/apply",
    )


AGE = Rule(field="age", op=">=", value=60, source_quote="q")
INCOME = Rule(field="annual_household_income", op="<=", value=250000, source_quote="q")
BPL = Rule(field="is_bpl", op="==", value=True, source_quote="q")


def test_rule_key_ignores_the_source_quote():
    a = Rule(field="age", op=">=", value=60, source_quote="one")
    b = Rule(field="age", op=">=", value=60, source_quote="two")
    assert rule_key(a) == rule_key(b)


def test_rule_key_normalises_scalar_and_single_item_list():
    scalar = Rule(field="occupation", op="==", value="farmer", source_quote="q")
    listed = Rule(field="occupation", op="in", value=["farmer"], source_quote="q")
    assert rule_key(scalar)[2] == rule_key(listed)[2]


def test_rule_key_is_order_insensitive_for_lists():
    a = Rule(field="occupation", op="in", value=["farmer", "student"], source_quote="q")
    b = Rule(field="occupation", op="in", value=["student", "farmer"], source_quote="q")
    assert rule_key(a) == rule_key(b)


def test_rule_key_distinguishes_different_thresholds():
    a = Rule(field="age", op=">=", value=60, source_quote="q")
    b = Rule(field="age", op=">=", value=18, source_quote="q")
    assert rule_key(a) != rule_key(b)


def test_rule_key_distinguishes_different_operators():
    a = Rule(field="age", op=">=", value=60, source_quote="q")
    b = Rule(field="age", op="<=", value=60, source_quote="q")
    assert rule_key(a) != rule_key(b)


def test_perfect_match_scores_one():
    gold = [make_scheme("a", [AGE, INCOME])]
    report = score(gold, gold)
    assert isinstance(report, AccuracyReport)
    assert report.precision == 1.0
    assert report.recall == 1.0
    assert report.f1 == 1.0


def test_missing_rule_lowers_recall_only():
    gold = [make_scheme("a", [AGE, INCOME])]
    extracted = [make_scheme("a", [AGE])]
    report = score(extracted, gold)
    assert report.precision == 1.0
    assert report.recall == 0.5
    assert report.false_negatives == 1


def test_invented_rule_lowers_precision_only():
    gold = [make_scheme("a", [AGE])]
    extracted = [make_scheme("a", [AGE, BPL])]
    report = score(extracted, gold)
    assert report.precision == 0.5
    assert report.recall == 1.0
    assert report.false_positives == 1


def test_scheme_missing_entirely_counts_all_its_rules_as_false_negatives():
    gold = [make_scheme("a", [AGE]), make_scheme("b", [INCOME])]
    extracted = [make_scheme("a", [AGE])]
    report = score(extracted, gold)
    assert report.false_negatives == 1
    assert report.recall == 0.5


def test_extra_scheme_with_no_gold_counterpart_counts_as_false_positives():
    gold = [make_scheme("a", [AGE])]
    extracted = [make_scheme("a", [AGE]), make_scheme("z", [INCOME, BPL])]
    report = score(extracted, gold)
    assert report.false_positives == 2
    assert report.recall == 1.0


def test_empty_extraction_scores_zero_without_dividing_by_zero():
    gold = [make_scheme("a", [AGE])]
    report = score([], gold)
    assert report.precision == 0.0
    assert report.recall == 0.0
    assert report.f1 == 0.0


def test_empty_gold_and_empty_extraction_is_not_an_error():
    report = score([], [])
    assert report.f1 == 0.0


def test_membership_of_one_equals_equality():
    """`occupation in ["farmer"]` and `occupation == "farmer"` are the same rule.

    Scoring them as a mismatch double-penalises: one false negative AND one
    false positive for what is a formatting difference.
    """
    listed = Rule(field="occupation", op="in", value=["farmer"], source_quote="q")
    scalar = Rule(field="occupation", op="==", value="farmer", source_quote="q")
    assert rule_key(listed) == rule_key(scalar)


def test_not_in_of_one_equals_inequality():
    listed = Rule(field="occupation", op="not_in", value=["farmer"], source_quote="q")
    scalar = Rule(field="occupation", op="!=", value="farmer", source_quote="q")
    assert rule_key(listed) == rule_key(scalar)


def test_multi_item_membership_is_not_collapsed():
    listed = Rule(field="occupation", op="in", value=["farmer", "student"], source_quote="q")
    scalar = Rule(field="occupation", op="==", value="farmer", source_quote="q")
    assert rule_key(listed) != rule_key(scalar)


def test_equivalent_rules_score_as_a_perfect_match():
    gold = [make_scheme("a", [Rule(field="occupation", op="in", value=["farmer"], source_quote="q")])]
    got = [make_scheme("a", [Rule(field="occupation", op="==", value="farmer", source_quote="q")])]
    report = score(got, gold)
    assert report.f1 == 1.0
    assert report.false_positives == 0
    assert report.false_negatives == 0
