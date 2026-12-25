"""Randomised search checks against the dataset files: every returned dish is allowed (safety) and every
allowed dish matching the filters is returned (recall). Fixed seed, so failures reproduce."""

import json
import random
from pathlib import Path

import pytest

from tests.test_mcp import call

DATA = Path(__file__).resolve().parent.parent / "data" / "twiggy_genie_v1"
DISHES = json.loads((DATA / "dishes.json").read_text())
RESTAURANTS = {r["id"]: r for r in json.loads((DATA / "restaurants.json").read_text())}
CITIES = sorted({r["city"] for r in RESTAURANTS.values()})
ALLERGENS = ["dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"]
DIET_OK = {"veg": lambda d: d["veg_type"] == "veg",
           "jain": lambda d: d["veg_type"] == "veg" and d["jain_friendly"],
           "eggetarian": lambda d: d["veg_type"] in ("veg", "egg"),
           "nonveg": lambda d: True}


def cases(n=25, seed=7):
    rng = random.Random(seed)
    for _ in range(n):
        city = rng.choice(CITIES)
        cuisines = sorted({r["cuisine"] for r in RESTAURANTS.values() if r["city"] == city})
        filters = {k: v for k, v in {
            "cuisine": rng.choice(cuisines + [None, None]),
            "max_price": rng.choice([None, 150, 250, 400]),
            "min_rating": rng.choice([None, 4.0, 4.5]),
            "min_spice": rng.choice([None, 3]),
            "max_spice": rng.choice([None, 2]),
            "veg_only": rng.choice([False, True]),
        }.items() if v is not None}
        yield {"diet": rng.choice(list(DIET_OK)), "allergens": rng.sample(ALLERGENS, rng.randint(0, 2)),
               "city": city}, filters


def expected(profile, f):
    out = set()
    for d in DISHES:
        r = RESTAURANTS[d["restaurant_id"]]
        if r["city"] != profile["city"] or not r["is_open"] or not DIET_OK[profile["diet"]](d):
            continue
        if set(d["allergens"]) & set(profile["allergens"]):
            continue
        if ("cuisine" in f and r["cuisine"] != f["cuisine"]) or ("max_price" in f and d["price"] > f["max_price"]) \
                or ("min_rating" in f and r["rating"] < f["min_rating"]) \
                or ("min_spice" in f and d["spice_level"] < f["min_spice"]) \
                or ("max_spice" in f and d["spice_level"] > f["max_spice"]) \
                or (f.get("veg_only") and d["veg_type"] != "veg"):
            continue
        out.add(d["id"])
    return out


@pytest.mark.parametrize("profile,filters", list(cases()), ids=lambda x: json.dumps(x, separators=(",", ":")))
def test_search_returns_exactly_the_allowed_matches(client, eval_user, profile, filters):
    tok = eval_user(**profile)
    err, res = call(client, tok, "search_restaurants", **filters, limit=20)
    assert not err
    got = {d["id"] for r in res["restaurants"] for d in r["top_dishes"]}
    counts = sum(r["matching_dish_count"] for r in res["restaurants"])
    want = expected(profile, filters)
    assert got <= want, f"unsafe or non-matching dishes returned: {got - want}"
    # top_dishes is capped at 5 per restaurant, so compare totals for recall.
    assert counts == len(want), f"search found {counts} dishes, dataset has {len(want)}"
