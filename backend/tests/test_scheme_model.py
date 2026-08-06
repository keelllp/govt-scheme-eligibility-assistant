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


def test_rule_rejects_value_whose_type_mismatches_the_field():
    """A stringified rupee amount would raise TypeError at comparison time."""
    with pytest.raises(ValidationError, match="incompatible with the type of"):
        Rule(field="annual_household_income", op="<=", value="250000", source_quote="q")


def test_rule_rejects_string_value_for_int_equality():
    with pytest.raises(ValidationError, match="incompatible with the type of"):
        Rule(field="age", op="==", value="18", source_quote="q")


def test_rule_rejects_value_outside_a_literal_field():
    with pytest.raises(ValidationError, match="incompatible with the type of"):
        Rule(field="category", op="==", value="brahmin", source_quote="q")


def test_rule_rejects_ordering_operator_on_a_non_numeric_field():
    with pytest.raises(ValidationError, match="needs a numeric field"):
        Rule(field="state", op=">=", value=18, source_quote="q")


def test_rule_rejects_ordering_operator_on_a_boolean_field():
    with pytest.raises(ValidationError, match="needs a numeric field"):
        Rule(field="is_income_tax_payer", op=">", value=0, source_quote="q")


def test_rule_rejects_scalar_value_for_membership_operator():
    """'in' against a string would silently become a substring test."""
    with pytest.raises(ValidationError, match="needs a list of values"):
        Rule(field="occupation", op="in", value="dairy farmer", source_quote="q")


def test_rule_rejects_non_iterable_value_for_membership_operator():
    with pytest.raises(ValidationError, match="needs a list of values"):
        Rule(field="age", op="in", value=40, source_quote="q")


def test_rule_rejects_empty_membership_list():
    with pytest.raises(ValidationError, match="must not be empty"):
        Rule(field="occupation", op="in", value=[], source_quote="q")


def test_rule_rejects_membership_element_of_the_wrong_type():
    with pytest.raises(ValidationError, match="incompatible with the type of"):
        Rule(field="ration_card", op="not_in", value=["bpl", "platinum"], source_quote="q")


def test_rule_accepts_an_integer_threshold_for_a_float_field():
    rule = Rule(field="land_holding_ha", op=">", value=0, source_quote="q")
    assert rule.value == 0


def test_rule_accepts_a_boolean_value_for_a_boolean_field():
    rule = Rule(field="is_income_tax_payer", op="==", value=False, source_quote="q")
    assert rule.value is False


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
