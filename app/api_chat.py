"""Genie chat over SSE, plus the read endpoints the web UI polls (cart panel, order tracking)."""

import json
import uuid
from collections import defaultdict, deque
from datetime import date, datetime
from typing import Optional
from zoneinfo import ZoneInfo

import anyio
import anyio.to_thread
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from app import commerce, groups
from app.agent import part_of_day, run_turn
from app.auth import bearer_token, current_user, per_minute_limit, streaming_user
from app.config import CHAT_DAILY_BUDGET_USD, CHAT_TURNS_PER_MINUTE
from app.commerce_types import CartView, CommerceError, OrderResult
from app.db import engine, get_session
from app.weather import current_conditions
from app.models import Conversation, Message, Order, OrderItem, Profile, Restaurant, User

router = APIRouter(prefix="/api")


class ChatIn(BaseModel):
    conversation_id: Optional[uuid.UUID] = None
    message: str = Field(min_length=1, max_length=2000)
    group_code: Optional[str] = Field(default=None, max_length=40)  # a friend's open group: Genie can add to it


def _group_context(user_id: uuid.UUID, code: str) -> Optional[dict]:
    """What Genie needs to add dishes for a friend in someone else's open group; None for the host, a closed
    group, or an unknown code (then the turn is an ordinary one)."""
    with Session(engine) as s:
        try:
            g = groups.view(s, user_id, code)
        except CommerceError:
            return None
    if g["is_host"] or g["status"] != "open":
        return None
    mine = ", ".join(f"{i['quantity']} x {i['name']} [{i['dish_id']}]" for i in g["items"] if i["mine"]) or "none yet"
    return {"code": code, "host": g["host"], "restaurant": g["restaurant"]["name"],
            "restaurant_id": g["restaurant"]["id"], "mine": mine}


def _group_set(user_id: uuid.UUID, code: str, dish_id: str, quantity: int) -> tuple[bool, dict]:
    with Session(engine) as s:
        try:
            g = groups.set_item(s, user_id, code, dish_id, quantity)
        except CommerceError as e:
            return True, e.as_dict()
    return False, {"your_items": [{k: i[k] for k in ("dish_id", "name", "quantity", "line_total")} for i in g["items"] if i["mine"]],
                   "bill_split": g["split"], "restaurant": g["restaurant"]["name"]}


def _load(user_id: uuid.UUID, conversation_id: Optional[uuid.UUID], first_message: str) -> tuple[uuid.UUID, dict, list[dict]]:
    with Session(engine) as s:
        p = s.get(Profile, user_id)
        profile = {"diet": p.diet, "allergens": list(p.allergens), "city": p.city, "budget": p.budget,
                   "recent_orders": _recent_orders(s, user_id)}
        if conversation_id is None:
            conv = Conversation(user_id=user_id, title=first_message[:80])
            s.add(conv)
            s.commit()
            return conv.id, profile, []
        conv, messages = _own_conversation(s, user_id, conversation_id)
        return conv.id, profile, messages


def _own_conversation(s: Session, user_id: uuid.UUID, conversation_id: uuid.UUID) -> tuple[Conversation, list[dict]]:
    conv = s.get(Conversation, conversation_id)
    if conv is None or conv.user_id != user_id:
        raise HTTPException(404, "conversation not found")
    rows = s.exec(select(Message).where(Message.conversation_id == conv.id).order_by(Message.id)).all()
    return conv, [r.content for r in rows]


def _recent_orders(s: Session, user_id: uuid.UUID, n: int = 5) -> list[str]:
    """Short summaries of the user's last orders, for "the usual?" (G2)."""
    orders = s.exec(select(Order).where(Order.user_id == user_id, Order.cancelled_at.is_(None))
                    .order_by(Order.placed_at.desc()).limit(n)).all()
    items: dict[str, list[OrderItem]] = defaultdict(list)
    for i in s.exec(select(OrderItem).where(OrderItem.order_id.in_([o.id for o in orders]))).all():
        items[i.order_id].append(i)
    names = dict(s.exec(select(Restaurant.id, Restaurant.name)
                        .where(Restaurant.id.in_({o.restaurant_id for o in orders}))).all())
    return [f"{o.placed_at:%d %b}: {names[o.restaurant_id]} [{o.restaurant_id}] — "
            + ", ".join(f"{i.quantity} × {i.name} [{i.dish_id}]" for i in items[o.id]) + f" (₹{o.total})"
            for o in orders]


def _save(conversation_id: uuid.UUID, new: list[dict]) -> None:
    with Session(engine) as s:
        s.add_all(Message(conversation_id=conversation_id, role=m["role"], content=m) for m in new)
        s.commit()


def _complete(new: list[dict]) -> list[dict]:
    """The longest prefix of a turn's messages with no tool call left unanswered, so the stored history stays
    valid for the next turn. Starts with the user's message (run_turn appends it first)."""
    keep, waiting = 0, set()
    for i, m in enumerate(new):
        waiting |= {tc["id"] for tc in m.get("tool_calls") or []}
        if m["role"] == "tool":
            waiting.discard(m["tool_call_id"])
        if not waiting:
            keep = i + 1
    return new[:keep]


_recent_turns: dict[uuid.UUID, deque] = {}  # user id -> start times of their recent turns
_spend = {"day": date.today(), "usd": 0.0}  # model spend so far today, added after every model call


def _add_spend(usd: float) -> None:
    _spend["usd"] += usd


def _check_limits(user_id: uuid.UUID) -> None:
    """Refuse a turn before any model call if this user is looping or today's model budget is spent."""
    if _spend["day"] != date.today():
        _spend.update(day=date.today(), usd=0.0)
    if _spend["usd"] >= CHAT_DAILY_BUDGET_USD:
        raise HTTPException(429, "Genie's daily model budget for this demo is used up; it resets tomorrow. "
                                 "The MCP server and the rest of the API still work.")
    per_minute_limit(_recent_turns, user_id, CHAT_TURNS_PER_MINUTE,
                     f"Too many messages: at most {CHAT_TURNS_PER_MINUTE} a minute. Please wait a moment.")


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event, default=str)}\n\n"


@router.post("/chat")
async def chat(body: ChatIn, user: User = Depends(streaming_user), token: str = Depends(bearer_token)):
    _check_limits(user.id)
    conv_id, profile, history = await anyio.to_thread.run_sync(_load, user.id, body.conversation_id, body.message)
    group = await anyio.to_thread.run_sync(_group_context, user.id, body.group_code) if body.group_code else None

    async def group_add(dish_id: str, quantity: int) -> tuple[bool, dict]:
        return await anyio.to_thread.run_sync(_group_set, user.id, group["code"], dish_id, quantity)

    async def stream():
        yield _sse({"type": "conversation", "id": str(conv_id)})
        messages = list(history)
        new = None
        try:
            async for event in run_turn(token, profile, messages, body.message, on_cost=_add_spend,
                                        group=group, group_add=group_add if group else None):
                yield _sse(event)
            new = messages[len(history):]
        except Exception:
            sorry = "Sorry, something went wrong on my side. Please try again."
            new = _complete(messages[len(history):]) + [{"role": "assistant", "content": sorry}]
            yield _sse({"type": "error", "message": sorry})
        finally:
            if new is None:  # the client went away mid-turn; keep what happened (it may include a placed order)
                new = _complete(messages[len(history):])
            with anyio.CancelScope(shield=True):  # a disconnect cancels this task; the save must still run
                await anyio.to_thread.run_sync(_save, conv_id, new)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@router.get("/conversations/{conversation_id}")
def conversation(conversation_id: uuid.UUID, user: User = Depends(current_user), s: Session = Depends(get_session)):
    """The stored messages, for re-rendering a chat after a page reload."""
    conv, messages = _own_conversation(s, user.id, conversation_id)
    return {"id": conv.id, "title": conv.title, "messages": messages}


@router.get("/cart", response_model=CartView)
def cart(user: User = Depends(current_user), s: Session = Depends(get_session)):
    return commerce.view_cart(s, user.id)


@router.get("/orders/track", response_model=OrderResult)
def track(order_id: Optional[str] = None, user: User = Depends(current_user), s: Session = Depends(get_session)):
    try:
        return commerce.track_order(s, user.id, order_id)
    except CommerceError as e:
        raise HTTPException(404, e.as_dict())


@router.get("/orders/{order_id}/events")
async def order_events(order_id: str, user: User = Depends(streaming_user)):
    """SSE: the order now, then again on every status change, until it is delivered or cancelled (G3)."""
    def snapshot() -> OrderResult:
        with Session(engine) as s:
            return commerce.track_order(s, user.id, order_id)

    try:
        first = await anyio.to_thread.run_sync(snapshot)
    except CommerceError as e:
        raise HTTPException(404, e.as_dict())

    async def stream():
        order, last = first, None
        while True:
            if order.status != last:
                yield _sse({"type": "order", "order": order.model_dump(mode="json")})
                last = order.status
            if order.status in ("DELIVERED", "CANCELLED"):
                return
            await anyio.sleep(2)
            order = await anyio.to_thread.run_sync(snapshot)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


def _city(user_id: uuid.UUID) -> str:
    with Session(engine) as s:
        return s.get(Profile, user_id).city


@router.get("/context")
async def context(user: User = Depends(streaming_user)):
    """Time of day and weather in the user's city, the same facts Genie's prompt gets, for the page to adapt to."""
    city = await anyio.to_thread.run_sync(_city, user.id)
    return {"city": city, "part_of_day": part_of_day(datetime.now(ZoneInfo("Asia/Kolkata"))),
            "weather": await current_conditions(city)}

