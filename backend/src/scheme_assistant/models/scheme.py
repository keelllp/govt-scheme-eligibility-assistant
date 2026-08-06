"""Scheme and rule definitions.

Every rule carries the sentence from the official document that justifies
it. No eligibility claim reaches the user without attribution, so
source_quote is required and must be non-empty.
"""

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from scheme_assistant.models.profile import UserProfile

Operator = Literal["==", "!=", "<", "<=", ">", ">=", "in", "not_in"]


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
