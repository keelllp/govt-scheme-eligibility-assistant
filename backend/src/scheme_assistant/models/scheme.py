"""Scheme and rule definitions.

Every rule carries the sentence from the official document that justifies
it. No eligibility claim reaches the user without attribution, so
source_quote is required and must be non-empty.

Rule values are checked against the type of the profile field they name.
An extracted rule such as {"field": "annual_household_income", "op": "<=",
"value": "250000"} would otherwise load happily and then raise TypeError
mid-conversation, and {"op": "in", "value": "farmer"} would silently
degrade into a substring test. Both are caught here, at load time,
where the offending file can be named.
"""

from functools import cache, reduce
from types import NoneType
from typing import Any, Literal, get_args

from pydantic import (
    BaseModel,
    Field,
    TypeAdapter,
    ValidationError,
    field_validator,
    model_validator,
)

from scheme_assistant.models.consistency import unsatisfiable_fields
from scheme_assistant.models.profile import UserProfile
from scheme_assistant.models.vocabulary import VOCABULARIES

Operator = Literal["==", "!=", "<", "<=", ">", ">=", "in", "not_in"]

MEMBERSHIP_OPS = frozenset({"in", "not_in"})
ORDERING_OPS = frozenset({"<", "<=", ">", ">="})
NUMERIC_TYPES = frozenset({int, float})


@cache
def field_type(field_name: str) -> Any:
    """The profile field's declared type with the None arm stripped off."""
    annotation = UserProfile.model_fields[field_name].annotation
    args = [arg for arg in get_args(annotation) if arg is not NoneType]
    if not args:
        return annotation
    return reduce(lambda left, right: left | right, args)


@cache
def field_adapter(field_name: str) -> TypeAdapter[Any]:
    return TypeAdapter(field_type(field_name))


class Rule(BaseModel):
    field: str
    op: Operator
    value: Any
    source_quote: str = Field(min_length=1)

    @field_validator("field")
    @classmethod
    def field_must_exist_on_profile(cls, v: str) -> str:
        if v not in UserProfile.model_fields:
            raise ValueError(f"{v!r} is not a UserProfile field")
        return v

    @model_validator(mode="after")
    def value_must_suit_field_and_operator(self) -> "Rule":
        if self.op in MEMBERSHIP_OPS:
            if not isinstance(self.value, list | tuple):
                raise ValueError(
                    f"{self.op!r} needs a list of values, got {type(self.value).__name__}"
                )
            if not self.value:
                raise ValueError(f"the value list for {self.op!r} must not be empty")
            candidates = list(self.value)
        else:
            if self.op in ORDERING_OPS and field_type(self.field) not in NUMERIC_TYPES:
                raise ValueError(
                    f"{self.op!r} needs a numeric field, but {self.field!r} is not numeric"
                )
            candidates = [self.value]

        adapter = field_adapter(self.field)
        for candidate in candidates:
            try:
                adapter.validate_python(candidate, strict=True)
            except ValidationError as exc:
                raise ValueError(
                    f"{candidate!r} is incompatible with the type of {self.field!r}"
                ) from exc

        allowed = VOCABULARIES.get(self.field)
        if allowed is not None:
            for candidate in candidates:
                if isinstance(candidate, str) and candidate not in allowed:
                    raise ValueError(f"{candidate!r} is not a recognised {self.field}")
        return self


class Scheme(BaseModel):
    scheme_id: str = Field(min_length=1)
    name: dict[str, str]
    ministry: str
    benefit: str
    verified: bool
    source_url: str
    rules: list[Rule]
    unstructured_clauses: list[str]
    documents_required: list[str]
    apply_url: str

    @field_validator("name")
    @classmethod
    def name_must_have_english(cls, v: dict[str, str]) -> dict[str, str]:
        if "en" not in v:
            raise ValueError("name must include an 'en' key")
        return v

    @model_validator(mode="after")
    def rules_must_be_satisfiable(self) -> "Scheme":
        """Reject a rule set no profile could ever satisfy.

        The engine ANDs every rule, so a contradiction makes the scheme
        match nobody while looking perfectly healthy.
        """
        conflicts = unsatisfiable_fields(self.rules)
        if conflicts:
            detail = "; ".join(f"{field}: {reason}" for field, reason in sorted(conflicts.items()))
            raise ValueError(f"rules can never be satisfied - {detail}")
        return self
