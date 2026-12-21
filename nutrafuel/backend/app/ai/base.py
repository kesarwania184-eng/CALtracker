"""Provider-neutral AI interface. AI only PROPOSES; the backend validates and does all arithmetic."""
from typing import Optional, Protocol

from pydantic import BaseModel, Field, field_validator

from ..schemas import NUTRIENT_KEYS


class AIUnavailable(Exception):
    """Provider missing, failed, or returned unusable output."""


class CookingProposal(BaseModel):
    ingredient: str
    retention: dict[str, float] = Field(default_factory=dict)
    consumed_fraction: float = 1.0
    note: str = ""

    @field_validator("consumed_fraction")
    @classmethod
    def fraction(cls, v: float) -> float:
        return min(1.0, max(0.0, float(v)))

    @field_validator("retention")
    @classmethod
    def clamp(cls, v: dict[str, float]) -> dict[str, float]:
        return {k: float(f) for k, f in v.items() if k in NUTRIENT_KEYS and 0 <= float(f) <= 1.5}


class LookupCandidate(BaseModel):
    name: str
    per_100g: dict[str, float]
    source_url: Optional[str] = None
    note: str = ""
    verified: bool = False

    @field_validator("per_100g")
    @classmethod
    def plausible(cls, v: dict[str, float]) -> dict[str, float]:
        if set(v) != set(NUTRIENT_KEYS):
            raise ValueError("incomplete nutrients")
        for k, x in v.items():
            if not 0 <= float(x) <= (900 if k == "kcal" else 100):
                raise ValueError("implausible value")
        return {k: float(x) for k, x in v.items()}


class SwapIdea(BaseModel):
    original: str
    replacement: str
    reason: str = ""


class AIProvider(Protocol):
    name: str

    def cooking_assumptions(self, method: str, ingredients: list[dict]) -> list[CookingProposal]: ...
    def lookup_nutrition(self, ingredient: str) -> LookupCandidate: ...
    def suggest_swaps(self, ingredients: list[dict], goal: str) -> list[SwapIdea]: ...
