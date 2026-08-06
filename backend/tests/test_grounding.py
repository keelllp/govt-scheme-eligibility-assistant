from scheme_assistant.ingest.grounding import (
    is_grounded,
    normalise,
    quote_context,
    ungrounded_rules,
)
from scheme_assistant.models.scheme import Rule, Scheme

DOC = (
    "Eligibility criteria for the scheme. The age of the applicant (male or female) "
    "should be 60 years or above. The applicant must belong to a Below Poverty Line "
    "(BPL) family according to the criteria prescribed by the Government of India. "
    "Income should not exceed Rs. 2,50,000/- per annum."
)


def make_scheme(rules) -> Scheme:
    return Scheme(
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


def test_exact_quote_is_grounded():
    assert is_grounded("should be 60 years or above", DOC)


def test_whitespace_differences_do_not_matter():
    assert is_grounded("should be 60   years\nor above", DOC)


def test_case_differences_do_not_matter():
    assert is_grounded("SHOULD BE 60 YEARS OR ABOVE", DOC)


def test_curly_quotes_and_dashes_are_folded():
    doc = "The applicant’s household must be below the poverty line — as prescribed."
    quote = "The applicant's household must be below the poverty line - as prescribed."
    # Guard: if an editor ever normalises the fixture, this test would pass vacuously.
    assert chr(0x2019) in doc and chr(0x2014) in doc, "fixture lost its special characters"
    assert is_grounded(quote, doc)


def test_non_breaking_spaces_are_folded():
    """Government pages routinely emit &nbsp; between figures."""
    doc = "Income should not exceed Rs. 2,50,000 per annum."
    assert chr(0x00A0) in doc, "fixture lost its non-breaking space"
    assert is_grounded("Income should not exceed Rs. 2,50,000 per annum.", doc)


def test_invented_quote_is_not_grounded():
    assert not is_grounded("Applicant must be studying at a post-matriculation stage.", DOC)


def test_paraphrase_is_not_grounded():
    """Close is not good enough - the quote must be verbatim."""
    assert not is_grounded("The applicant should be aged 60 or more", DOC)


def test_empty_quote_is_not_grounded():
    assert not is_grounded("", DOC)


def test_whitespace_only_quote_is_not_grounded():
    assert not is_grounded("   \n  ", DOC)


def test_normalise_collapses_whitespace_and_casefolds():
    assert normalise("  Hello   WORLD\n") == "hello world"


def test_ungrounded_rules_reports_only_the_bad_ones():
    scheme = make_scheme(
        [
            Rule(field="age", op=">=", value=60, source_quote="should be 60 years or above"),
            Rule(field="is_bpl", op="==", value=True, source_quote="Applicant must own a tractor."),
        ]
    )
    bad = ungrounded_rules(scheme, DOC)
    assert [r.field for r in bad] == ["is_bpl"]


def test_ungrounded_rules_returns_empty_when_all_are_grounded():
    scheme = make_scheme(
        [Rule(field="age", op=">=", value=60, source_quote="should be 60 years or above")]
    )
    assert ungrounded_rules(scheme, DOC) == []


def test_quote_context_returns_surrounding_text():
    context = quote_context("should be 60 years or above", DOC, window=30)
    assert "should be 60 years or above" in context.lower()
    assert len(context) > len("should be 60 years or above")


def test_quote_context_is_empty_for_an_ungrounded_quote():
    assert quote_context("Applicant must own a tractor.", DOC) == ""


def test_catches_the_plan_1_invented_quote():
    """Regression: this exact quote was committed in Plan 1 and appears in no source."""
    real_source = (
        "Only those candidates who belong to Scheduled Castes so specified in relation "
        "to the State/Union Territory to which the applicant actually belongs, and who "
        "have passed the Matriculation or Higher Secondary or any higher examination of "
        "a recognised University or Board of Secondary Education, will be eligible."
    )
    assert not is_grounded("Applicant must be studying at a post-matriculation stage.", real_source)
    assert is_grounded("have passed the Matriculation or Higher Secondary", real_source)
