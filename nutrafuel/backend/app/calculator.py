"""Pure, deterministic nutrition calculation. No AI, no I/O."""
from .data import NUTRIENTS
from .matcher import build_index, normalize, resolve, suggest

CALC_VERSION = "calc-1.2"

# A finished dish normally weighs between a fifth of and eight times the weight of its listed ingredients
# (frying and reducing lose water; rice, dal and pasta absorb it). Outside that, we warn but still calculate.
YIELD_WARN_LOW, YIELD_WARN_HIGH = 0.2, 8.0

# Mass units work for every ingredient. Household units only work where the
# ingredient lists a documented grams-per-unit value ("unit_grams") in the dataset.
GRAM_UNITS = {"g": 1.0, "gram": 1.0, "grams": 1.0, "kg": 1000.0}
UNIT_ALIASES = {
    "tsp": "tsp", "teaspoon": "tsp", "teaspoons": "tsp",
    "tbsp": "tbsp", "tablespoon": "tbsp", "tablespoons": "tbsp",
    "cup": "cup", "cups": "cup",
    "piece": "piece", "pieces": "piece", "pc": "piece", "pcs": "piece",
}


def canonical_unit(unit: str) -> str:
    return UNIT_ALIASES.get(unit.strip().lower(), unit.strip().lower())


def to_grams(quantity: float, unit: str, item: dict | None = None) -> float | None:
    u = unit.strip().lower()
    if u in GRAM_UNITS:
        return quantity * GRAM_UNITS[u]
    per_unit = ((item or {}).get("unit_grams") or {}).get(canonical_unit(u))
    return quantity * per_unit if per_unit else None


def dish_summary(totals: dict, servings: int, final_weight_g: float, eaten_ingredient_g: float, complete: bool) -> dict:
    """Per-100 g and per-serving-weight numbers for the whole cooked dish. Pure arithmetic on the totals."""
    ratio = final_weight_g / eaten_ingredient_g if eaten_ingredient_g else None
    warnings = []
    if ratio is not None and not YIELD_WARN_LOW <= ratio <= YIELD_WARN_HIGH:
        warnings.append(f"The cooked weight is {ratio:.2g} times the weight of the listed ingredients, which is unusual. "
                        "Check the weight you entered (and that water is not missing from the list if you expect it).")
    if not complete:
        warnings.append("Some ingredients were excluded, so the per-100 g values are incomplete.")
    return {
        "final_weight_g": final_weight_g,
        "serving_weight_g": final_weight_g / servings,
        "ingredient_weight_g": eaten_ingredient_g,
        "yield_ratio": ratio,
        "per_100g": {n: v / final_weight_g * 100 for n, v in totals.items()},
        "complete": complete,
        "warnings": warnings,
    }


def calculate(dataset: dict, servings: int, ingredients: list[dict],
              adjustments: list[dict] | None = None, custom: list[dict] | None = None,
              final_weight_g: float | None = None) -> dict:
    index = build_index(dataset)
    for c in custom or []:  # dataset entries always win over user-accepted values
        key = normalize(c["name"])
        if key not in index:
            index[key] = [{"id": f"custom:{key}", "name": c["name"], "prep": "unspecified", "per_100g": c["per_100g"],
                           "source": c.get("source_url") or "user-accepted value", "verified": False}]
    adj = {normalize(a["ingredient"]): a for a in adjustments or []}
    used_unverified, used_adjust = False, False
    totals = {n: 0.0 for n in NUTRIENTS}
    rows, excluded = [], []
    eaten_g = 0.0  # grams of listed ingredients that end up in the eaten dish

    for ing in ingredients:
        unit = ing.get("unit", "g")
        status, item = resolve(ing["name"], index)
        grams = to_grams(ing["quantity"], unit, item)
        row = {"input_name": ing["name"], "grams": grams, "status": status, "match": None, "nutrition": None, "reason": None}
        if status == "ambiguous":
            row["reason"] = "Name matches more than one food; please choose one."
            row["candidates"] = [{"id": h["id"], "name": h["name"]} for h in index.get(normalize(ing["name"]), [])]
        elif status == "unmatched":
            row["reason"] = "Not found in the reference dataset."
            row["suggestions"] = suggest(ing["name"], dataset)
        elif grams is None:
            row["status"] = "unresolved_quantity"
            row["reason"] = f"No documented conversion for '{unit}' of {item['name']}; please enter grams."
        else:
            if unit.strip().lower() not in GRAM_UNITS:
                row["conversion"] = {"from": f"{ing['quantity']:g} {unit.strip()}", "grams": grams,
                                     "basis": f"1 {canonical_unit(unit)} = {item['unit_grams'][canonical_unit(unit)]:g} g"}
            contrib = {n: item["per_100g"][n] * grams / 100 for n in NUTRIENTS}
            a = adj.get(normalize(ing["name"]))
            frac = 1.0
            if a:
                for n, f in a.get("retention", {}).items():
                    contrib[n] *= f
                frac = a.get("consumed_fraction", 1.0)
                for n in NUTRIENTS:
                    contrib[n] *= frac
                row["adjustment"] = {"retention": a.get("retention", {}), "consumed_fraction": frac, "note": a.get("note")}
                used_adjust = True
            eaten_g += grams * frac
            for n in NUTRIENTS:
                totals[n] += contrib[n]
            row["match"] = {"id": item["id"], "name": item["name"], "prep": item["prep"], "source": item["source"], "verified": item.get("verified", True)}
            used_unverified = used_unverified or not item.get("verified", True)
            row["nutrition"] = contrib
        if row["nutrition"] is None:
            excluded.append(row["input_name"])
        rows.append(row)

    matched = len(rows) - len(excluded)
    dish = dish_summary(totals, servings, final_weight_g, eaten_g, not excluded) if final_weight_g else None
    energy = {"protein": 4 * totals["protein_g"], "carbs": 4 * totals["carbs_g"], "fat": 9 * totals["fat_g"]}
    energy_total = sum(energy.values())
    split = {f"{k}_pct": (v / energy_total * 100 if energy_total else 0.0) for k, v in energy.items()}
    return {
        "servings": servings,
        "ingredients": rows,
        "totals": totals,
        "per_serving": {n: v / servings for n, v in totals.items()},
        "energy_split": {**split, "note": "Share of calories from protein, carbs and fat (4/4/9 kcal per gram). Fiber is not included."},
        "dish": dish,
        "coverage": {"matched": matched, "total": len(rows), "excluded": excluded, "complete": not excluded},
        "dataset_version": dataset["dataset_version"],
        "calculation_version": CALC_VERSION,
        "units": {"kcal": "kcal", "protein_g": "g", "carbs_g": "g", "fat_g": "g", "fiber_g": "g"},
        "limitations": [
            "Estimate only, not medical or dietary advice.",
            "Starter dataset is illustrative, not a verified database.",
            *(["Excluded ingredients are NOT counted as zero; totals are incomplete."] if excluded else []),
            *(["Cooking adjustments are AI-proposed assumptions, not measured values."] if used_adjust else []),
            *(["Per-100 g values for the dish use the cooked weight you entered; they are only as good as that weight."] if dish else []),
            *(["Some values were accepted from an AI web lookup and are unverified."] if used_unverified else []),
        ],
    }
