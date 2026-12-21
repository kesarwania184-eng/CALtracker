import pytest
from fastapi.testclient import TestClient

from app.calculator import calculate
from app.data import load_dataset
from app.main import app
from app.parser import RuleBasedParser

DS = load_dataset()
client = TestClient(app)


def test_scaling_and_serving_division():
    r = calculate(DS, 2, [{"name": "paneer", "quantity": 200, "unit": "g"}])
    assert r["totals"]["kcal"] == pytest.approx(530.0)
    assert r["per_serving"]["kcal"] == pytest.approx(265.0)


def test_alias_resolution():
    r = calculate(DS, 1, [{"name": "  Haldi ", "quantity": 5, "unit": "g"}])
    assert r["ingredients"][0]["match"]["id"] == "turmeric_powder"


def test_unknown_food_excluded_not_zero():
    r = calculate(DS, 1, [{"name": "paneer", "quantity": 100, "unit": "g"}, {"name": "dragonfruit", "quantity": 50, "unit": "g"}])
    assert r["coverage"]["excluded"] == ["dragonfruit"] and not r["coverage"]["complete"]
    assert r["totals"]["kcal"] == pytest.approx(265.0)


def test_unsupported_unit_unresolved():
    r = calculate(DS, 1, [{"name": "ghee", "quantity": 2, "unit": "glass"}])
    assert r["ingredients"][0]["status"] == "unresolved_quantity"


def test_household_units_use_documented_conversions():
    r = calculate(DS, 1, [{"name": "ghee", "quantity": 2, "unit": "tbsp"}, {"name": "potato", "quantity": 2, "unit": "pieces"},
                          {"name": "rice", "quantity": 1, "unit": "cup"}])
    g = [x["grams"] for x in r["ingredients"]]
    assert g == [28.0, 300.0, 185.0]
    assert r["ingredients"][0]["conversion"]["basis"] == "1 tbsp = 14 g"
    assert r["totals"]["kcal"] == pytest.approx(28 * 9 + 300 * 0.77 + 185 * 3.5)


def test_household_unit_without_conversion_is_not_guessed():
    r = calculate(DS, 1, [{"name": "paneer", "quantity": 1, "unit": "cup"}])
    assert r["ingredients"][0]["status"] == "unresolved_quantity" and r["totals"]["kcal"] == 0
    r = calculate(DS, 1, [{"name": "dragonfruit", "quantity": 1, "unit": "cup"}])
    assert r["ingredients"][0]["status"] == "unmatched"


def test_deterministic():
    ing = [{"name": "rice", "quantity": 150, "unit": "g"}]
    assert calculate(DS, 3, ing) == calculate(DS, 3, ing)


def test_parser_has_no_nutrition_fields():
    out = RuleBasedParser().parse("200 g paneer\n2 tbsp ghee\nsalt to taste").model_dump()
    assert len(out["candidates"]) == 2 and out["candidates"][1]["issue"] is None and out["unparsed_lines"] == ["salt to taste"]
    assert "kcal" not in str(out)


def test_api_validation():
    assert client.post("/api/v1/recipes/analyze", json={"servings": 0, "ingredients": []}).status_code == 422
    big = {"servings": 1, "ingredients": [{"name": "rice", "quantity": 10**9, "unit": "g"}]}
    assert client.post("/api/v1/recipes/analyze", json=big).status_code == 422
    assert client.post("/api/v1/recipes/parse", json={"text": "x" * 5000}).status_code == 422


def test_api_happy_path_and_search():
    body = {"servings": 2, "ingredients": [{"name": "toor dal", "quantity": 100, "unit": "g"}]}
    r = client.post("/api/v1/recipes/analyze", json=body).json()
    assert r["calculation_version"] and r["dataset_version"]
    assert client.get("/api/v1/ingredients/search?q=dal").json()["results"]
    assert client.get("/api/v1/health").json()["status"] == "ok"


def test_parser_accepts_name_first_lines():
    out = RuleBasedParser().parse("rice 150 gram\npaneer 200 g\nghee: 15g\nsalt to taste")
    got = [(c.name, c.quantity, c.unit) for c in out.candidates]
    assert got == [("rice", 150.0, "gram"), ("paneer", 200.0, "g"), ("ghee", 15.0, "g")]
    assert out.unparsed_lines == ["salt to taste"]
    assert all(c.issue is None for c in out.candidates)


def test_search_ranks_exact_then_prefix_and_reports_alias():
    from app.matcher import search
    res = search("haldi", DS)
    assert res[0]["name"] == "turmeric powder" and res[0]["via"] == "haldi"
    names = [r["name"] for r in search("dal", DS)]
    assert "toor dal, raw" in names and "moong dal, raw" in names
    assert search("zzzz", DS) == []
    assert [r["name"] for r in search("toor dal", DS)][0] == "toor dal, raw"


def test_unmatched_gets_suggestions_but_is_never_auto_matched():
    r = calculate(DS, 1, [{"name": "chana masala", "quantity": 100, "unit": "g"}])
    row = r["ingredients"][0]
    assert row["status"] == "unmatched" and row["nutrition"] is None and r["totals"]["kcal"] == 0
    assert "chickpeas, raw" in [x["name"] for x in row["suggestions"]]


def test_ambiguous_name_lists_candidates():
    ds = {"dataset_version": "t", "ingredients": [
        {"id": "a", "name": "dal (red)", "aliases": ["dal"], "prep": "raw", "source": "s", "per_100g": dict(kcal=1, protein_g=1, carbs_g=1, fat_g=1, fiber_g=1)},
        {"id": "b", "name": "dal (yellow)", "aliases": ["dal"], "prep": "raw", "source": "s", "per_100g": dict(kcal=2, protein_g=2, carbs_g=2, fat_g=2, fiber_g=2)}]}
    row = calculate(ds, 1, [{"name": "dal", "quantity": 100, "unit": "g"}])["ingredients"][0]
    assert row["status"] == "ambiguous" and [c["id"] for c in row["candidates"]] == ["a", "b"] and row["nutrition"] is None


def test_energy_split_sums_to_100_and_handles_empty():
    r = calculate(DS, 2, [{"name": "paneer", "quantity": 100, "unit": "g"}])
    sp = r["energy_split"]
    assert sp["protein_pct"] + sp["carbs_pct"] + sp["fat_pct"] == pytest.approx(100.0)
    assert sp["fat_pct"] == pytest.approx(9 * 20 / (4 * 18 + 4 * 1.2 + 9 * 20) * 100)
    empty = calculate(DS, 1, [{"name": "dragonfruit", "quantity": 10, "unit": "g"}])["energy_split"]
    assert empty["protein_pct"] == empty["carbs_pct"] == empty["fat_pct"] == 0.0
