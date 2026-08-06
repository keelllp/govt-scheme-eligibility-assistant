import pytest
from pydantic import ValidationError

from scheme_assistant.models.scheme import Rule, Scheme


def test_rule_parses_valid_field():
    rule = Rule(field="age", op=">=", value=18, source_quote="Applicant must be 18 or above")
    assert rule.field == "age"
    assert rule.op == ">="
    assert rule.value == 18


def test_rule_rejects_field_not_on_profile():
    with pytest.raises(ValidationError, match="not a UserProfile field"):
        Rule(field="favourite_colour", op="==", value="blue", source_quote="q")


def test_rule_rejects_unknown_operator():
    with pytest.raises(ValidationError):
        Rule(field="age", op="~=", value=18, source_quote="q")


def test_rule_requires_non_empty_source_quote():
    with pytest.raises(ValidationError):
        Rule(field="age", op=">=", value=18, source_quote="")


def test_scheme_parses_full_record():
    scheme = Scheme.model_validate(
        {
            "scheme_id": "pm-kisan",
            "name": {"en": "PM-KISAN", "hi": "पीएम-किसान"},
            "ministry": "Agriculture & Farmers Welfare",
            "benefit": "₹6,000/year in three instalments",
            "verified": True,
            "source_url": "https://pmkisan.gov.in/",
            "rules": [
                {
                    "field": "occupation",
                    "op": "in",
                    "value": ["farmer"],
                    "source_quote": "All landholding farmer families",
                }
            ],
            "unstructured_clauses": ["Institutional landholders are excluded"],
            "documents_required": ["Aadhaar", "land records"],
            "apply_url": "https://pmkisan.gov.in/registration",
        }
    )
    assert scheme.scheme_id == "pm-kisan"
    assert scheme.verified is True
    assert len(scheme.rules) == 1
    assert scheme.name["hi"] == "पीएम-किसान"


def test_scheme_requires_english_name():
    with pytest.raises(ValidationError, match="must include an 'en' key"):
        Scheme.model_validate(
            {
                "scheme_id": "x",
                "name": {"hi": "एक्स"},
                "ministry": "M",
                "benefit": "B",
                "verified": False,
                "source_url": "https://example.gov.in",
                "rules": [],
                "unstructured_clauses": [],
                "documents_required": [],
                "apply_url": "https://example.gov.in/apply",
            }
        )
