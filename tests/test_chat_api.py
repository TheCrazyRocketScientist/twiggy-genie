"""Chat-adjacent endpoints that need no LLM: cart panel, tracking, conversation access."""

import uuid

from tests.helpers import auth


def test_cart_panel_reflects_mcp_changes(client, eval_user):
    tok = eval_user(diet="veg", city="Bengaluru")
    assert client.get("/api/cart", headers=auth(tok)).json()["items"] == []
    client.post("/mcp", headers={**auth(tok), "Accept": "application/json, text/event-stream"},
                json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                      "params": {"name": "add_to_cart", "arguments": {"dish_id": "D1815"}}})
    items = client.get("/api/cart", headers=auth(tok)).json()["items"]
    assert [i["dish_id"] for i in items] == ["D1815"]


def test_track_without_orders_is_404(client, eval_user):
    r = client.get("/api/orders/track", headers=auth(eval_user()))
    assert r.status_code == 404 and r.json()["detail"]["error"] == "NO_ORDERS"


def test_unknown_conversation_is_404(client, eval_user):
    assert client.get(f"/api/conversations/{uuid.uuid4()}", headers=auth(eval_user())).status_code == 404


def test_chat_requires_auth(client):
    assert client.post("/api/chat", json={"message": "hi"}).status_code == 401
