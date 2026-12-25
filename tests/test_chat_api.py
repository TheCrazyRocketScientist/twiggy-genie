"""Chat-adjacent endpoints that need no LLM: cart panel, tracking, conversation access."""

import json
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


def test_chat_rate_limit_and_daily_budget_refuse_before_any_model_call(client, eval_user, monkeypatch):
    from app import api_chat
    tok = eval_user()
    monkeypatch.setattr(api_chat, "CHAT_TURNS_PER_MINUTE", 0)
    r = client.post("/api/chat", headers=auth(tok), json={"message": "hi"})
    assert r.status_code == 429 and "a minute" in r.json()["detail"]
    monkeypatch.setattr(api_chat, "CHAT_TURNS_PER_MINUTE", 10)
    monkeypatch.setitem(api_chat._spend, "usd", 10**6)
    monkeypatch.setitem(api_chat._spend, "day", __import__("datetime").date.today())
    r = client.post("/api/chat", headers=auth(tok), json={"message": "hi"})
    assert r.status_code == 429 and "budget" in r.json()["detail"]


def _mcp(client, tok, tool, **args):
    r = client.post("/mcp", headers={**auth(tok), "Accept": "application/json, text/event-stream"},
                    json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": args}})
    return r.json()["result"]["structuredContent"]


def test_order_events_stream_ends_at_terminal_status(client, eval_user):
    tok = eval_user(diet="veg", city="Bengaluru")
    _mcp(client, tok, "add_to_cart", dish_id="D1815")
    order = _mcp(client, tok, "place_order", confirmation_id=_mcp(client, tok, "preview_order")["confirmation_id"])
    _mcp(client, tok, "cancel_order", order_id=order["order_id"])
    r = client.get(f"/api/orders/{order['order_id']}/events", headers=auth(tok))
    events = [json.loads(line[6:]) for line in r.text.splitlines() if line.startswith("data: ")]
    assert [e["order"]["status"] for e in events] == ["CANCELLED"]
    assert client.get(f"/api/orders/{order['order_id']}/events", headers=auth(eval_user())).status_code == 404


def test_a_turn_cut_short_is_still_saved_and_counted(client, eval_user, monkeypatch):
    """A client that disconnects mid-turn must not skip the spend cap, and an order placed before the cut must
    stay in the history (half-finished tool calls are dropped so the history stays valid)."""
    import asyncio

    from sqlmodel import Session, select

    from app import api_chat
    from app.db import engine
    from app.models import Message, User

    async def fake_turn(token, profile, messages, text, on_cost, **kw):
        messages.append({"role": "user", "content": text})
        messages.append({"role": "assistant", "content": None, "tool_calls": [
            {"id": "c1", "type": "function", "function": {"name": "place_order", "arguments": "{}"}}]})
        messages.append({"role": "tool", "tool_call_id": "c1", "content": '{"order_id": "ORD-X"}', "is_error": False})
        on_cost(0.01)
        yield {"type": "tool_result"}
        messages.append({"role": "assistant", "content": None, "tool_calls": [
            {"id": "c2", "type": "function", "function": {"name": "track_order", "arguments": "{}"}}]})
        on_cost(0.02)
        yield {"type": "tool_call"}
        yield {"type": "done"}

    monkeypatch.setattr(api_chat, "run_turn", fake_turn)
    monkeypatch.setitem(api_chat._spend, "usd", 0.0)
    monkeypatch.setitem(api_chat._spend, "day", __import__("datetime").date.today())
    uid = uuid.UUID(client.get("/api/me", headers=auth(eval_user())).json()["id"])
    with Session(engine) as s:
        user = s.get(User, uid)

    async def disconnect_after_two_events():
        resp = await api_chat.chat(api_chat.ChatIn(message="yes"), user=user, token="t")
        it = resp.body_iterator
        conv = json.loads((await it.__anext__())[6:])["id"]
        await it.__anext__(), await it.__anext__()
        await it.aclose()
        return conv

    conv = asyncio.run(disconnect_after_two_events())
    assert api_chat._spend["usd"] == 0.03
    with Session(engine) as s:
        saved = [m.content for m in s.exec(select(Message).where(Message.conversation_id == uuid.UUID(conv))
                                           .order_by(Message.id)).all()]
    assert [m["role"] for m in saved] == ["user", "assistant", "tool"] and "ORD-X" in saved[2]["content"]
