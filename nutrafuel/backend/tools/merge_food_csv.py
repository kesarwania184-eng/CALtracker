"""Merge the per-100 g 'food.csv' (Food_items, Calories, Fats, Proteins, Carbohydrates, Fibre)
into the starter foods CSV, writing data/foods.csv in the importer's format.

Run from the backend folder:  python -m tools.merge_food_csv
Rows are skipped (and reported) when they fail basic checks; nothing is invented or filled in.
"""
import csv
import re
from pathlib import Path

SRC = Path("data/source/food.csv")
STARTER = Path("data/foods_starter.csv")
OUT = Path("data/foods.csv")
SOURCE = "food.csv from a Kaggle dataset (title, author and license not yet recorded); per 100 g"
SKIP = {"goat meat": "carbohydrates 57 g is impossible for meat; likely a data-entry error"}
# Where the starter food is a different variant, add the user's row separately instead of overwriting.
SEPARATE = {"milk": "milk (food.csv, type not stated)"}
# Spelling fixes: the corrected name becomes canonical and the original spelling is kept as an alias.
FIX_NAMES = {"brocolli": "broccoli", "quninoa": "quinoa", "chappati": "chapati", "peproni pizza": "pepperoni pizza",
             "macroni n cheese": "macaroni and cheese", "bhaji pav": "pav bhaji", "pop corn": "popcorn"}
EXTRA_ALIASES = {"chapati": "roti"}
COLS = ["id", "name", "aliases", "prep", "kcal", "protein_g", "carbs_g", "fat_g", "fiber_g", "unit_grams", "source"]


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def keys(name: str) -> set[str]:
    k = re.sub(r"\s+", " ", name.strip().lower())
    return {k, k[:-1] if k.endswith("s") and not k.endswith("ss") else k}


def main() -> None:
    starter = list(csv.DictReader(open(STARTER, newline="", encoding="utf-8")))
    index = {}
    for r in starter:
        for k in [r["name"], *[a for a in r["aliases"].split(";") if a]]:
            index[re.sub(r"\s+", " ", k.strip().lower())] = r
    added, replaced, skipped = [], [], []
    for r in csv.DictReader(open(SRC, newline="", encoding="utf-8-sig")):
        name = r["Food_items"].strip()
        low = name.lower()
        if low in SKIP:
            skipped.append((name, SKIP[low]))
            continue
        vals = {"kcal": r["Calories"], "protein_g": r["Proteins"], "carbs_g": r["Carbohydrates"], "fat_g": r["Fats"], "fiber_g": r["Fibre"]}
        hit = next((index[k] for k in keys(name) if k in index), None)
        if hit and low in SEPARATE:
            name, low, hit = SEPARATE[low], SEPARATE[low], None
        if hit:
            old = (hit["kcal"], hit["protein_g"], hit["carbs_g"], hit["fat_g"], hit["fiber_g"])
            hit.update(vals)
            hit["source"] = SOURCE
            replaced.append((name, hit["id"], old, tuple(vals.values())))
        else:
            canon = FIX_NAMES.get(low, low)
            aliases = ";".join(a for a in [low if canon != low else "", EXTRA_ALIASES.get(canon, "")] if a)
            starter.append({"id": slug(canon), "name": canon, "aliases": aliases,
                            "prep": "cooked" if "cooked" in low else "unspecified", **vals, "unit_grams": "", "source": SOURCE})
            added.append(name)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        w.writerows(starter)
    print(f"Added {len(added)} foods, replaced starter values for {len(replaced)}, skipped {len(skipped)}.")
    for n, i, old, new in replaced:
        print(f"  REPLACED {i} (from '{n}'): kcal/P/C/F/fibre {old} -> {new}")
    for n, why in skipped:
        print(f"  SKIPPED  {n}: {why}")


if __name__ == "__main__":
    main()
