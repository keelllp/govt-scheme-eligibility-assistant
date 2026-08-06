from scheme_assistant.models.profile import UserProfile


def test_empty_profile_has_all_fields_none():
    profile = UserProfile()
    assert all(getattr(profile, name) is None for name in UserProfile.model_fields)


def test_profile_exposes_expected_field_names():
    expected = {
        "age", "gender", "state", "residence", "category",
        "annual_household_income", "occupation", "land_holding_ha",
        "education_level", "family_size", "ration_card", "is_bpl",
        "disability_pct", "is_income_tax_payer", "is_government_employee",
    }
    assert set(UserProfile.model_fields) == expected


def test_profile_accepts_partial_data():
    profile = UserProfile(age=34, occupation="farmer")
    assert profile.age == 34
    assert profile.occupation == "farmer"
    assert profile.annual_household_income is None


def test_income_must_be_integer_rupees():
    profile = UserProfile(annual_household_income=250000)
    assert isinstance(profile.annual_household_income, int)


def test_rejects_unknown_category():
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        UserProfile(category="brahmin")
