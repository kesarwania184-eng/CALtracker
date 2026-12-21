from typing import Optional
from pydantic import BaseModel, Field, field_validator

MAX_INGREDIENTS = 60
MAX_TEXT = 4000
MAX_GRAMS = 100_000
MAX_SERVINGS = 100


class IngredientInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    quantity: float = Field(gt=0, le=MAX_GRAMS)
    unit: str = Field(default="g", max_length=20)
    prep_note: Optional[str] = Field(default=None, max_length=80)

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Ingredient name cannot be blank.")
        return v


NUTRIENT_KEYS = ("kcal", "protein_g", "carbs_g", "fat_g", "fiber_g")


class Adjustment(BaseModel):
    """AI-proposed cooking effect, applied by the backend as fixed multipliers."""
    ingredient: str = Field(min_length=1, max_length=120)
    retention: dict[str, float] = Field(default_factory=dict)
    # Share of this ingredient that ends up in the dish that is eaten (0 to 1). Use it for frying oil left in the
    # pan, drained cooking water, discarded marinade. 1 means all of it is eaten.
    consumed_fraction: float = Field(default=1.0, ge=0, le=1)
    note: Optional[str] = Field(default=None, max_length=200)

    @field_validator("retention")
    @classmethod
    def check_retention(cls, v: dict[str, float]) -> dict[str, float]:
        for k, f in v.items():
            if k not in NUTRIENT_KEYS:
                raise ValueError(f"Unknown nutrient '{k}'.")
            if not 0 <= f <= 1.5:
                raise ValueError("Retention factors must be between 0 and 1.5.")
        return v


class CustomIngredient(BaseModel):
    """A value the user accepted (e.g. from an AI web lookup). Always reported as unverified."""
    name: str = Field(min_length=1, max_length=120)
    per_100g: dict[str, float]
    source_url: Optional[str] = Field(default=None, max_length=500)

    @field_validator("per_100g")
    @classmethod
    def check_values(cls, v: dict[str, float]) -> dict[str, float]:
        if set(v) != set(NUTRIENT_KEYS):
            raise ValueError("Provide all five nutrients per 100 g.")
        for k, x in v.items():
            if not 0 <= x <= (900 if k == "kcal" else 100):
                raise ValueError(f"{k} is outside a plausible range per 100 g.")
        return v


class AnalyzeRequest(BaseModel):
    recipe_name: Optional[str] = Field(default=None, max_length=120)
    servings: int = Field(ge=1, le=MAX_SERVINGS)
    ingredients: list[IngredientInput] = Field(min_length=1, max_length=MAX_INGREDIENTS)
    adjustments: list[Adjustment] = Field(default_factory=list, max_length=MAX_INGREDIENTS)
    custom_ingredients: list[CustomIngredient] = Field(default_factory=list, max_length=20)
    compare_dish_id: Optional[str] = Field(default=None, max_length=80)
    # Weight of the whole finished dish in grams (weigh the pot's contents after cooking). Optional.
    final_weight_g: Optional[float] = Field(default=None, gt=0, le=MAX_GRAMS)


class ParseRequest(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_TEXT)


class ParsedCandidate(BaseModel):
    name: str
    quantity: Optional[float] = None
    unit: Optional[str] = None
    prep_note: Optional[str] = None
    original: str
    issue: Optional[str] = None


class ParseResponse(BaseModel):
    candidates: list[ParsedCandidate]
    unparsed_lines: list[str]
    parser: str
