"""Reference dishes for sanity-checking a recipe. Pure lookups and arithmetic; no AI."""
import json
from functools import lru_cache
from pathlib import Path

DISH_PATH = Path(__file__).resolve().parent.parent / "data" / "dishes.json"
ROWS = [("kcal", "Energy", "kcal"), ("protein_g", "Protein", "g"), ("carbs_g", "Carbs", "g"), ("fat_g", "Fat", "g"), ("fiber_g", "Fiber", "g")]


@lru_cache(maxsize=1)
def load_dishes() -> dict:
    with open(DISH_PATH, encoding="utf-8") as f:
        return json.load(f)


def get_dish(dish_id: str) -> dict | None:
    return next((d for d in load_dishes()["dishes"] if d["id"] == dish_id), None)


def list_dishes() -> list[dict]:
    return [{"id": d["id"], "name": d["name"], "category": d["category"], "serving": d["serving"]} for d in load_dishes()["dishes"]]


def compare(per_serving: dict, dish: dict) -> dict:
    rows = []
    for key, label, unit in ROWS:
        yours, theirs = per_serving[key], dish["per_serving"].get(key)
        diff = ((yours - theirs) / theirs * 100) if theirs else None
        rows.append({"key": key, "label": label, "unit": unit, "yours": yours, "dish": theirs, "diff_pct": diff})
    return {
        "dish": {"id": dish["id"], "name": dish["name"], "serving": dish["serving"], "serving_grams": dish["serving_grams"], "source": dish["source"]},
        "rows": rows,
        "notes": [
            "Your numbers are per serving of your recipe's raw ingredients; the dish is one typical serving as listed.",
            "Differences of 10-30% are normal. Serving sizes, oil and recipes vary.",
            "Fiber isn't available in the dish data, so it can't be compared.",
        ],
    }
