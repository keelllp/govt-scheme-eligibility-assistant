"""Canonical values for the profile's free-text fields.

Comparing free text against bare literals means 'farming' fails a rule
written as 'farmer', and because a failed rule short-circuits the scheme
no follow-up question can ever correct it. Fixing a vocabulary here gives
the extractor a target and gives the agent's intake something to map onto.
"""

OCCUPATIONS: frozenset[str] = frozenset(
    {
        "farmer",
        "agricultural_labourer",
        "student",
        "salaried",
        "self_employed",
        "business_owner",
        "artisan",
        "street_vendor",
        "labourer",
        "homemaker",
        "unemployed",
        "retired",
    }
)

# Ordered lowest to highest. Order is load-bearing: at_least() slices it.
EDUCATION_LEVELS: tuple[str, ...] = (
    "none",
    "primary",
    "middle",
    "matriculation",
    "higher_secondary",
    "diploma",
    "undergraduate",
    "postgraduate",
    "doctorate",
)

STATES: frozenset[str] = frozenset(
    {
        "andhra_pradesh",
        "arunachal_pradesh",
        "assam",
        "bihar",
        "chhattisgarh",
        "goa",
        "gujarat",
        "haryana",
        "himachal_pradesh",
        "jharkhand",
        "karnataka",
        "kerala",
        "madhya_pradesh",
        "maharashtra",
        "manipur",
        "meghalaya",
        "mizoram",
        "nagaland",
        "odisha",
        "punjab",
        "rajasthan",
        "sikkim",
        "tamil_nadu",
        "telangana",
        "tripura",
        "uttar_pradesh",
        "uttarakhand",
        "west_bengal",
        "andaman_and_nicobar_islands",
        "chandigarh",
        "dadra_and_nagar_haveli_and_daman_and_diu",
        "delhi",
        "jammu_and_kashmir",
        "ladakh",
        "lakshadweep",
        "puducherry",
    }
)

VOCABULARIES: dict[str, frozenset[str]] = {
    "occupation": OCCUPATIONS,
    "education_level": frozenset(EDUCATION_LEVELS),
    "state": STATES,
}


def at_least(level: str) -> list[str]:
    """Every education level at or above `level`, lowest first."""
    if level not in EDUCATION_LEVELS:
        raise ValueError(f"{level!r} is not an education level")
    return list(EDUCATION_LEVELS[EDUCATION_LEVELS.index(level) :])
