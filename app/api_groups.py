"""Group order REST endpoints (bonus). Not MCP tools: the MCP server keeps exactly the 8 required tools."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlmodel import Session

from app import groups
from app.api_account import _create_account
from app.auth import WEB_TOKEN_TTL, current_user, issue_token
from app.constants import MAX_QUANTITY
from app.commerce_types import CommerceError
from app.db import get_session
from app.models import GroupOrder, Profile, User
from app.schemas import AddressIn, ProfileFields, TokenOut, normalize_allergens, normalize_diet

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


class GuestIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    diet: str
    allergens: list[str] = []

    _diet = field_validator("diet")(lambda v: normalize_diet(v))
    _allergens = field_validator("allergens")(lambda v: normalize_allergens(v))


@router.post("/{code}/guest", response_model=TokenOut)
def join_as_guest(code: str, body: GuestIn, s: Session = Depends(get_session)):
    """No sign-up: a temporary account for a friend with an invite link, with their own diet and allergens (so their
    dishes are checked against them) in the host's city. Only works while the group is open."""
    group = s.get(GroupOrder, code)
    if group is None or group.status != "open":
        raise HTTPException(404, {"code": "GROUP_NOT_FOUND", "message": "This group order is not open."})
    city = s.get(Profile, group.host_user_id).city
    profile = ProfileFields(diet=body.diet, allergens=body.allergens, city=city)
    address = AddressIn(label="Home", locality="City Centre", address_text=f"{city} city centre")
    user = _create_account(s, profile, address, name=body.name.strip() or "Guest", is_eval=True)
    token = issue_token(s, user.id, WEB_TOKEN_TTL)
    s.commit()
    return TokenOut(token=token)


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
