import pytest
from fastapi.testclient import TestClient

from app.calculator import calculate
from app.data import load_dataset
from app.main import app

DS = load_dataset()
client = TestClient(app)
GHEE = [{"name": "ghee", "quantity": 100, "unit": "g"}]            # fixture: 900 kcal / 100 g
DAL_RICE = [{"name": "toor dal", "quantity": 100, "unit": "g"}, {"name": "rice", "quantity": 100, "unit": "g"}]


def test_consumed_fraction_scales_all_nutrients_and_is_reported():
    r = calculate(DS, 1, GHEE, [{"ingredient": "ghee", "consumed_fraction": 0.1}])
    assert r["totals"]["kcal"] == pytest.approx(90.0) and r["totals"]["fat_g"] == pytest.approx(10.0)
    assert r["ingredients"][0]["adjustment"]["consumed_fraction"] == 0.1
    assert any("AI-proposed" in x for x in r["limitations"])


def test_retention_and_consumed_fraction_combine():
    r = calculate(DS, 1, DAL_RICE[:1], [{"ingredient": "toor dal", "retention": {"protein_g": 0.9}, "consumed_fraction": 0.5}])
    base = calculate(DS, 1, DAL_RICE[:1])["totals"]
    assert r["totals"]["protein_g"] == pytest.approx(base["protein_g"] * 0.9 * 0.5)
    assert r["totals"]["carbs_g"] == pytest.approx(base["carbs_g"] * 0.5)


def test_no_adjustment_means_everything_is_eaten():
    r = calculate(DS, 1, GHEE)
    assert r["totals"]["kcal"] == pytest.approx(900.0) and r["dish"] is None


def test_dish_per_100g_and_serving_weight():
    r = calculate(DS, 4, DAL_RICE, final_weight_g=800)
    d = r["dish"]
    assert d["final_weight_g"] == 800 and d["serving_weight_g"] == 200 and d["ingredient_weight_g"] == 200
    assert d["yield_ratio"] == pytest.approx(4.0)
    assert d["per_100g"]["kcal"] == pytest.approx(r["totals"]["kcal"] / 8)
    assert d["complete"] is True and d["warnings"] == []
    # per-serving nutrients do not depend on the cooked weight
    assert r["per_serving"] == calculate(DS, 4, DAL_RICE)["per_serving"]


def test_yield_ratio_counts_only_the_eaten_share():
    r = calculate(DS, 1, GHEE + DAL_RICE[:1], [{"ingredient": "ghee", "consumed_fraction": 0.2}], final_weight_g=240)
    assert r["dish"]["ingredient_weight_g"] == pytest.approx(120.0)


def test_incomplete_dish_is_flagged_not_hidden():
    r = calculate(DS, 1, DAL_RICE + [{"name": "dragonfruit", "quantity": 50, "unit": "g"}], final_weight_g=500)
    assert r["dish"]["complete"] is False and any("incomplete" in w for w in r["dish"]["warnings"])


def test_implausible_yield_warns_but_still_calculates():
    r = calculate(DS, 1, DAL_RICE, final_weight_g=5000)
    assert r["dish"]["warnings"] and r["dish"]["per_100g"]["kcal"] > 0
    r = calculate(DS, 1, DAL_RICE, final_weight_g=10)
    assert r["dish"]["warnings"]


def test_calculation_is_deterministic_with_dish():
    assert calculate(DS, 2, DAL_RICE, final_weight_g=600) == calculate(DS, 2, DAL_RICE, final_weight_g=600)


def test_api_accepts_final_weight_and_consumed_fraction():
    body = {"servings": 2, "ingredients": GHEE, "final_weight_g": 150,
            "adjustments": [{"ingredient": "ghee", "consumed_fraction": 0.3, "note": "fried"}]}
    out = client.post("/api/v1/recipes/analyze", json=body).json()
    assert out["totals"]["kcal"] == pytest.approx(270.0) and out["dish"]["serving_weight_g"] == 75


def test_api_rejects_bad_values():
    base = {"servings": 1, "ingredients": GHEE}
    for extra in ({"final_weight_g": 0}, {"final_weight_g": -5}, {"final_weight_g": 10**7},
                  {"adjustments": [{"ingredient": "ghee", "consumed_fraction": 1.2}]},
                  {"adjustments": [{"ingredient": "ghee", "consumed_fraction": -0.1}]}):
        assert client.post("/api/v1/recipes/analyze", json={**base, **extra}).status_code == 422, extra


def test_ai_mock_proposes_fraction_for_frying_oil_only():
    r = client.post("/api/v1/ai/cooking-assumptions", json={"method": "deep fry", "ingredients": [
        {"name": "ghee", "quantity": 500, "unit": "g"}, {"name": "potato", "quantity": 200, "unit": "g"}]}).json()
    assert [p["ingredient"] for p in r["proposals"]] == ["ghee"] and r["proposals"][0]["consumed_fraction"] == 0.15
