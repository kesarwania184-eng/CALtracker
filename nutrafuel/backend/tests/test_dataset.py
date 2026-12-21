"""Quality gate for the REAL dataset (data/ingredients.json). The other tests use a frozen fixture."""
import json
import re
from pathlib import Path

REAL = Path(__file__).resolve().parent.parent / "data" / "ingredients.json"
DS = json.loads(REAL.read_text(encoding="utf-8"))
ITEMS = DS["ingredients"]
N = ("kcal", "protein_g", "carbs_g", "fat_g", "fiber_g")


def test_ids_unique_and_every_food_has_source():
    ids = [i["id"] for i in ITEMS]
    assert len(ids) == len(set(ids))
    assert all(i["source"].strip() for i in ITEMS)


def test_nutrient_values_in_range():
    for i in ITEMS:
        p = i["per_100g"]
        assert all(0 <= p[k] <= (900 if k == "kcal" else 100) for k in N), i["id"]
        assert p["protein_g"] + p["carbs_g"] + p["fat_g"] <= 101, i["id"]  # fibre excluded: USDA carbs already include it


def test_energy_roughly_matches_macros():
    for i in ITEMS:
        p = i["per_100g"]
        est = 4 * p["protein_g"] + 4 * p["carbs_g"] + 9 * p["fat_g"]
        assert abs(p["kcal"] - est) <= max(30, 0.25 * p["kcal"]), i["id"]


def test_indian_staples_resolve():
    from app.calculator import calculate
    names = ["rice", "atta", "toor dal", "ghee", "mustard oil", "groundnut oil", "coconut oil", "jeera", "haldi", "garlic",
             "ginger", "jaggery", "sooji", "egg", "black pepper", "red chilli powder", "green chilli", "curd", "salt", "palak"]
    r = calculate(DS, 1, [{"name": n, "quantity": 10, "unit": "g"} for n in names])
    bad = [x["name"] for x in r["ingredients"] if x["status"] != "matched"]
    assert not bad, bad


def test_shared_names_are_asked_not_guessed():
    from app.calculator import calculate
    for n in ("rajma", "methi", "coriander", "lobia"):
        row = calculate(DS, 1, [{"name": n, "quantity": 10, "unit": "g"}])["ingredients"][0]
        assert row["status"] == "ambiguous" and len(row["candidates"]) >= 2, n


def test_ifct_rows_say_where_they_came_from():
    assert all(re.search(r"food code [A-Z]\d{3}", i["source"]) for i in ITEMS if i["id"].startswith("ifct_"))
