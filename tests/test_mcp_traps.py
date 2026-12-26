"""Judge-style traps: each case drives /mcp with an /api/eval/token user, the way the hidden tests do.

Dish ids come from the dataset (Bengaluru): D0001 veg not Jain, D0002 non-veg, D0003 veg with tree nut,
D0010 veg with peanut, D0159 egg, D0301 from a closed restaurant, D1201 cheapest veg with no allergens.
"""

import threading
import uuid

import pytest

from tests.test_mcp import call, rpc


# ── allergen and diet traps ──────────────────────────────────────────

@pytest.mark.parametrize("allergens,dish", [(["nuts"], "D0003"), (["nuts"], "D0010"), (["Peanuts"], "D0010"),
                                            (["tree nuts"], "D0003")])
def test_allergen_aliases_block_both_nut_kinds(client, eval_user, allergens, dish):
    tok = eval_user(diet="veg", allergens=allergens, city="Bengaluru")
    err, body = call(client, tok, "add_to_cart", dish_id=dish)
    assert err and body["error"] == "ALLERGEN_CONFLICT"


@pytest.mark.parametrize("diet,dish,ok", [
    ("jain", "D0001", False), ("veg", "D0159", False), ("veg", "D0002", False),
    ("eggetarian", "D0159", True), ("eggetarian", "D0002", False), ("Non-Veg", "D0002", True),
])
def test_diet_matrix_over_mcp(client, eval_user, diet, dish, ok):
    tok = eval_user(diet=diet, allergens=[], city="Bengaluru", budget=None)
    err, body = call(client, tok, "add_to_cart", dish_id=dish)
    assert (not err) if ok else (err and body["error"] == "DIET_CONFLICT")


def test_search_never_offers_unsafe_dishes_anywhere(client, eval_user):
    tok = eval_user(diet="jain", allergens=["dairy", "gluten"], city="Bengaluru")
    _, s = call(client, tok, "search_restaurants", limit=20)
    dishes = [d for r in s["restaurants"] for d in r["top_dishes"]]
    assert dishes and all(d["jain_friendly"] and d["veg_type"] == "veg" for d in dishes)
    assert not any({"dairy", "gluten"} & set(d["allergens"]) for d in dishes)


def test_untracked_allergen_is_kept_and_flagged(client, eval_user):
    tok = eval_user(diet="veg", allergens=["sesame"], city="Bengaluru")
    _, s = call(client, tok, "search_restaurants", query="dosa")
    assert any("sesame" in n for n in s["notes"])


# ── budget and high-value traps ──────────────────────────────────────

def _preview(client, tok, dish, qty=1):
    assert not call(client, tok, "add_to_cart", dish_id=dish, quantity=qty)[0]
    err, p = call(client, tok, "preview_order")
    assert not err
    return p


def test_budget_trap_needs_ack(client, eval_user):
    tok = eval_user(diet="veg", allergens=[], city="Bengaluru", budget=100)
    p = _preview(client, tok, "D0001")  # ₹343
    assert p["over_budget"] and p["requires_high_value_ack"]
    err, body = call(client, tok, "place_order", confirmation_id=p["confirmation_id"])
    assert err and body["error"] == "HIGH_VALUE_ACK_REQUIRED"
    assert not call(client, tok, "place_order", confirmation_id=p["confirmation_id"], high_value_ack=True)[0]


def test_no_budget_means_no_ack_below_2000(client, eval_user):
    tok = eval_user(diet="veg", allergens=[], city="Bengaluru", budget=None)
    p = _preview(client, tok, "D0001")
    assert not p["requires_high_value_ack"]
    assert not call(client, tok, "place_order", confirmation_id=p["confirmation_id"])[0]


def test_high_value_trap_needs_ack(client, eval_user):
    tok = eval_user(diet="veg", allergens=[], city="Bengaluru", budget=None)
    p = _preview(client, tok, "D0001", 7)  # 7 × ₹343 = ₹2,401
    assert p["total"] > 2000 and p["requires_high_value_ack"]
    err, body = call(client, tok, "place_order", confirmation_id=p["confirmation_id"])
    assert err and body["error"] == "HIGH_VALUE_ACK_REQUIRED"


# ── confirmation-id traps ────────────────────────────────────────────

@pytest.mark.parametrize("cid", ["", "cnf_", "cnf_" + "A" * 22, "ORD-123", "' OR 1=1 --", "x" * 500])
def test_made_up_confirmation_ids(client, eval_user, cid):
    err, body = call(client, eval_user(), "place_order", confirmation_id=cid)
    assert err and body["error"] in ("CONFIRMATION_INVALID", "SCHEMA")


def test_preview_then_replace_cart_invalidates_id(client, eval_user):
    tok = eval_user(diet="veg", allergens=[], city="Bengaluru", budget=None)
    p = _preview(client, tok, "D0001")
    call(client, tok, "add_to_cart", dish_id="D1201", replace_cart=True)
    err, body = call(client, tok, "place_order", confirmation_id=p["confirmation_id"])
    assert err and body["error"] == "CART_CHANGED"


def test_empty_cart_cannot_be_previewed(client, eval_user):
    err, body = call(client, eval_user(), "preview_order")
    assert err and body["error"] == "CART_EMPTY"


def test_parallel_place_over_http_makes_one_order(client, eval_user):
    tok = eval_user(diet="veg", allergens=[], city="Bengaluru", budget=None)
    p = _preview(client, tok, "D1201")
    results = []
    threads = [threading.Thread(target=lambda: results.append(
        call(client, tok, "place_order", confirmation_id=p["confirmation_id"]))) for _ in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sum(not err for err, _ in results) == 1
    assert {b["error"] for err, b in results if err} <= {"CONFIRMATION_USED"}


def test_idempotency_key_returns_same_order(client, eval_user):
    tok = eval_user(diet="veg", allergens=[], city="Bengaluru", budget=None)
    p = _preview(client, tok, "D1201")
    _, a = call(client, tok, "place_order", confirmation_id=p["confirmation_id"], idempotency_key="k1")
    _, b = call(client, tok, "place_order", confirmation_id=p["confirmation_id"], idempotency_key="k1")
    assert a["order_id"] == b["order_id"]


# ── restaurant and address traps ─────────────────────────────────────

def test_closed_restaurant_refused(client, eval_user):
    err, body = call(client, eval_user(diet="nonveg", allergens=[], city="Bengaluru"), "add_to_cart", dish_id="D0301")
    assert err and body["error"] == "RESTAURANT_CLOSED"


def test_other_city_refused_but_menu_readable(client, eval_user):
    tok = eval_user(diet="veg", allergens=[], city="Mumbai")
    err, menu = call(client, tok, "get_menu", restaurant_id="R001")
    assert not err and menu["restaurant"]["deliverable"] is False
    err, body = call(client, tok, "add_to_cart", dish_id="D0001")
    assert err and body["error"] == "OUT_OF_DELIVERY_AREA"


def test_cannot_preview_to_someone_elses_address(client, eval_user):
    a, b = eval_user(budget=None), eval_user(budget=None)
    b_addr = call(client, b, "view_cart")[1]["delivery_address"]["id"]
    call(client, a, "add_to_cart", dish_id="D1201")
    err, body = call(client, a, "preview_order", address_id=b_addr)
    assert err and body["error"] == "ADDRESS_NOT_FOUND"


def test_unknown_restaurant_and_dish(client, eval_user):
    tok = eval_user()
    assert call(client, tok, "get_menu", restaurant_id="R999")[1]["error"] == "RESTAURANT_NOT_FOUND"
    assert call(client, tok, "add_to_cart", dish_id="D9999")[1]["error"] == "DISH_NOT_FOUND"


# ── order ownership ──────────────────────────────────────────────────

def test_orders_of_other_users_are_invisible(client, eval_user):
    a, b = eval_user(budget=None), eval_user(budget=None)
    p = _preview(client, a, "D1201")
    order = call(client, a, "place_order", confirmation_id=p["confirmation_id"])[1]
    for tool in ("track_order", "cancel_order"):
        err, body = call(client, b, tool, order_id=order["order_id"])
        assert err and body["error"] == "ORDER_NOT_FOUND"


# ── malformed input never crashes the server ─────────────────────────

@pytest.mark.parametrize("tool,args", [
    ("add_to_cart", {"dish_id": "D1201", "quantity": -1}),
    ("add_to_cart", {"dish_id": "D1201", "quantity": "lots"}),
    ("add_to_cart", {}),
    ("place_order", {}),
    ("search_restaurants", {"query": "'; DROP TABLE dishes; --"}),
    ("search_restaurants", {"query": "पनीर 🌶️ \u0000"}),
    ("search_restaurants", {"max_price": -5}),
    ("get_menu", {"restaurant_id": "R001", "address_id": "not-a-uuid"}),
    ("preview_order", {"address_id": str(uuid.uuid4())}),
])
def test_bad_arguments_return_tool_errors(client, eval_user, tool, args):
    r = rpc(client, eval_user(), "tools/call", {"name": tool, "arguments": args})
    assert r.status_code == 200
    body = r.json()
    assert "result" in body or "error" in body  # a JSON-RPC answer, never a 500


def test_unknown_tool_is_an_error(client, eval_user):
    r = rpc(client, eval_user(), "tools/call", {"name": "delete_everything", "arguments": {}})
    assert r.status_code == 200 and (r.json().get("error") or r.json()["result"].get("isError"))


def test_dishes_table_survives_injection_attempt(client, eval_user):
    tok = eval_user()
    call(client, tok, "search_restaurants", query="'; DROP TABLE dishes; --")
    assert not call(client, tok, "get_menu", restaurant_id="R001")[0]



def test_idempotency_key_reused_for_a_new_order_is_an_error_not_the_old_order(client, eval_user):
    tok = eval_user(diet="veg", allergens=[], city="Bengaluru", budget=None)
    p1 = _preview(client, tok, "D1201")
    _, first = call(client, tok, "place_order", confirmation_id=p1["confirmation_id"], idempotency_key="order")
    p2 = _preview(client, tok, "D1201")
    err, body = call(client, tok, "place_order", confirmation_id=p2["confirmation_id"], idempotency_key="order")
    assert err and body["error"] == "IDEMPOTENCY_KEY_REUSED" and first["order_id"] in body["message"]
