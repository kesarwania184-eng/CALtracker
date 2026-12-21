import json
import os
from functools import lru_cache
from pathlib import Path

DATA_PATH = Path(os.getenv("NUTRAFUEL_DATA_PATH") or Path(__file__).resolve().parent.parent / "data" / "ingredients.json")
NUTRIENTS = ("kcal", "protein_g", "carbs_g", "fat_g", "fiber_g")


@lru_cache(maxsize=1)
def load_dataset() -> dict:
    with open(DATA_PATH, encoding="utf-8") as f:
        return json.load(f)
