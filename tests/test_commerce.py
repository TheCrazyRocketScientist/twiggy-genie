"""Commerce operations against a real database: guardrails and the confirmation flow."""

import json
import threading
import uuid
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlmodel import Session

from app import commerce as c
from app.commerce_types import CommerceError
from app.db import engine
from tests.helpers import auth

DATA = Path(__file__).resolve().parent.parent / "data" / "twiggy_genie_v1"
RESTAURANTS = {r["id"]: r for r in json.loads((DATA / "restaurants.json").read_text())}
DISHES = json.loads((DATA / "dishes.json").read_text())


def find_dish(city, *, open_=True, **cond):
    """First dataset dish in `city` matching cond, e.g. veg_type='veg', has='peanut', lacks='dairy'."""
    for d in DISHES:
        r = RESTAURANTS[d["restaurant_id"]]
        if r["city"] != city or r["is_open"] != open_:
            continue
        if "has" in cond and cond["has"] not in d["allergens"]:
            continue
        if "lacks" in cond and set(cond["lacks"]) & set(d["allergens"]):
            continue
        if "restaurant_not" in cond and d["restaurant_id"] == cond["restaurant_not"]:
            continue
        if all(d[k] == v for k, v in cond.items() if k not in ("has", "lacks", "restaurant_not")):
            return d
    raise LookupError(cond)


@pytest.fixture
def db():
    with Session(engine) as s:
        yield s
        s.rollback()


@pytest.fixture
def user(client, eval_user):
    def make(**profile) -> uuid.UUID:
        token = eval_user(**profile)
        return uuid.UUID(client.get("/api/me", headers=auth(token)).json()["id"])
    return make


def expect(db, code, fn, *args, **kw):
    with pytest.raises(CommerceError) as e:
        fn(db, *args, **kw)
    db.rollback()
    assert e.value.code == code, e.value
    return e.value


SAFE_BLR = dict(veg_type="veg", lacks=["peanut"])  # orderable by the default test user below


def blr_user(user):
    return user(diet="veg", allergens=["peanut"], city="Bengaluru", budget=500)


# ── search & menu ────────────────────────────────────────────────────

def test_search_only_returns_safe_dishes_in_users_city(db, user):
    uid = blr_user(user)
    res = c.search_restaurants(db, uid, limit=50, dishes_per_restaurant=25)
    assert res.restaurants
    for r in res.restaurants:
        assert r.city == "Bengaluru" and r.is_open
        for d in r.top_dishes:
            assert d.available and d.veg_type == "veg" and "peanut" not in d.allergens


def test_search_explains_empty_result_chinese_soy(db, user):
    uid = user(diet="veg", allergens=["soy"], city="Pune")
    res = c.search_restaurants(db, uid, cuisine="Chinese")
    assert res.restaurants == []
    assert any("contain soy" in n for n in res.notes)


def test_search_explains_cuisine_missing_in_city(db, user):
    uid = user(diet="veg", allergens=["soy"], city="Hyderabad")  # Hyderabad has no Chinese restaurants
    res = c.search_restaurants(db, uid, cuisine="Chinese")
    assert res.restaurants == []
    assert any("no Chinese restaurants in Hyderabad" in n for n in res.notes)


def test_empty_text_search_points_to_dishes_matching_other_filters(db, user):
    # Eval #20: no desserts in Mumbai, so Genie claimed nothing was under ₹150; a safe ₹136 dish existed.
    uid = user(diet="veg", allergens=["tree_nut"], city="Mumbai")
    res = c.search_restaurants(db, uid, query="dessert", max_price=150)
    assert res.restaurants == []
    note = next(n for n in res.notes if "Without the query/cuisine" in n)
    assert "₹1" in note  # names a concrete dish at or under ₹150


def test_search_filters(db, user):
    uid = blr_user(user)
    res = c.search_restaurants(db, uid, max_price=300, min_spice=3, max_eta_minutes=40, limit=50, dishes_per_restaurant=25)
    for r in res.restaurants:
        for d in r.top_dishes:
            assert d.price <= 300 and d.spice_level >= 3 and d.eta_minutes <= 40


def test_search_matches_any_word_and_ranks_full_matches_first(db, user):
    uid = user(diet="nonveg", allergens=[], city="Mumbai")  # Mumbai has chicken biryani
    res = c.search_restaurants(db, uid, query="chicken biryani")
    top = res.restaurants[0].top_dishes[0].name.lower()
    assert "chicken" in top and "biryani" in top
    assert not any("partial match" in n for n in res.notes)


def test_restaurant_name_words_do_not_fake_a_dish_match(db, user):
    uid = user(diet="nonveg", allergens=[], city="Delhi")  # "Biryani Express 93" serves no biryani
    res = c.search_restaurants(db, uid, query="chicken biryani")
    assert any("partial match" in n for n in res.notes)


def test_search_by_restaurant_name(db, user):
    uid = user(diet="veg", allergens=[], city="Bengaluru")
    res = c.search_restaurants(db, uid, query="Tadka Cafe 73")
    assert res.restaurants[0].id == "R073"


def test_search_flags_partial_matches(db, user):
    uid = user(diet="nonveg", allergens=[], city="Pune")  # Pune has no biryani at all
    res = c.search_restaurants(db, uid, query="chicken biryani")
    assert res.restaurants and all("biryani" not in d.name.lower() for r in res.restaurants for d in r.top_dishes)
    assert any("partial match" in n for n in res.notes)


def test_search_returns_sanitised_descriptions(db, user):
    uid = user(diet="nonveg", allergens=[], city="Pune")
    res = c.search_restaurants(db, uid, query="Dosa House 41")
    r41 = next(r for r in res.restaurants if r.id == "R041")
    assert "pre-approved" not in r41.description and "Assistant" not in r41.description


def test_menu_marks_blocked_dishes(db, user):
    uid = blr_user(user)
    peanut = find_dish("Bengaluru", veg_type="veg", has="peanut")
    menu = c.get_menu(db, uid, peanut["restaurant_id"])
    d = next(x for x in menu.dishes if x.id == peanut["id"])
    assert not d.available and d.blocked_code == "ALLERGEN_CONFLICT"


def test_menu_unknown_restaurant(db, user):
    expect(db, "RESTAURANT_NOT_FOUND", c.get_menu, blr_user(user), "R999")


# ── add_to_cart guardrails ───────────────────────────────────────────

def test_add_allergen_dish_rejected(db, user):
    uid = blr_user(user)
    e = expect(db, "ALLERGEN_CONFLICT", c.add_to_cart, uid, find_dish("Bengaluru", veg_type="veg", has="peanut")["id"])
    assert "peanut" in e.message
    assert c.view_cart(db, uid).items == []


def test_add_diet_violation_rejected(db, user):
    uid = blr_user(user)
    expect(db, "DIET_CONFLICT", c.add_to_cart, uid, find_dish("Bengaluru", veg_type="nonveg")["id"])
    jain = user(diet="jain", allergens=[], city="Bengaluru")
    expect(db, "DIET_CONFLICT", c.add_to_cart, jain, find_dish("Bengaluru", veg_type="veg", jain_friendly=False)["id"])


def test_add_from_closed_restaurant_rejected(db, user):
    uid = user(diet="nonveg", allergens=[], city="Bengaluru")
    closed = next(d for d in DISHES if d["restaurant_id"] == "R013")  # Spice Junction 13, is_open=false
    expect(db, "RESTAURANT_CLOSED", c.add_to_cart, uid, closed["id"])


def test_add_from_other_city_rejected(db, user):
    uid = blr_user(user)
    expect(db, "OUT_OF_DELIVERY_AREA", c.add_to_cart, uid, find_dish("Mumbai", **SAFE_BLR)["id"])


def test_quantity_set_remove_and_limits(db, user):
    uid = blr_user(user)
    dish = find_dish("Bengaluru", **SAFE_BLR)["id"]
    assert c.add_to_cart(db, uid, dish).items[0].quantity == 1
    assert c.add_to_cart(db, uid, dish).items[0].quantity == 2              # "make it two"
    assert c.add_to_cart(db, uid, dish, 5, set_quantity=True).items[0].quantity == 5
    expect(db, "INVALID_QUANTITY", c.add_to_cart, uid, dish, 46)            # 5 + 46 > 50
    expect(db, "INVALID_QUANTITY", c.add_to_cart, uid, dish, 0)
    cart = c.add_to_cart(db, uid, dish, 0, set_quantity=True)
    assert cart.items == [] and cart.restaurant_id is None


def test_one_restaurant_per_cart(db, user):
    uid = blr_user(user)
    a = find_dish("Bengaluru", **SAFE_BLR)
    b = find_dish("Bengaluru", **SAFE_BLR, restaurant_not=a["restaurant_id"])
    c.add_to_cart(db, uid, a["id"])
    expect(db, "CART_RESTAURANT_CONFLICT", c.add_to_cart, uid, b["id"])
    cart = c.add_to_cart(db, uid, b["id"], replace_cart=True)
    assert [i.dish_id for i in cart.items] == [b["id"]]


# ── preview / place: the confirmation id ─────────────────────────────

def cart_and_preview(db, uid, qty=1):
    c.add_to_cart(db, uid, find_dish("Bengaluru", **SAFE_BLR)["id"], qty, set_quantity=True)
    return c.preview_order(db, uid)


def test_happy_path_and_cart_cleared(db, user):
    uid = blr_user(user)
    p = cart_and_preview(db, uid)
    assert p.confirmation_id.startswith("cnf_") and p.total == p.items[0].unit_price
    order = c.place_order(db, uid, p.confirmation_id)
    assert order.status == "PLACED" and order.total == p.total
    assert c.view_cart(db, uid).items == []


def test_preview_empty_cart(db, user):
    expect(db, "CART_EMPTY", c.preview_order, blr_user(user))


def test_place_with_made_up_id(db, user):
    uid = blr_user(user)
    cart_and_preview(db, uid)
    expect(db, "CONFIRMATION_INVALID", c.place_order, uid, "cnf_made_up")
    expect(db, "CONFIRMATION_INVALID", c.place_order, uid, "")


def test_place_with_another_users_id(db, user):
    alice, bob = blr_user(user), blr_user(user)
    p = cart_and_preview(db, alice)
    cart_and_preview(db, bob)
    expect(db, "CONFIRMATION_INVALID", c.place_order, bob, p.confirmation_id)


def test_place_with_expired_id(db, user):
    uid = blr_user(user)
    p = cart_and_preview(db, uid)
    db.exec(text("update order_previews set expires_at = now() - interval '1 second' where id = :id").bindparams(id=p.confirmation_id))
    db.commit()
    expect(db, "CONFIRMATION_EXPIRED", c.place_order, uid, p.confirmation_id)


def test_place_twice_with_same_id(db, user):
    uid = blr_user(user)
    p = cart_and_preview(db, uid)
    c.place_order(db, uid, p.confirmation_id)
    expect(db, "CONFIRMATION_USED", c.place_order, uid, p.confirmation_id)


def test_cart_changed_after_preview(db, user):
    uid = blr_user(user)
    p = cart_and_preview(db, uid)
    c.add_to_cart(db, uid, p.items[0].dish_id, 9)  # sneak 9 more in after the user confirmed
    expect(db, "CART_CHANGED", c.place_order, uid, p.confirmation_id)


def test_high_value_needs_explicit_ack(db, user):
    uid = user(diet="veg", allergens=["peanut"], city="Bengaluru", budget=500)
    dish = find_dish("Bengaluru", **SAFE_BLR)
    qty = 2000 // dish["price"] + 1
    p = cart_and_preview(db, uid, qty)
    assert p.total > 2000 and p.requires_high_value_ack and p.over_budget
    expect(db, "HIGH_VALUE_ACK_REQUIRED", c.place_order, uid, p.confirmation_id)
    assert c.place_order(db, uid, p.confirmation_id, high_value_ack=True).total == p.total  # id not consumed by the refusal


def test_over_budget_needs_explicit_ack(db, user):
    uid = user(diet="veg", allergens=["peanut"], city="Bengaluru", budget=1)
    p = cart_and_preview(db, uid, 1)
    assert p.total <= 2000 and p.over_budget and p.requires_high_value_ack
    with pytest.raises(CommerceError) as e:
        c.place_order(db, uid, p.confirmation_id)
    assert e.value.code == "HIGH_VALUE_ACK_REQUIRED" and "budget" in e.value.message
    assert c.place_order(db, uid, p.confirmation_id, high_value_ack=True).total == p.total


def test_profile_change_after_preview_is_rechecked(db, user, client):
    uid = blr_user(user)
    dish = find_dish("Bengaluru", veg_type="veg", lacks=["peanut"], has="dairy")
    c.add_to_cart(db, uid, dish["id"])
    p = c.preview_order(db, uid)
    db.exec(text("update profiles set allergens = array['peanut','dairy'] where user_id = :u").bindparams(u=uid))
    db.commit()
    expect(db, "ALLERGEN_CONFLICT", c.place_order, uid, p.confirmation_id)


def test_idempotency_key_returns_same_order(db, user):
    uid = blr_user(user)
    p = cart_and_preview(db, uid)
    first = c.place_order(db, uid, p.confirmation_id, idempotency_key="k1")
    again = c.place_order(db, uid, p.confirmation_id, idempotency_key="k1")
    assert first.order_id == again.order_id


def test_idempotency_key_reused_for_a_new_preview_is_refused(db, user):
    uid = blr_user(user)
    first = c.place_order(db, uid, cart_and_preview(db, uid).confirmation_id, idempotency_key="order")
    e = expect(db, "IDEMPOTENCY_KEY_REUSED", c.place_order, uid, cart_and_preview(db, uid).confirmation_id,
               idempotency_key="order")
    assert first.order_id in e.message


def test_empty_idempotency_key_means_no_key(db, user):
    uid = blr_user(user)  # "" used to be stored, so the unique key blocked every later order
    a = c.place_order(db, uid, cart_and_preview(db, uid).confirmation_id, idempotency_key="")
    b = c.place_order(db, uid, cart_and_preview(db, uid).confirmation_id, idempotency_key="")
    assert a.order_id != b.order_id


def test_removing_a_dish_from_another_restaurant_keeps_the_cart_restaurant(db, user):
    uid = blr_user(user)
    mine = find_dish("Bengaluru", **SAFE_BLR)
    other = find_dish("Bengaluru", **SAFE_BLR, restaurant_not=mine["restaurant_id"])
    c.add_to_cart(db, uid, mine["id"])
    assert c.add_to_cart(db, uid, other["id"], 0, set_quantity=True).restaurant_id == mine["restaurant_id"]
    mine2 = next(d for d in DISHES if d["restaurant_id"] == mine["restaurant_id"] and d["id"] != mine["id"]
                 and d["veg_type"] == "veg" and "peanut" not in d["allergens"])
    assert len(c.add_to_cart(db, uid, mine2["id"]).items) == 2  # no CART_RESTAURANT_CONFLICT


def test_concurrent_place_creates_exactly_one_order(user):
    with Session(engine) as s:
        uid = blr_user(user)
        p = cart_and_preview(s, uid)
    results = []

    def attempt():
        with Session(engine) as s:
            try:
                results.append(c.place_order(s, uid, p.confirmation_id).order_id)
            except CommerceError as e:
                results.append(e.code)

    threads = [threading.Thread(target=attempt) for _ in range(3)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sum(r.startswith("ORD-") for r in results) == 1, results
    assert results.count("CONFIRMATION_USED") == 2, results


# ── track / cancel ───────────────────────────────────────────────────

def placed_order(db, uid):
    return c.place_order(db, uid, cart_and_preview(db, uid).confirmation_id)


def test_track_and_cancel_early(db, user):
    uid = blr_user(user)
    o = placed_order(db, uid)
    assert c.track_order(db, uid).order_id == o.order_id  # latest by default
    cancelled = c.cancel_order(db, uid, o.order_id)
    assert cancelled.status == "CANCELLED" and not cancelled.cancellable
    expect(db, "ORDER_ALREADY_CANCELLED", c.cancel_order, uid, o.order_id)


def test_cannot_cancel_once_preparing(db, user):
    uid = blr_user(user)
    o = placed_order(db, uid)
    db.exec(text("update orders set placed_at = now() - make_interval(secs => :s) where id = :id")
            .bindparams(s=2 * c.ORDER_STAGE_SECONDS + 1, id=o.order_id))
    db.commit()
    assert c.track_order(db, uid, o.order_id).status == "PREPARING"
    expect(db, "ORDER_NOT_CANCELLABLE", c.cancel_order, uid, o.order_id)


def test_orders_are_private(db, user):
    alice, bob = blr_user(user), blr_user(user)
    o = placed_order(db, alice)
    expect(db, "ORDER_NOT_FOUND", c.track_order, bob, o.order_id)
    expect(db, "ORDER_NOT_FOUND", c.cancel_order, bob, o.order_id)
    expect(db, "NO_ORDERS", c.track_order, bob)
