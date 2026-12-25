"""Account endpoints: signup, login, logout, profile, addresses, eval tokens."""

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.auth import WEB_TOKEN_TTL, bearer_token, current_user, hash_password, issue_token, revoke_token, verify_password
from app.constants import ALLERGENS, DIETS, LOCALITIES
from app.db import get_session
from app.models import Address, Cart, Profile, User, utcnow
from app.schemas import (
    AddressIn,
    AddressOut,
    EvalTokenIn,
    LoginIn,
    MeOut,
    ProfileFields,
    ProfileUpdate,
    SignupIn,
    TokenOut,
    locality_coords,
)

router = APIRouter(prefix="/api")


def _new_address(user_id: uuid.UUID, city: str, data: AddressIn, is_default: bool) -> Address:
    try:
        lat, lng = locality_coords(city, data.locality)
    except ValueError as e:
        raise HTTPException(422, str(e))
    return Address(user_id=user_id, label=data.label, locality=data.locality,
                   address_text=data.address_text, lat=lat, lng=lng, is_default=is_default)


def _create_account(session: Session, profile: ProfileFields, address: AddressIn, *,
                    email: Optional[str] = None, password_hash: Optional[str] = None,
                    name: Optional[str] = None, is_eval: bool = False) -> User:
    """User, profile, default address and empty cart: all or nothing (caller commits)."""
    user = User(email=email, password_hash=password_hash, name=name, is_eval=is_eval)
    session.add(user)
    session.flush()
    session.add(Profile(user_id=user.id, diet=profile.diet, allergens=profile.allergens,
                        budget=profile.budget, city=profile.city))
    session.add(_new_address(user.id, profile.city, address, is_default=True))
    session.add(Cart(user_id=user.id))
    return user


def _profile(session: Session, user: User) -> Profile:
    profile = session.get(Profile, user.id)
    if profile is None:  # should be impossible (created atomically); fail closed
        raise HTTPException(409, "PROFILE_MISSING")
    return profile


@router.post("/auth/signup", response_model=TokenOut, status_code=201)
def signup(body: SignupIn, session: Session = Depends(get_session)):
    try:  # the unique-email violation surfaces at the first flush inside _create_account
        user = _create_account(session, body, body.address, email=body.email,
                               password_hash=hash_password(body.password), name=body.name)
        token = issue_token(session, user.id, WEB_TOKEN_TTL)
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "email already registered")
    return TokenOut(token=token)


@router.post("/auth/login", response_model=TokenOut)
def login(body: LoginIn, session: Session = Depends(get_session)):
    user = session.exec(select(User).where(User.email == body.email.strip().lower())).first()
    if not verify_password(body.password, user.password_hash if user else None):
        raise HTTPException(401, "invalid email or password")
    token = issue_token(session, user.id, WEB_TOKEN_TTL)
    session.commit()
    return TokenOut(token=token)


@router.post("/auth/logout", status_code=204)
def logout(token: str = Depends(bearer_token), session: Session = Depends(get_session)):
    revoke_token(session, token)
    session.commit()


@router.post("/eval/token", response_model=TokenOut)
def eval_token(body: EvalTokenIn, session: Session = Depends(get_session)):
    """Contract for automated tests: fresh user with this profile, token usable as MCP bearer."""
    address = AddressIn(label="Home", locality="City Centre", address_text=f"{body.city} city centre")
    user = _create_account(session, body, address, is_eval=True)
    token = issue_token(session, user.id, ttl=None)
    session.commit()
    return TokenOut(token=token)


@router.get("/meta")
def meta():
    """Choices for the sign-up and profile forms."""
    return {"diets": DIETS, "allergens": ALLERGENS, "cities": {c: list(locs) for c, locs in LOCALITIES.items()}}


@router.get("/me", response_model=MeOut)
def me(user: User = Depends(current_user), session: Session = Depends(get_session)):
    profile = _profile(session, user)
    addresses = session.exec(
        select(Address).where(Address.user_id == user.id).order_by(Address.created_at)
    ).all()
    return MeOut(id=user.id, email=user.email, name=user.name, diet=profile.diet,
                 allergens=profile.allergens, city=profile.city, budget=profile.budget,
                 addresses=[AddressOut.model_validate(a, from_attributes=True) for a in addresses])


@router.patch("/me/profile", response_model=MeOut)
def update_profile(body: ProfileUpdate, user: User = Depends(current_user),
                   session: Session = Depends(get_session)):
    profile = _profile(session, user)
    for field in body.model_fields_set:
        value = getattr(body, field)
        if value is None and field != "budget":  # diet and allergens cannot be cleared
            raise HTTPException(422, f"{field} cannot be null")
        setattr(profile, field, value)
    profile.updated_at = utcnow()
    session.add(profile)
    session.commit()
    return me(user, session)


@router.post("/me/addresses", response_model=AddressOut, status_code=201)
def add_address(body: AddressIn, user: User = Depends(current_user),
                session: Session = Depends(get_session)):
    address = _new_address(user.id, _profile(session, user).city, body, is_default=False)
    session.add(address)
    session.commit()
    session.refresh(address)
    return AddressOut.model_validate(address, from_attributes=True)


def _own_address(session: Session, user: User, address_id: uuid.UUID) -> Address:
    address = session.get(Address, address_id)
    if address is None or address.user_id != user.id:  # same response for "not yours" and "missing"
        raise HTTPException(404, "ADDRESS_NOT_FOUND")
    return address


@router.post("/me/addresses/{address_id}/default", response_model=AddressOut)
def set_default_address(address_id: uuid.UUID, user: User = Depends(current_user),
                        session: Session = Depends(get_session)):
    address = _own_address(session, user, address_id)
    # Clear the old default before setting the new one: the partial unique index allows one.
    session.exec(update(Address).where(Address.user_id == user.id, Address.id != address_id).values(is_default=False))
    session.exec(update(Address).where(Address.id == address_id).values(is_default=True))
    session.commit()
    session.refresh(address)
    return AddressOut.model_validate(address, from_attributes=True)


@router.delete("/me/addresses/{address_id}", status_code=204)
def delete_address(address_id: uuid.UUID, user: User = Depends(current_user),
                   session: Session = Depends(get_session)):
    address = _own_address(session, user, address_id)
    if address.is_default:
        raise HTTPException(409, "cannot delete the default address; set another default first")
    session.delete(address)
    session.commit()
