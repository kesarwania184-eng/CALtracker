import pytest
from fastapi.testclient import TestClient

from app.dishes import compare, get_dish, list_dishes
from app.main import app

c = TestClient(app)


def test_dishes_loaded_with_null_fiber_and_per_100g():
    d = get_dish("dal_tadka")
    assert d["serving_grams"] == 200 and d["per_serving"]["kcal"] == 180 and d["per_serving"]["fiber_g"] is None
    assert d["per_100g"]["kcal"] == pytest.approx(90.0)
    assert len(list_dishes()) >= 90 and get_dish("lassi") is None  # ml servings are skipped


def test_comma_in_name_row_is_read():
    assert get_dish("rice_white_cooked")["serving_grams"] == 150


def test_compare_math_and_missing_fiber():
    dish = get_dish("dal_tadka")
    out = compare({"kcal": 198.0, "protein_g": 9.0, "carbs_g": 20.0, "fat_g": 8.0, "fiber_g": 7.0}, dish)
    kcal = out["rows"][0]
    assert kcal["diff_pct"] == pytest.approx(10.0)
    fiber = out["rows"][4]
    assert fiber["dish"] is None and fiber["diff_pct"] is None and fiber["yours"] == 7.0


def test_api_comparison_and_unknown_dish():
    body = {"servings": 2, "ingredients": [{"name": "toor dal", "quantity": 100, "unit": "g"}], "compare_dish_id": "dal_tadka"}
    r = c.post("/api/v1/recipes/analyze", json=body).json()
    assert r["dish_comparison"]["dish"]["name"] == "Dal Tadka" and len(r["dish_comparison"]["rows"]) == 5
    body["compare_dish_id"] = "nope"
    assert c.post("/api/v1/recipes/analyze", json=body).status_code == 422
    assert "compare_dish_id" not in c.post("/api/v1/recipes/analyze", json={**body, "compare_dish_id": None}).text
    assert c.get("/api/v1/dishes").json()["dishes"]
