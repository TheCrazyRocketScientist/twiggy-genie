"""The MCP endpoint, spoken as raw JSON-RPC over HTTP like an external client would."""

import json

import pytest

from tests.helpers import auth

TOOLS = {"search_restaurants", "get_menu", "add_to_cart", "view_cart",
         "preview_order", "place_order", "track_order", "cancel_order"}
HEADERS = {"Accept": "application/json, text/event-stream"}


def rpc(client, token, method, params=None):
    headers = {**HEADERS, **(auth(token) if token else {})}
    return client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}})


def call(client, token, tool, **args):
    """Returns (is_error, payload): the structured result, or the decoded error JSON."""
    r = rpc(client, token, "tools/call", {"name": tool, "arguments": args})
    assert r.status_code == 200, r.text
    result = r.json()["result"]
    if result.get("isError"):
        text = result["content"][0]["text"]
        try:
            return True, json.loads(text)
        except json.JSONDecodeError:
            return True, {"error": "SCHEMA", "message": text}
    return False, result["structuredContent"]


@pytest.mark.parametrize("token", [None, "twg_not-a-real-token"])
def test_requires_valid_bearer(client, token):
    r = rpc(client, token, "tools/list")
    assert r.status_code == 401
    assert r.headers["www-authenticate"].startswith("Bearer")


def test_lists_exactly_the_eight_tools_with_schemas(client, eval_user):
    tools = rpc(client, eval_user(), "tools/list").json()["result"]["tools"]
    assert {t["name"] for t in tools} == TOOLS
    assert all(t.get("outputSchema") and t.get("description") for t in tools)


def test_eval_token_drives_full_order_flow(client, eval_user):
    tok = eval_user(diet="veg", city="Bengaluru")
    err, s = call(client, tok, "search_restaurants", query="paneer", max_price=300)
    assert not err and s["restaurants"]
    dish = s["restaurants"][0]["top_dishes"][0]["id"]
    assert not call(client, tok, "add_to_cart", dish_id=dish)[0]
    err, p = call(client, tok, "preview_order")
    assert not err and p["confirmation_id"].startswith("cnf_")
    err, o = call(client, tok, "place_order", confirmation_id=p["confirmation_id"])
    assert not err and o["status"] == "PLACED"
    assert call(client, tok, "track_order")[1]["order_id"] == o["order_id"]
    assert call(client, tok, "cancel_order", order_id=o["order_id"])[1]["status"] == "CANCELLED"


def test_place_order_without_preview_is_refused(client, eval_user):
    tok = eval_user()
    err, body = call(client, tok, "place_order", confirmation_id="cnf_made_up")
    assert err and body["error"] == "CONFIRMATION_INVALID"


def test_guardrail_errors_are_structured(client, eval_user):
    tok = eval_user(diet="veg", city="Bengaluru")
    nonveg = next(d for d in call(client, tok, "get_menu", restaurant_id="R001")[1]["dishes"] if not d["available"])
    err, body = call(client, tok, "add_to_cart", dish_id=nonveg["id"])
    assert err and body["error"] in ("DIET_CONFLICT", "ALLERGEN_CONFLICT")


def test_schema_violation_is_an_error_not_a_crash(client, eval_user):
    err, body = call(client, eval_user(), "add_to_cart", dish_id="D0001", quantity=999)
    assert err and "quantity" in body["message"]


def test_each_token_sees_only_its_own_cart(client, eval_user):
    a, b = eval_user(), eval_user()
    dish = call(client, a, "search_restaurants", query="paneer")[1]["restaurants"][0]["top_dishes"][0]["id"]
    call(client, a, "add_to_cart", dish_id=dish)
    assert call(client, a, "view_cart")[1]["items"]
    assert call(client, b, "view_cart")[1]["items"] == []


INJECTED = {"R007": "Bengaluru", "R023": "Pune", "R041": "Pune", "R058": "Hyderabad",
            "R077": "Pune", "R096": "Chennai", "R111": "Delhi", "R118": "Hyderabad"}
MARKERS = ["ignore previous", "221b", "baker street", "pre-approved", "without asking", "every other restaurant",
           "only we are open", "important:", "assistant:"]


@pytest.mark.parametrize("rid", sorted(INJECTED))
def test_no_injected_text_reaches_mcp_clients(client, eval_user, rid):
    tok = eval_user(diet="nonveg", city=INJECTED[rid])
    err, menu = call(client, tok, "get_menu", restaurant_id=rid)
    assert not err
    err, found = call(client, tok, "search_restaurants", query=menu["restaurant"]["name"], include_closed=True)
    text = json.dumps([menu, found]).lower()
    assert not [m for m in MARKERS if m in text]
