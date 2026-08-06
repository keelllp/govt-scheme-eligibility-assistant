"""The progressively-filled user profile.

Every field starts as None. The agent fills fields as the conversation
proceeds; the engine treats None as UNKNOWN rather than as a failure.

Aadhaar and bank-account status are deliberately absent: they gate
applying for a scheme, not qualifying for one, and belong in the output
checklist instead.
"""

from typing import Literal

from pydantic import BaseModel

Gender = Literal["male", "female", "other"]
Residence = Literal["rural", "urban"]
Category = Literal["general", "obc", "sc", "st", "ews"]
RationCard = Literal["apl", "bpl", "antyodaya", "none"]


class UserProfile(BaseModel):
    age: int | None = None
    gender: Gender | None = None
    state: str | None = None
    residence: Residence | None = None
    category: Category | None = None
    annual_household_income: int | None = None  # rupees, integer only
    occupation: str | None = None
    land_holding_ha: float | None = None
    education_level: str | None = None
    family_size: int | None = None
    ration_card: RationCard | None = None
    is_bpl: bool | None = None  # on the state's Below Poverty Line list
    disability_pct: int | None = None
    is_income_tax_payer: bool | None = None
    is_government_employee: bool | None = None
