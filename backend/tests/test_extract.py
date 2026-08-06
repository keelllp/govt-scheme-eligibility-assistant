from scheme_assistant.ingest.extract import ExtractionResult, extract_scheme
from scheme_assistant.ingest.fetch import Document

DOC = Document(
    url="https://example.gov.in/scheme",
    text=(
        "Eligibility. The age of the applicant should be 60 years or above. "
        "The applicant must belong to a Below Poverty Line (BPL) family."
    ),
    sha256="0" * 64,
)


def draft(rules, clauses=None) -> dict:
    return {
        "scheme_id": "test-scheme",
        "name": {"en": "Test Scheme"},
        "ministry": "Rural Development",
        "benefit": "A benefit",
        "verified": True,  # extractor must force this to False
        "source_url": DOC.url,
        "rules": rules,
        "unstructured_clauses": clauses or [],
        "documents_required": ["Aadhaar"],
        "apply_url": "https://example.gov.in/apply",
    }


class FakeLLM:
    """Returns queued payloads in order, recording the prompts it received."""

    def __init__(self, payloads):
        self.payloads = list(payloads)
        self.prompts = []

    def invoke(self, prompt: str) -> dict:
        self.prompts.append(prompt)
        return self.payloads.pop(0)


GOOD_RULE = {
    "field": "age",
    "op": ">=",
    "value": 60,
    "source_quote": "The age of the applicant should be 60 years or above.",
}
BAD_RULE = {
    "field": "is_bpl",
    "op": "==",
    "value": True,
    "source_quote": "Applicant must own agricultural machinery.",
}


def test_extraction_returns_a_scheme():
    llm = FakeLLM([draft([GOOD_RULE])])
    result = extract_scheme(DOC, "test-scheme", llm=llm)
    assert isinstance(result, ExtractionResult)
    assert [r.field for r in result.scheme.rules] == ["age"]


def test_extraction_always_marks_the_scheme_unverified():
    llm = FakeLLM([draft([GOOD_RULE])])
    result = extract_scheme(DOC, "test-scheme", llm=llm)
    assert result.scheme.verified is False


def test_ungrounded_rule_is_dropped_after_a_retry():
    llm = FakeLLM([draft([GOOD_RULE, BAD_RULE]), draft([GOOD_RULE, BAD_RULE])])
    result = extract_scheme(DOC, "test-scheme", llm=llm)
    assert [r.field for r in result.scheme.rules] == ["age"]
    assert len(result.dropped_rules) == 1
    assert result.dropped_rules[0]["field"] == "is_bpl"
    assert result.retried is True


def test_retry_prompt_names_the_ungrounded_quote():
    llm = FakeLLM([draft([GOOD_RULE, BAD_RULE]), draft([GOOD_RULE])])
    extract_scheme(DOC, "test-scheme", llm=llm)
    assert len(llm.prompts) == 2
    assert "Applicant must own agricultural machinery." in llm.prompts[1]


def test_a_corrected_retry_keeps_both_rules():
    corrected = {
        "field": "is_bpl",
        "op": "==",
        "value": True,
        "source_quote": "The applicant must belong to a Below Poverty Line (BPL) family.",
    }
    llm = FakeLLM([draft([GOOD_RULE, BAD_RULE]), draft([GOOD_RULE, corrected])])
    result = extract_scheme(DOC, "test-scheme", llm=llm)
    assert {r.field for r in result.scheme.rules} == {"age", "is_bpl"}
    assert result.dropped_rules == []


def test_no_retry_when_everything_is_grounded():
    llm = FakeLLM([draft([GOOD_RULE])])
    result = extract_scheme(DOC, "test-scheme", llm=llm)
    assert result.retried is False
    assert len(llm.prompts) == 1


def test_scheme_id_is_forced_to_the_requested_value():
    llm = FakeLLM([draft([GOOD_RULE])])
    result = extract_scheme(DOC, "ignoaps", llm=llm)
    assert result.scheme.scheme_id == "ignoaps"


def test_source_url_is_forced_to_the_fetched_document():
    payload = draft([GOOD_RULE])
    payload["source_url"] = "https://wrong.example.com"
    llm = FakeLLM([payload])
    result = extract_scheme(DOC, "test-scheme", llm=llm)
    assert result.scheme.source_url == DOC.url


def test_prompt_includes_the_document_text_and_vocabularies():
    llm = FakeLLM([draft([GOOD_RULE])])
    extract_scheme(DOC, "test-scheme", llm=llm)
    prompt = llm.prompts[0]
    assert DOC.text in prompt
    assert "farmer" in prompt  # occupation vocabulary is offered to the model


def test_rule_violating_the_schema_is_dropped_not_raised():
    """A bad field name must not abort the whole extraction."""
    bad_field = {
        "field": "favourite_colour",
        "op": "==",
        "value": "blue",
        "source_quote": "The age of the applicant should be 60 years or above.",
    }
    # The retry returns the same bad rule, so it is dropped for good.
    # dropped_rules always reflects the FINAL attempt, not earlier ones.
    llm = FakeLLM([draft([GOOD_RULE, bad_field]), draft([GOOD_RULE, bad_field])])
    result = extract_scheme(DOC, "test-scheme", llm=llm)
    assert [r.field for r in result.scheme.rules] == ["age"]
    assert any(d["field"] == "favourite_colour" for d in result.dropped_rules)


def test_rule_violating_the_vocabulary_is_dropped_not_raised():
    """Task 1's vocabulary constraint must degrade gracefully during extraction."""
    bad_value = {
        "field": "occupation",
        "op": "in",
        "value": ["cultivator"],
        "source_quote": "The age of the applicant should be 60 years or above.",
    }
    llm = FakeLLM([draft([GOOD_RULE, bad_value]), draft([GOOD_RULE, bad_value])])
    result = extract_scheme(DOC, "test-scheme", llm=llm)
    assert [r.field for r in result.scheme.rules] == ["age"]
    assert any(d["field"] == "occupation" for d in result.dropped_rules)


def test_dropped_rules_record_why():
    llm = FakeLLM([draft([GOOD_RULE, BAD_RULE]), draft([GOOD_RULE, BAD_RULE])])
    result = extract_scheme(DOC, "test-scheme", llm=llm)
    assert "not found in document" in result.dropped_rules[0]["reason"]


class _Resp:
    def __init__(self, content):
        self.content = content


def test_response_text_handles_a_plain_string():
    from scheme_assistant.ingest.extract import response_text

    assert response_text(_Resp("  hello  ")) == "hello"


def test_response_text_joins_content_blocks():
    """Newer langchain returns a list of blocks, not a string."""
    from scheme_assistant.ingest.extract import response_text

    assert response_text(_Resp([{"type": "text", "text": '{"a":'}, {"text": " 1}"}])) == '{"a": 1}'


def test_response_text_handles_a_list_of_bare_strings():
    from scheme_assistant.ingest.extract import response_text

    assert response_text(_Resp(["ab", "cd"])) == "abcd"


def test_response_text_ignores_non_text_blocks():
    from scheme_assistant.ingest.extract import response_text

    blocks = [{"type": "thinking", "thinking": "hmm"}, {"type": "text", "text": "real"}]
    assert response_text(_Resp(blocks)) == "real"


def test_strip_code_fence_removes_json_fence():
    from scheme_assistant.ingest.extract import strip_code_fence

    assert strip_code_fence('```json\n{"a": 1}\n```') == '{"a": 1}'


def test_strip_code_fence_removes_bare_fence():
    from scheme_assistant.ingest.extract import strip_code_fence

    assert strip_code_fence('```\n{"a": 1}\n```') == '{"a": 1}'


def test_strip_code_fence_leaves_unfenced_json_alone():
    from scheme_assistant.ingest.extract import strip_code_fence

    assert strip_code_fence('{"a": 1}') == '{"a": 1}'


def test_uppercase_enum_value_is_normalised_not_dropped():
    """The model emits 'SC'; the profile Literal wants 'sc'.

    Dropping a correct rule over letter case is pure recall loss.
    """
    upper = {
        "field": "category",
        "op": "==",
        "value": "SC",
        "source_quote": "The age of the applicant should be 60 years or above.",
    }
    llm = FakeLLM([draft([GOOD_RULE, upper])])
    result = extract_scheme(DOC, "test-scheme", llm=llm)
    assert result.dropped_rules == []
    assert {r.field for r in result.scheme.rules} == {"age", "category"}
    assert next(r for r in result.scheme.rules if r.field == "category").value == "sc"


def test_uppercase_values_inside_a_list_are_normalised():
    upper = {
        "field": "occupation",
        "op": "in",
        "value": ["Farmer", "STUDENT"],
        "source_quote": "The age of the applicant should be 60 years or above.",
    }
    llm = FakeLLM([draft([GOOD_RULE, upper])])
    result = extract_scheme(DOC, "test-scheme", llm=llm)
    assert result.dropped_rules == []
    assert next(r for r in result.scheme.rules if r.field == "occupation").value == [
        "farmer",
        "student",
    ]


def test_non_string_values_are_left_alone():
    llm = FakeLLM([draft([GOOD_RULE])])
    result = extract_scheme(DOC, "test-scheme", llm=llm)
    assert next(r for r in result.scheme.rules if r.field == "age").value == 60


class _Exhausted(Exception):
    pass


def test_rotation_falls_through_to_the_next_model_on_quota_exhaustion():
    """Free-tier quota is 20/day PER MODEL, so one model cannot finish Task 7."""
    from scheme_assistant.ingest.extract import rotating_invoke

    tried = []

    def call(model, prompt):
        tried.append(model)
        if model in {"a", "b"}:
            raise _Exhausted("429 RESOURCE_EXHAUSTED")
        return "done"

    assert rotating_invoke(["a", "b", "c"], "p", call) == "done"
    assert tried == ["a", "b", "c"]


def test_rotation_stops_at_the_first_model_that_works():
    from scheme_assistant.ingest.extract import rotating_invoke

    tried = []

    def call(model, prompt):
        tried.append(model)
        return "ok"

    assert rotating_invoke(["a", "b"], "p", call) == "ok"
    assert tried == ["a"]


def test_rotation_raises_when_every_model_is_exhausted():
    import pytest

    from scheme_assistant.ingest.extract import AllModelsExhausted, rotating_invoke

    def call(model, prompt):
        raise _Exhausted("429 RESOURCE_EXHAUSTED")

    with pytest.raises(AllModelsExhausted, match="a, b"):
        rotating_invoke(["a", "b"], "p", call)


def test_rotation_reraises_a_non_quota_error_immediately():
    import pytest

    from scheme_assistant.ingest.extract import rotating_invoke

    tried = []

    def call(model, prompt):
        tried.append(model)
        raise ValueError("malformed request")

    with pytest.raises(ValueError, match="malformed"):
        rotating_invoke(["a", "b"], "p", call)
    assert tried == ["a"], "a real error must not burn the other models"


def test_contradictory_rules_are_dropped_not_raised():
    """PM Vishwakarma proposed occupation == artisan AND == self_employed.

    Constructing that Scheme now raises, so extraction must strip the
    conflicting field rather than lose the whole scheme.
    """
    a = {
        "field": "occupation",
        "op": "==",
        "value": "artisan",
        "source_quote": "The age of the applicant should be 60 years or above.",
    }
    b = {
        "field": "occupation",
        "op": "==",
        "value": "self_employed",
        "source_quote": "The age of the applicant should be 60 years or above.",
    }
    llm = FakeLLM([draft([GOOD_RULE, a, b]), draft([GOOD_RULE, a, b])])
    result = extract_scheme(DOC, "test-scheme", llm=llm)
    assert [r.field for r in result.scheme.rules] == ["age"]
    dropped_fields = [d.get("field") for d in result.dropped_rules]
    assert dropped_fields.count("occupation") == 2
    assert any("satisf" in d["reason"] for d in result.dropped_rules)


def test_a_valid_age_band_is_not_treated_as_contradictory():
    lo = {
        "field": "age",
        "op": ">=",
        "value": 18,
        "source_quote": "The age of the applicant should be 60 years or above.",
    }
    hi = {
        "field": "age",
        "op": "<=",
        "value": 40,
        "source_quote": "The age of the applicant should be 60 years or above.",
    }
    llm = FakeLLM([draft([lo, hi])])
    result = extract_scheme(DOC, "test-scheme", llm=llm)
    assert len(result.scheme.rules) == 2
    assert result.dropped_rules == []


def test_prompt_tells_the_model_to_route_disjunctions_to_clauses():
    llm = FakeLLM([draft([GOOD_RULE])])
    extract_scheme(DOC, "test-scheme", llm=llm)
    prompt = llm.prompts[0].lower()
    assert "or" in prompt and "unstructured_clauses" in prompt
    assert "and" in prompt
