"""Group order REST endpoints (bonus). Not MCP tools: the MCP server keeps exactly the 8 required tools."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session

from app import groups
from app.auth import current_user
from app.constants import MAX_QUANTITY
from app.commerce_types import CommerceError
from app.db import get_session
from app.models import User

router = APIRouter(prefix="/api/groups")
NOT_FOUND = {"GROUP_NOT_FOUND"}
FORBIDDEN = {"NOT_GROUP_HOST", "HOST_USES_CART"}


def _call(fn, *args):
    try:
        return fn(*args)
    except CommerceError as e:
        raise HTTPException(404 if e.code in NOT_FOUND else 403 if e.code in FORBIDDEN else 409, e.as_dict())


class ItemIn(BaseModel):
    dish_id: str
    quantity: int = Field(ge=0, le=MAX_QUANTITY, description="Your quantity of this dish; 0 removes it.")


@router.post("")
def create(user: User = Depends(current_user), s: Session = Depends(get_session)):
    """Open your current cart to friends; share the returned code."""
    return _call(groups.create, s, user.id)


@router.get("/{code}")
def view(code: str, user: User = Depends(current_user), s: Session = Depends(get_session)):
    return _call(groups.view, s, user.id, code)


@router.put("/{code}/items")
def set_item(code: str, body: ItemIn, user: User = Depends(current_user), s: Session = Depends(get_session)):
    """Set your own quantity of a dish; checked against your own diet and allergens."""
    return _call(groups.set_item, s, user.id, code, body.dish_id, body.quantity)


@router.delete("/{code}")
def close(code: str, user: User = Depends(current_user), s: Session = Depends(get_session)):
    """Host only: end the group without ordering; members' portions leave the cart."""
    return _call(groups.close, s, user.id, code)
