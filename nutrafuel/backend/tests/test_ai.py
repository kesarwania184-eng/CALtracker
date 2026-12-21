import pytest
from fastapi.testclient import TestClient

from app.main import app

c = TestClient(app)
BASE = {"servings": 1, "ingredients": [{"name": "toor dal", "quantity": 100, "unit": "g"}]}


def test_adjustment_applied_by_backend():
    plain = c.post("/api/v1/recipes/analyze", json=BASE).json()
    adj = {**BASE, "adjustments": [{"ingredient": "toor dal", "retention": {"protein_g": 0.9}}]}
    out = c.post("/api/v1/recipes/analyze", json=adj).json()
    assert out["totals"]["protein_g"] == pytest.approx(plain["totals"]["protein_g"] * 0.9)
    assert any("AI-proposed" in x for x in out["limitations"])


def test_adjustment_bounds_rejected():
    bad = {**BASE, "adjustments": [{"ingredient": "toor dal", "retention": {"protein_g": 5}}]}
    assert c.post("/api/v1/recipes/analyze", json=bad).status_code == 422


def test_custom_value_counted_but_flagged_unverified():
    body = {"servings": 1, "ingredients": [{"name": "dragonfruit", "quantity": 100, "unit": "g"}],
            "custom_ingredients": [{"name": "dragonfruit", "per_100g": {"kcal": 60, "protein_g": 1.2, "carbs_g": 13, "fat_g": 0.4, "fiber_g": 3}}]}
    out = c.post("/api/v1/recipes/analyze", json=body).json()
    assert out["totals"]["kcal"] == pytest.approx(60) and out["ingredients"][0]["match"]["verified"] is False
    assert any("unverified" in x for x in out["limitations"])


def test_custom_cannot_override_dataset():
    body = {"servings": 1, "ingredients": [{"name": "paneer", "quantity": 100, "unit": "g"}],
            "custom_ingredients": [{"name": "paneer", "per_100g": {"kcal": 1, "protein_g": 0, "carbs_g": 0, "fat_g": 0, "fiber_g": 0}}]}
    assert c.post("/api/v1/recipes/analyze", json=body).json()["totals"]["kcal"] == pytest.approx(265)


def test_lookup_is_unverified_and_failure_is_friendly():
    ok = c.post("/api/v1/ai/lookup", json={"ingredient": "dragonfruit"}).json()
    assert ok["candidate"]["verified"] is False and ok["candidate"]["source_url"]
    bad = c.post("/api/v1/ai/lookup", json={"ingredient": "zzz"})
    assert bad.status_code == 502 and "unavailable" in bad.json()["detail"]


def test_swaps_numbers_come_from_backend():
    body = {"ingredients": [{"name": "rice", "quantity": 100, "unit": "g"}]}
    s = c.post("/api/v1/ai/suggest-swaps", json=body).json()["swaps"][0]
    assert s["comparable"] and s["delta"]["fiber_g"] == pytest.approx(11.0 - 0.6)


def test_cooking_assumptions_labelled():
    body = {"method": "boil", "ingredients": [{"name": "rice", "quantity": 100, "unit": "g"}]}
    out = c.post("/api/v1/ai/cooking-assumptions", json=body).json()
    assert "Review" in out["label"] and out["proposals"][0]["retention"]
