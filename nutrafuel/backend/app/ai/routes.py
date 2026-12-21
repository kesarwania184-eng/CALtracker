import logging
import os

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..calculator import to_grams
from ..data import NUTRIENTS, load_dataset
from ..matcher import build_index, resolve
from ..schemas import MAX_INGREDIENTS, IngredientInput
from .base import AIProvider, AIUnavailable
from .mock import MockProvider
from .openai_provider import OpenAIProvider

router = APIRouter()
log = logging.getLogger("nutrafuel.ai")
FRIENDLY = "The AI helper is unavailable right now. Try again, or enter the values yourself."


def provider_name() -> str:
    return os.getenv("AI_PROVIDER", "").lower() or ("openai" if os.getenv("OPENAI_API_KEY") else "mock")


def get_provider() -> AIProvider:
    choice = provider_name()
    try:
        return OpenAIProvider() if choice == "openai" else MockProvider()
    except AIUnavailable:
        raise HTTPException(503, "OpenAI is selected but OPENAI_API_KEY is not set on the server.")


class CookingReq(BaseModel):
    method: str = Field(min_length=1, max_length=60)
    ingredients: list[IngredientInput] = Field(min_length=1, max_length=MAX_INGREDIENTS)


class LookupReq(BaseModel):
    ingredient: str = Field(min_length=1, max_length=120)


class SwapReq(BaseModel):
    goal: str = Field(default="more protein and fiber", max_length=120)
    ingredients: list[IngredientInput] = Field(min_length=1, max_length=MAX_INGREDIENTS)


def _grams_for(i: IngredientInput, index: dict) -> float | None:
    _, item = resolve(i.name, index)
    return to_grams(i.quantity, i.unit, item)


def _names(items: list[IngredientInput]) -> list[dict]:
    index = build_index(load_dataset())
    return [{"name": i.name, "grams": _grams_for(i, index)} for i in items]


@router.post("/cooking-assumptions")
def cooking(req: CookingReq):
    p = get_provider()
    try:
        proposals = p.cooking_assumptions(req.method, _names(req.ingredients))
    except AIUnavailable as e:
        log.warning("AI call failed: %s", e)
        raise HTTPException(502, FRIENDLY)
    return {"provider": p.name, "label": "AI-proposed assumptions. Review before applying.", "proposals": proposals}


@router.post("/lookup")
def lookup(req: LookupReq):
    p = get_provider()
    try:
        cand = p.lookup_nutrition(req.ingredient)
    except AIUnavailable as e:
        log.warning("AI call failed: %s", e)
        raise HTTPException(502, FRIENDLY)
    return {"provider": p.name, "candidate": cand, "label": "Unverified. Check the source before accepting."}


@router.post("/suggest-swaps")
def swaps(req: SwapReq):
    p = get_provider()
    try:
        ideas = p.suggest_swaps(_names(req.ingredients), req.goal)
    except AIUnavailable as e:
        log.warning("AI call failed: %s", e)
        raise HTTPException(502, FRIENDLY)
    ds = load_dataset()
    index = build_index(ds)
    grams = {i.name.strip().lower(): _grams_for(i, index) for i in req.ingredients}
    out = []
    for idea in ideas:
        g = grams.get(idea.original.strip().lower())
        s_old, old = resolve(idea.original, index)
        s_new, new = resolve(idea.replacement, index)
        entry = {"original": idea.original, "replacement": idea.replacement, "reason": idea.reason, "grams": g, "comparable": False}
        if g and old and new:
            before = {n: old["per_100g"][n] * g / 100 for n in NUTRIENTS}
            after = {n: new["per_100g"][n] * g / 100 for n in NUTRIENTS}
            entry.update(comparable=True, before=before, after=after, delta={n: after[n] - before[n] for n in NUTRIENTS})
        else:
            entry["note"] = "Not in the reference dataset, so the effect can't be calculated yet. Look it up first."
        out.append(entry)
    return {"provider": p.name, "label": "AI ideas. Numbers below are calculated by the backend.", "swaps": out}
