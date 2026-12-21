"""Convert indian_food_nutrition_dataset.csv (per-serving dishes) into data/dishes.json.

Run from the backend folder:  python -m tools.import_dishes
Only rows with a gram serving size are kept (ml servings would need a density, so they are skipped and reported).
Fiber is not in the source file, so it is stored as null, never as zero.
"""
import csv
import json
import re
from datetime import date
from pathlib import Path

SRC = Path("data/source/indian_food_nutrition_dataset.csv")
OUT = Path("data/dishes.json")
SOURCE = "indian_food_nutrition_dataset.csv from a Kaggle dataset (title, author and license not yet recorded); values look rounded/approximate"


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def read_rows(path: Path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        header = next(reader)
        for line in reader:
            if len(line) == len(header) + 1:  # unquoted comma inside the name, e.g. "Rice (White, Cooked)"
                line = [line[0] + "," + line[1]] + line[2:]
            if len(line) == len(header):
                yield dict(zip(header, line))


def main() -> None:
    dishes, skipped, seen = [], [], set()
    for r in read_rows(SRC):
        name = r["Food Name"].strip()
        m = re.search(r"\((\d+(?:\.\d+)?)\s*(g|ml)\)", r["Serving Size"])
        if not m or m.group(2) != "g":
            skipped.append((name, f"serving '{r['Serving Size']}' is not in grams"))
            continue
        try:
            vals = {"kcal": float(r["Calories (kcal)"]), "protein_g": float(r["Protein (g)"]),
                    "carbs_g": float(r["Carbohydrates (g)"]), "fat_g": float(r["Fats (g)"])}
        except ValueError:
            skipped.append((name, "non-numeric nutrient value"))
            continue
        grams = float(m.group(1))
        did = slug(name)
        if did in seen or grams <= 0 or any(v < 0 for v in vals.values()):
            skipped.append((name, "duplicate id or invalid number"))
            continue
        seen.add(did)
        dishes.append({
            "id": did, "name": name, "category": r["Category"].strip(), "diet": r["Dietary Preference"].strip(),
            "serving": r["Serving Size"].strip(), "serving_grams": grams,
            "per_serving": {**vals, "fiber_g": None},
            "per_100g": {k: round(v * 100 / grams, 1) for k, v in vals.items()} | {"fiber_g": None},
            "source": SOURCE,
        })
    data = {"dataset_version": "dishes-0.1", "updated": date.today().isoformat(),
            "notice": "Typical per-serving values for finished dishes. Approximate; fiber not available.", "dishes": dishes}
    OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {len(dishes)} dishes to {OUT}. Skipped {len(skipped)}:")
    for n, why in skipped:
        print(f"  {n}: {why}")


if __name__ == "__main__":
    main()
