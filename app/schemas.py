"""Request/response models for the REST API, with input normalisation.

Allergens the catalogue does not track (e.g. "sesame") are kept, never
dropped: dropping one would hide a real allergy. Guardrails report them as
unverifiable so the agent can warn the user.
"""

import uuid
from typing import Optional

from pydantic import BaseModel, Field, field_validator

from app.constants import ALLERGENS, CITIES, DIETS, LOCALITIES

_DIET_ALIASES = {
    "vegetarian": "veg", "veg": "veg",
    "eggetarian": "eggetarian", "eggitarian": "eggetarian", "egg": "eggetarian",
    "jain": "jain",
    "nonveg": "nonveg", "non-veg": "nonveg", "non_veg": "nonveg", "non veg": "nonveg",
    "non-vegetarian": "nonveg", "nonvegetarian": "nonveg",
}
# "nuts" is ambiguous, so it maps to both nut allergens (the safe reading).
_ALLERGEN_ALIASES = {
    "nuts": ["peanut", "tree_nut"], "nut": ["peanut", "tree_nut"],
    "peanuts": ["peanut"], "groundnut": ["peanut"], "groundnuts": ["peanut"],
    "tree nut": ["tree_nut"], "tree nuts": ["tree_nut"], "tree-nut": ["tree_nut"], "treenut": ["tree_nut"],
    "cashew": ["tree_nut"], "almond": ["tree_nut"],
    "milk": ["dairy"], "lactose": ["dairy"],
    "wheat": ["gluten"],
    "eggs": ["egg"],
    "soya": ["soy"], "soybean": ["soy"],
    "prawn": ["shellfish"], "prawns": ["shellfish"], "shrimp": ["shellfish"], "crab": ["shellfish"],
}
_CITY_ALIASES = {"bangalore": "Bengaluru", "bombay": "Mumbai", "new delhi": "Delhi", "madras": "Chennai"}


def normalize_diet(value: str) -> str:
    diet = _DIET_ALIASES.get(value.strip().lower())
    if diet is None:
        raise ValueError(f"unknown diet {value!r}; expected one of {list(DIETS)}")
    return diet


def normalize_allergens(values: list[str]) -> list[str]:
    out: set[str] = set()
    for v in values:
        key = v.strip().lower()
        if key in ALLERGENS:
            out.add(key)
        elif key in _ALLERGEN_ALIASES:
            out.update(_ALLERGEN_ALIASES[key])
        elif key:
            out.add(key.replace(" ", "_"))
    return sorted(out)


def normalize_city(value: str) -> str:
    key = value.strip().lower()
    for city in CITIES:
        if city.lower() == key:
            return city
    if key in _CITY_ALIASES:
        return _CITY_ALIASES[key]
    raise ValueError(f"unknown city {value!r}; expected one of {list(CITIES)}")


class ProfileFields(BaseModel):
    diet: str
    allergens: list[str] = []
    city: str
    budget: Optional[int] = Field(default=None, ge=0)

    @field_validator("diet")
    @classmethod
    def _v_diet(cls, v: str) -> str:
        return normalize_diet(v)

    @field_validator("allergens")
    @classmethod
    def _v_allergens(cls, v: list[str]) -> list[str]:
        return normalize_allergens(v)

    @field_validator("city")
    @classmethod
    def _v_city(cls, v: str) -> str:
        return normalize_city(v)


class AddressIn(BaseModel):
    label: str = Field(min_length=1, max_length=40)
    locality: str
    address_text: str = Field(min_length=1, max_length=200)


class SignupIn(ProfileFields):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=72)
    name: Optional[str] = Field(default=None, max_length=80)
    address: AddressIn

    @field_validator("password")
    @classmethod
    def _password(cls, v: str) -> str:
        if len(v.encode()) > 72:  # bcrypt's limit is in bytes ("é" is 2); bcrypt 5 raises instead of truncating
            raise ValueError("password must be at most 72 bytes")
        return v

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.strip().lower()
        local, _, domain = v.partition("@")
        if not local or "." not in domain:
            raise ValueError("invalid email")
        return v


class LoginIn(BaseModel):
    email: str
    password: str


class EvalTokenIn(ProfileFields):
    """Contract: {"diet", "allergens", "city", "budget"} -> {"token"}."""


class ProfileUpdate(BaseModel):
    diet: Optional[str] = None
    allergens: Optional[list[str]] = None
    budget: Optional[int] = Field(default=None, ge=0)

    @field_validator("diet")
    @classmethod
    def _v_diet(cls, v: Optional[str]) -> Optional[str]:
        return None if v is None else normalize_diet(v)

    @field_validator("allergens")
    @classmethod
    def _v_allergens(cls, v: Optional[list[str]]) -> Optional[list[str]]:
        return None if v is None else normalize_allergens(v)


class TokenOut(BaseModel):
    token: str


class AddressOut(BaseModel):
    id: uuid.UUID
    label: str
    locality: str
    address_text: str
    lat: float
    lng: float
    is_default: bool


class MeOut(BaseModel):
    id: uuid.UUID
    email: Optional[str]
    name: Optional[str]
    diet: str
    allergens: list[str]
    city: str
    budget: Optional[int]
    addresses: list[AddressOut]


def locality_coords(city: str, locality: str) -> tuple[float, float]:
    try:
        return LOCALITIES[city][locality]
    except KeyError:
        raise ValueError(f"unknown locality {locality!r} for {city}; expected one of {list(LOCALITIES[city])}")
