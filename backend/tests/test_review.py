import json

from scheme_assistant.ingest.extract import ExtractionResult
from scheme_assistant.ingest.review import review_scheme, save_verified
from scheme_assistant.models.scheme import Rule, Scheme

DOC = "Eligibility. The age of the applicant should be 60 years or above. Other text here."


def make_result(rules) -> ExtractionResult:
    scheme = Scheme(
        scheme_id="test",
        name={"en": "Test"},
        ministry="M",
        benefit="B",
        verified=False,
        source_url="https://example.gov.in",
        rules=rules,
        unstructured_clauses=[],
        documents_required=[],
        apply_url="https://example.gov.in/apply",
    )
    return ExtractionResult(scheme=scheme, dropped_rules=[], retried=False)


AGE_RULE = Rule(
    field="age",
    op=">=",
    value=60,
    source_quote="The age of the applicant should be 60 years or above.",
)
INCOME_RULE = Rule(
    field="annual_household_income",
    op="<=",
    value=250000,
    source_quote="The age of the applicant should be 60 years or above.",
)


def scripted(answers):
    it = iter(answers)

    def prompt_fn(message: str) -> str:
        prompt_fn.seen.append(message)
        return next(it)

    prompt_fn.seen = []
    return prompt_fn


def test_accepting_every_rule_marks_the_scheme_verified():
    prompt_fn = scripted(["a"])
    scheme = review_scheme(make_result([AGE_RULE]), DOC, prompt_fn)
    assert scheme is not None
    assert scheme.verified is True
    assert len(scheme.rules) == 1


def test_rejecting_a_rule_removes_it():
    prompt_fn = scripted(["a", "r"])
    scheme = review_scheme(make_result([AGE_RULE, INCOME_RULE]), DOC, prompt_fn)
    assert [r.field for r in scheme.rules] == ["age"]


def test_rejecting_everything_returns_none():
    prompt_fn = scripted(["r"])
    assert review_scheme(make_result([AGE_RULE]), DOC, prompt_fn) is None


def test_a_scheme_with_no_rules_returns_none():
    prompt_fn = scripted([])
    assert review_scheme(make_result([]), DOC, prompt_fn) is None


def test_reviewer_is_shown_the_quote_in_context():
    prompt_fn = scripted(["a"])
    review_scheme(make_result([AGE_RULE]), DOC, prompt_fn)
    shown = " ".join(prompt_fn.seen)
    assert "60 years or above" in shown.lower()
    assert "eligibility" in shown.lower(), "surrounding context must be shown"


def test_reviewer_is_shown_the_rule_itself():
    prompt_fn = scripted(["a"])
    review_scheme(make_result([AGE_RULE]), DOC, prompt_fn)
    shown = " ".join(prompt_fn.seen)
    assert "age" in shown and ">=" in shown and "60" in shown


def test_invalid_input_reprompts():
    prompt_fn = scripted(["maybe", "a"])
    scheme = review_scheme(make_result([AGE_RULE]), DOC, prompt_fn)
    assert scheme is not None
    assert len(prompt_fn.seen) == 2


def test_input_is_case_and_whitespace_insensitive():
    prompt_fn = scripted(["  A  "])
    assert review_scheme(make_result([AGE_RULE]), DOC, prompt_fn) is not None


def test_save_verified_writes_a_file_named_for_the_scheme(tmp_path):
    prompt_fn = scripted(["a"])
    scheme = review_scheme(make_result([AGE_RULE]), DOC, prompt_fn)
    path = save_verified(scheme, tmp_path)
    assert path.name == "test.json"
    written = json.loads(path.read_text(encoding="utf-8"))
    assert written["verified"] is True
    assert written["scheme_id"] == "test"


def test_saved_file_reloads_through_the_corpus_loader(tmp_path):
    from scheme_assistant.engine.corpus import load_corpus

    prompt_fn = scripted(["a"])
    scheme = review_scheme(make_result([AGE_RULE]), DOC, prompt_fn)
    save_verified(scheme, tmp_path)
    assert [s.scheme_id for s in load_corpus(tmp_path)] == ["test"]


def test_saved_file_preserves_non_ascii_names(tmp_path):
    prompt_fn = scripted(["a"])
    scheme = review_scheme(make_result([AGE_RULE]), DOC, prompt_fn)
    scheme = scheme.model_copy(update={"name": {"en": "Test", "hi": "परीक्षण"}})
    path = save_verified(scheme, tmp_path)
    assert "परीक्षण" in path.read_text(encoding="utf-8")
