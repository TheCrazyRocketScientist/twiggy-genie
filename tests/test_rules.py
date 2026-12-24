"""Pure-logic tests: no database."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.commerce import ORDER_STAGE_SECONDS, eta_minutes, haversine_km, status_at
from app.guardrails import block_reason, untracked_allergens


def dish(veg_type="veg", jain=False, allergens=()):
    return SimpleNamespace(name="Test Dish", veg_type=veg_type, jain_friendly=jain, allergens=list(allergens))


@pytest.mark.parametrize("diet,veg_type,jain,allowed", [
    ("veg", "veg", False, True), ("veg", "egg", False, False), ("veg", "nonveg", False, False),
    ("eggetarian", "veg", False, True), ("eggetarian", "egg", False, True), ("eggetarian", "nonveg", False, False),
    ("jain", "veg", True, True), ("jain", "veg", False, False), ("jain", "egg", False, False),
    ("nonveg", "veg", False, True), ("nonveg", "egg", False, True), ("nonveg", "nonveg", False, True),
])
def test_diet_matrix(diet, veg_type, jain, allowed):
    block = block_reason(dish(veg_type, jain), diet, [])
    assert (block is None) == allowed
    if block:
        assert block.code == "DIET_CONFLICT"


def test_allergen_blocks_and_names_the_allergen():
    block = block_reason(dish(allergens=["peanut", "dairy"]), "veg", ["peanut"])
    assert block.code == "ALLERGEN_CONFLICT" and "peanut" in block.message and "dairy" not in block.message
    assert block_reason(dish(allergens=["dairy"]), "veg", ["peanut"]) is None


def test_untracked_allergens():
    assert untracked_allergens(["peanut", "sesame"]) == ["sesame"]


def test_haversine_and_eta():
    assert haversine_km(0, 0, 0, 0) == 0
    assert abs(haversine_km(12.9716, 77.5946, 13.0827, 80.2707) - 290) < 5  # Bengaluru-Chennai ~290 km
    assert eta_minutes(20, 0) == 25           # prep + 5 min buffer
    assert eta_minutes(20, 10) == 25 + 30     # 10 km at 20 km/h = 30 min


def test_status_progression():
    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    s = ORDER_STAGE_SECONDS
    at = lambda sec: status_at(t0, None, t0 + timedelta(seconds=sec))
    assert [at(0), at(s), at(2 * s), at(3 * s), at(4 * s), at(100 * s)] == [
        "PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "DELIVERED"]
    assert status_at(t0, t0, t0 + timedelta(seconds=10 * s)) == "CANCELLED"
