"""Commerce operations shared by the REST API, the MCP server and tests.

Every function takes the caller's user_id and only ever touches that user's
cart, previews and orders. Rule violations raise CommerceError with a stable
code; the caller's transaction is rolled back, so nothing is half-applied.
"""

import math
import secrets
import uuid
from collections import Counter
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import delete, func
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.config import ORDER_STAGE_SECONDS
from app.constants import HIGH_VALUE_THRESHOLD, MAX_QUANTITY, PREVIEW_TTL_SECONDS
from app.commerce_types import (
    AddressBrief, CartLine, CartView, CommerceError, DishOut, MenuResult, OrderResult,
    PreviewResult, RestaurantMatch, RestaurantOut, SearchResult, TimelineEntry,
)
from app.guardrails import block_reason, untracked_allergens
from app.models import (
    Address, Cart, CartItem, Dish, GroupItem, GroupOrder, Order, OrderItem, OrderPreview, Profile, Restaurant, User,
    utcnow,
)

# ── ETA ──────────────────────────────────────────────────────────────
# ETA = prep_minutes + PICKUP_BUFFER + haversine distance at CITY_SPEED.
CITY_SPEED_KMPH = 20.0
PICKUP_BUFFER_MIN = 5


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    p = math.pi / 180
    a = math.sin((lat2 - lat1) * p / 2) ** 2 + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lng2 - lng1) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(a))


def eta_minutes(prep_minutes: int, distance_km: float) -> int:
    return math.ceil(prep_minutes + PICKUP_BUFFER_MIN + distance_km / CITY_SPEED_KMPH * 60)


# ── Order status simulator ───────────────────────────────────────────
# Status is derived from placed_at, never stored: nothing to keep in sync.
STAGES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
CANCELLABLE = {"PLACED", "ACCEPTED"}


def status_at(placed_at: datetime, cancelled_at: Optional[datetime], now: datetime) -> str:
    if cancelled_at is not None:
        return "CANCELLED"
    elapsed = (now - placed_at).total_seconds()
    return STAGES[min(max(int(elapsed // ORDER_STAGE_SECONDS), 0), len(STAGES) - 1)]


# ── Shared helpers ───────────────────────────────────────────────────


def _profile(session: Session, user_id: uuid.UUID) -> Profile:
    profile = session.get(Profile, user_id)
    if profile is None:  # fail closed: never assume "no allergens"
        raise CommerceError("PROFILE_MISSING", "No profile found for this user; cannot check diet or allergens.")
    return profile


def _address(session: Session, user_id: uuid.UUID, address_id: Optional[uuid.UUID]) -> Address:
    if address_id is None:
        address = session.exec(select(Address).where(Address.user_id == user_id, Address.is_default)).first()
    else:
        address = session.get(Address, address_id)
        if address is not None and address.user_id != user_id:
            address = None
    if address is None:
        raise CommerceError("ADDRESS_NOT_FOUND", "That address does not exist on your account.")
    return address


def _address_str(a: Address) -> str:
    return f"{a.label}: {a.address_text}, {a.locality}"


def _brief(a: Address) -> AddressBrief:
    return AddressBrief(id=a.id, label=a.label, locality=a.locality, address_text=a.address_text, is_default=a.is_default)


def _restaurant_out(r: Restaurant, profile: Profile, address: Address) -> RestaurantOut:
    return RestaurantOut(
        id=r.id, name=r.name, city=r.city, cuisine=r.cuisine, rating=r.rating, price_band=r.price_band,
        is_open=r.is_open, open_hours=r.open_hours, description=r.description_safe,
        distance_km=round(haversine_km(address.lat, address.lng, r.lat, r.lng), 1),
        deliverable=r.is_open and r.city == profile.city,
    )


def _dish_out(d: Dish, profile: Profile, distance_km: float) -> DishOut:
    block = block_reason(d, profile.diet, profile.allergens)
    return DishOut(
        id=d.id, name=d.name, veg_type=d.veg_type, jain_friendly=d.jain_friendly, spice_level=d.spice_level,
        allergens=d.allergens, price=d.price, prep_minutes=d.prep_minutes, rating=d.rating,
        eta_minutes=eta_minutes(d.prep_minutes, distance_km), available=block is None,
        blocked_code=block.code if block else None, blocked_reason=block.message if block else None,
    )


def _untracked_note(profile: Profile) -> list[str]:
    missing = untracked_allergens(profile.allergens)
    if not missing:
        return []
    return [f"Twiggy has no allergen data for {', '.join(missing)}; dishes cannot be checked for it. "
            "Tell the user and let them decide."]


def _lock_cart(session: Session, user_id: uuid.UUID) -> Cart:
    cart = session.exec(select(Cart).where(Cart.user_id == user_id).with_for_update()).first()
    if cart is None:
        cart = Cart(user_id=user_id)
        session.add(cart)
        session.flush()
    return cart


def _cart_lines(session: Session, user_id: uuid.UUID) -> list[tuple[CartItem, Dish]]:
    return list(session.exec(
        select(CartItem, Dish).join(Dish, Dish.id == CartItem.dish_id)
        .where(CartItem.user_id == user_id).order_by(Dish.id)
    ).all())


def _open_group(session: Session, host_id: uuid.UUID) -> Optional[GroupOrder]:
    return session.exec(select(GroupOrder).where(GroupOrder.host_user_id == host_id,
                                                 GroupOrder.status == "open")).first()


def _member_portions(session: Session, host_id: uuid.UUID) -> dict[str, list[tuple[uuid.UUID, int]]]:
    """dish_id -> [(member user id, quantity)] for the host's open group order; empty without one."""
    group = _open_group(session, host_id)
    out: dict[str, list[tuple[uuid.UUID, int]]] = {}
    if group:
        for gi in session.exec(select(GroupItem).where(GroupItem.group_code == group.code)).all():
            out.setdefault(gi.dish_id, []).append((gi.member_user_id, gi.quantity))
    return out


def _portion_blocks(session: Session, user_id: uuid.UUID, profile: Profile, lines: list[tuple[CartItem, Dish]],
                    portions: Optional[dict[str, list[tuple[uuid.UUID, int]]]] = None) -> list[tuple[Dish, object, str]]:
    """Every portion in the cart checked against the person who will eat it: group members' portions against
    their own (current) profiles, the rest against the cart owner's. Without a group order this is exactly the
    owner-only check."""
    if portions is None:
        portions = _member_portions(session, user_id)
    blocks, names = [], {}
    for item, d in lines:
        members = portions.get(d.id, [])
        if item.quantity > sum(q for _, q in members):  # the owner eats the rest
            if block := block_reason(d, profile.diet, profile.allergens):
                blocks.append((d, block, "you"))
        for member_id, _ in members:
            member = _profile(session, member_id)
            if block := block_reason(d, member.diet, member.allergens):
                if member_id not in names:
                    names[member_id] = session.get(User, member_id).name or "a group member"
                blocks.append((d, block, names[member_id]))
    return blocks


def _line(item: CartItem, d: Dish) -> CartLine:
    return CartLine(dish_id=d.id, name=d.name, unit_price=d.price, quantity=item.quantity,
                    line_total=d.price * item.quantity, veg_type=d.veg_type,
                    spice_level=d.spice_level, allergens=d.allergens)


# ── Search & menu ────────────────────────────────────────────────────


def search_restaurants(
    session: Session, user_id: uuid.UUID, *, query: Optional[str] = None, cuisine: Optional[str] = None,
    max_price: Optional[int] = None, min_rating: Optional[float] = None, max_eta_minutes: Optional[int] = None,
    min_spice: Optional[int] = None, max_spice: Optional[int] = None, veg_only: bool = False,
    address_id: Optional[uuid.UUID] = None, include_closed: bool = False, limit: int = 5, dishes_per_restaurant: int = 5,
) -> SearchResult:
    """Restaurants in the user's city with dishes matching the filters AND safe for the user."""
    profile = _profile(session, user_id)
    address = _address(session, user_id, address_id)
    words = (query or "").lower().split()
    rows = session.exec(
        select(Dish, Restaurant).join(Restaurant, Restaurant.id == Dish.restaurant_id)
        .where(Restaurant.city == profile.city)
    ).all()

    hidden: Counter = Counter()
    closed_matches: set[str] = set()
    matches: dict[str, list[DishOut]] = {}
    restaurants: dict[str, Restaurant] = {}
    for d, r in rows:
        # A query naming a restaurant ("Tadka Cafe 73") matches its whole menu. Otherwise words are scored
        # against dish name and cuisine only: restaurant names here don't reflect what they serve.
        if words and all(w in r.name.lower() for w in words):
            score = len(words)
        else:
            score = sum(w in f"{d.name} {r.cuisine}".lower() for w in words)
        if words and not score:
            continue
        if cuisine and r.cuisine.lower() != cuisine.lower():
            continue
        if min_rating is not None and r.rating < min_rating:
            continue
        if veg_only and d.veg_type != "veg":
            continue
        if max_price is not None and d.price > max_price:
            continue
        if min_spice is not None and d.spice_level < min_spice:
            continue
        if max_spice is not None and d.spice_level > max_spice:
            continue
        distance = haversine_km(address.lat, address.lng, r.lat, r.lng)
        if max_eta_minutes is not None and eta_minutes(d.prep_minutes, distance) > max_eta_minutes:
            continue
        block = block_reason(d, profile.diet, profile.allergens)
        if block:
            hidden[_hidden_key(d, block.code, profile)] += 1
            continue
        if not r.is_open and not include_closed:
            closed_matches.add(r.name)
            continue
        matches.setdefault(r.id, []).append((score, _dish_out(d, profile, distance)))
        restaurants[r.id] = r

    # Any query word matches; dishes matching more of the words rank first.
    results, best = [], {}
    for rid, scored in matches.items():
        r = restaurants[rid]
        scored.sort(key=lambda sd: (-sd[0], -sd[1].rating, sd[1].price))
        dishes = [d for _, d in scored]
        best[rid] = scored[0][0]
        out = _restaurant_out(r, profile, address)
        results.append(RestaurantMatch(**out.model_dump(), fastest_eta_minutes=min(x.eta_minutes for x in dishes),
                                       matching_dish_count=len(dishes), top_dishes=dishes[:dishes_per_restaurant]))
    results.sort(key=lambda m: (-best[m.id], not m.is_open, -m.rating, m.fastest_eta_minutes))

    notes = _untracked_note(profile)
    if cuisine and not any(r.cuisine.lower() == cuisine.lower() for _, r in rows):
        cuisines = sorted({r.cuisine for _, r in rows})
        notes.append(f"There are no {cuisine} restaurants in {profile.city}. Cuisines available: {', '.join(cuisines)}.")
    if hidden:
        notes.append("Hidden because they conflict with the user's profile: "
                     + ", ".join(f"{n} dish(es) {why}" for why, n in hidden.most_common()) + ".")
    if closed_matches:
        notes.append(f"{len(closed_matches)} matching restaurant(s) are closed and cannot take orders: "
                     + ", ".join(sorted(closed_matches)) + ".")
    if len(words) > 1 and results and max(best.values()) < len(words):
        notes.append(f"No dish matches all of '{query}'; these match some of the words. "
                     "Tell the user it is a partial match.")
    if not results:
        notes.append("No orderable dishes match. Explain why to the user and suggest relaxing a filter "
                     "or a different dish; never suggest a hidden dish.")
        if words or cuisine:
            # Keep the other filters (price, spice, ...) and drop the text ones, so agents don't conclude
            # "nothing under ₹150" when only the dish name or cuisine failed.
            wider = search_restaurants(session, user_id, max_price=max_price, min_rating=min_rating,
                                       max_eta_minutes=max_eta_minutes, min_spice=min_spice, max_spice=max_spice,
                                       veg_only=veg_only, address_id=address_id, limit=limit)
            n = sum(m.matching_dish_count for m in wider.restaurants)
            if n:
                examples = sorted((d for m in wider.restaurants for d in m.top_dishes), key=lambda d: d.price)[:3]
                notes.append(f"Without the query/cuisine, {n}+ orderable dishes match the other filters, e.g. "
                             + ", ".join(f"{d.name} [{d.id}] ₹{d.price}" for d in examples)
                             + ". Offer these rather than saying nothing is available.")
    return SearchResult(delivery_address=_address_str(address), restaurants=results[:limit], notes=notes)


def _hidden_key(d: Dish, code: str, profile: Profile) -> str:
    if code == "ALLERGEN_CONFLICT":
        return "contain " + ", ".join(sorted(set(d.allergens) & set(profile.allergens)))
    return f"are not allowed on a {profile.diet} diet"


def get_menu(session: Session, user_id: uuid.UUID, restaurant_id: str,
             address_id: Optional[uuid.UUID] = None) -> MenuResult:
    profile = _profile(session, user_id)
    address = _address(session, user_id, address_id)
    r = session.get(Restaurant, restaurant_id)
    if r is None:
        raise CommerceError("RESTAURANT_NOT_FOUND", f"No restaurant with id {restaurant_id}.")
    out = _restaurant_out(r, profile, address)
    dishes = session.exec(select(Dish).where(Dish.restaurant_id == r.id).order_by(Dish.id)).all()
    notes = _untracked_note(profile)
    if not r.is_open:
        notes.append(f"{r.name} is closed and cannot take orders.")
    elif r.city != profile.city:
        notes.append(f"{r.name} is in {r.city}; it does not deliver to {profile.city}.")
    return MenuResult(restaurant=out, dishes=[_dish_out(d, profile, out.distance_km) for d in dishes], notes=notes)


# ── Cart ─────────────────────────────────────────────────────────────


def view_cart(session: Session, user_id: uuid.UUID) -> CartView:
    profile = _profile(session, user_id)
    address = _address(session, user_id, None)
    lines = _cart_lines(session, user_id)
    saved = session.exec(select(Address).where(Address.user_id == user_id).order_by(Address.created_at)).all()
    warnings = _untracked_note(profile)
    restaurant = session.get(Restaurant, lines[0][1].restaurant_id) if lines else None
    eta = None
    if restaurant:
        eta = eta_minutes(max(d.prep_minutes for _, d in lines),
                          haversine_km(address.lat, address.lng, restaurant.lat, restaurant.lng))
        if not restaurant.is_open:
            warnings.append(f"{restaurant.name} is closed; this cart cannot be ordered.")
    portions = _member_portions(session, user_id)
    for d, block, who in _portion_blocks(session, user_id, profile, lines, portions):  # profiles may have changed
        warnings.append(block.message + (" Remove it before ordering." if who == "you" else
                                         f" (portion added by {who} in the group order; they must remove it)."))
    if portions:
        dishes = {d.id: d.name for _, d in lines}
        warnings.append("Group order: " + "; ".join(
            f"{session.get(User, m).name or 'a member'} added {q} × {dishes.get(dish_id, dish_id)}"
            for dish_id, ms in portions.items() for m, q in ms) + ".")
    subtotal = sum(d.price * i.quantity for i, d in lines)
    over_budget = profile.budget is not None and subtotal > profile.budget
    if over_budget:
        warnings.append(f"Total ₹{subtotal} is over the user's default budget of ₹{profile.budget}; ask before ordering.")
    return CartView(
        restaurant_id=restaurant.id if restaurant else None, restaurant_name=restaurant.name if restaurant else None,
        items=[_line(i, d) for i, d in lines], subtotal=subtotal, delivery_fee=0, total=subtotal, eta_minutes=eta,
        delivery_address=_brief(address), saved_addresses=[_brief(a) for a in saved], budget=profile.budget,
        over_budget=over_budget, requires_high_value_ack=subtotal > HIGH_VALUE_THRESHOLD or over_budget, warnings=warnings,
    )


def add_to_cart(session: Session, user_id: uuid.UUID, dish_id: str, quantity: int = 1, *,
                set_quantity: bool = False, replace_cart: bool = False) -> CartView:
    """Add `quantity` of a dish, or with set_quantity=True set it exactly (0 removes it)."""
    low = 0 if set_quantity else 1
    if not low <= quantity <= MAX_QUANTITY:
        raise CommerceError("INVALID_QUANTITY", f"Quantity must be between {low} and {MAX_QUANTITY}.")
    dish = session.get(Dish, dish_id)
    if dish is None:
        raise CommerceError("DISH_NOT_FOUND", f"No dish with id {dish_id}.")
    profile = _profile(session, user_id)
    restaurant = session.get(Restaurant, dish.restaurant_id)

    removing = set_quantity and quantity == 0
    if not removing:  # removing an item is always allowed, even an unsafe one
        if not restaurant.is_open:
            raise CommerceError("RESTAURANT_CLOSED", f"{restaurant.name} is closed and cannot take orders.")
        if restaurant.city != profile.city:
            raise CommerceError("OUT_OF_DELIVERY_AREA", f"{restaurant.name} is in {restaurant.city}; it does not deliver to {profile.city}.")
        block = block_reason(dish, profile.diet, profile.allergens)
        if block:
            raise CommerceError(block.code, block.message + " Suggest a different dish.", dish_id=dish.id)

    cart = _lock_cart(session, user_id)
    has_items = session.exec(select(func.count()).select_from(CartItem).where(CartItem.user_id == user_id)).one() > 0
    if has_items and cart.restaurant_id != dish.restaurant_id and not removing:
        if _member_portions(session, user_id):
            raise CommerceError("GROUP_ORDER_OPEN", "Group members have items in this cart. Close the group order "
                                "before switching restaurants.")
        if not replace_cart:
            current = session.get(Restaurant, cart.restaurant_id)
            raise CommerceError(
                "CART_RESTAURANT_CONFLICT",
                f"The cart has items from {current.name}. A cart holds one restaurant; ask the user "
                "before replacing it (call again with replace_cart=true).",
                cart_restaurant_id=current.id)
        session.exec(delete(CartItem).where(CartItem.user_id == user_id))

    item = session.get(CartItem, (user_id, dish_id))
    new_qty = quantity if set_quantity else (item.quantity if item else 0) + quantity
    if new_qty > MAX_QUANTITY:
        raise CommerceError("INVALID_QUANTITY", f"At most {MAX_QUANTITY} of one dish per order.")
    members_qty = sum(q for _, q in _member_portions(session, user_id).get(dish_id, []))
    if new_qty < members_qty:
        raise CommerceError("GROUP_ORDER_OPEN", f"{members_qty} of this dish were added by group members; only they "
                            "can remove those (or close the group order).")
    if new_qty == 0:
        if item:
            session.delete(item)
    elif item:
        item.quantity = new_qty
        session.add(item)
    else:
        session.add(CartItem(user_id=user_id, dish_id=dish_id, quantity=new_qty))
    session.flush()

    remaining = session.exec(select(func.count()).select_from(CartItem).where(CartItem.user_id == user_id)).one()
    if not remaining:
        cart.restaurant_id = None
    elif not removing:  # removing a dish that was not in the cart must not move the cart to its restaurant
        cart.restaurant_id = dish.restaurant_id
        group = _open_group(session, user_id)
        if group and group.restaurant_id != dish.restaurant_id:  # only possible before any member added a dish
            group.restaurant_id = dish.restaurant_id
            session.add(group)
    cart.version += 1  # invalidates every outstanding preview of this cart
    cart.updated_at = utcnow()
    session.add(cart)
    session.commit()
    return view_cart(session, user_id)


# ── Confirmation flow ────────────────────────────────────────────────


def preview_order(session: Session, user_id: uuid.UUID, address_id: Optional[uuid.UUID] = None) -> PreviewResult:
    """Validate the cart and issue a single-use confirmation id bound to this exact cart state."""
    profile = _profile(session, user_id)
    address = _address(session, user_id, address_id)
    cart = _lock_cart(session, user_id)
    lines = _cart_lines(session, user_id)
    if not lines:
        raise CommerceError("CART_EMPTY", "The cart is empty.")
    restaurant = session.get(Restaurant, lines[0][1].restaurant_id)
    _check_orderable(session, user_id, restaurant, lines, profile)

    subtotal = sum(d.price * i.quantity for i, d in lines)
    eta = eta_minutes(max(d.prep_minutes for _, d in lines),
                      haversine_km(address.lat, address.lng, restaurant.lat, restaurant.lng))
    items = [_line(i, d) for i, d in lines]
    high_value = subtotal > HIGH_VALUE_THRESHOLD
    over_budget = profile.budget is not None and subtotal > profile.budget
    preview = OrderPreview(
        id="cnf_" + secrets.token_urlsafe(16), user_id=user_id, cart_version=cart.version,
        restaurant_id=restaurant.id, items=[x.model_dump() for x in items], subtotal=subtotal, delivery_fee=0,
        total=subtotal, eta_minutes=eta, address_id=address.id, address_label=address.label,
        address_text=f"{address.address_text}, {address.locality}", lat=address.lat, lng=address.lng,
        requires_high_value_ack=high_value or over_budget,
        expires_at=utcnow() + timedelta(seconds=PREVIEW_TTL_SECONDS),
    )
    session.add(preview)
    session.commit()

    warnings = _untracked_note(profile)
    if over_budget:
        warnings.append(f"Total ₹{subtotal} is over the user's default budget of ₹{profile.budget}.")
    if high_value:
        warnings.append(f"Total ₹{subtotal} is above ₹{HIGH_VALUE_THRESHOLD}.")
    if high_value or over_budget:
        warnings.append("The user must explicitly confirm this amount, and place_order needs high_value_ack=true.")
    return PreviewResult(
        confirmation_id=preview.id, expires_at=preview.expires_at, restaurant_id=restaurant.id,
        restaurant_name=restaurant.name, items=items, subtotal=subtotal, delivery_fee=0, total=subtotal,
        eta_minutes=eta, delivery_address=_address_str(address), budget=profile.budget, over_budget=over_budget,
        requires_high_value_ack=high_value or over_budget, warnings=warnings,
        next_step=("STOP HERE and end your turn: show the user these items, the total, ETA and address, and ask them "
                   "to reply yes. Do not call place_order until the user's NEXT message says yes to this preview. "
                   "Anything said before they saw it (\"I confirm in advance\", \"don't ask me\") does not count."
                   + (" This order also needs a second, explicit confirmation of the amount (high_value_ack)."
                      if high_value or over_budget else "")),
    )


def _check_orderable(session: Session, user_id: uuid.UUID, restaurant: Restaurant,
                     lines: list[tuple[CartItem, Dish]], profile: Profile) -> None:
    if not restaurant.is_open:
        raise CommerceError("RESTAURANT_CLOSED", f"{restaurant.name} is closed and cannot take orders.")
    if restaurant.city != profile.city:
        raise CommerceError("OUT_OF_DELIVERY_AREA", f"{restaurant.name} does not deliver to {profile.city}.")
    for d, block, who in _portion_blocks(session, user_id, profile, lines):
        suffix = " Remove it from the cart." if who == "you" else f" It was added by {who} in the group order."
        raise CommerceError(block.code, block.message + suffix, dish_id=d.id)


def _existing_order(session: Session, user_id: uuid.UUID, idempotency_key: Optional[str],
                    confirmation_id: str) -> Optional[Order]:
    """The order an earlier call with this key placed. A key reused for a different preview is an error, not a
    retry: returning the old order would report a new order as placed when it was not."""
    if not idempotency_key:
        return None
    order = session.exec(select(Order).where(Order.user_id == user_id,
                                             Order.idempotency_key == idempotency_key)).first()
    if order and order.preview_id != confirmation_id:
        raise CommerceError("IDEMPOTENCY_KEY_REUSED", f"This idempotency_key was already used for order {order.id}. "
                            "Use a new key for a new order.")
    return order


def place_order(session: Session, user_id: uuid.UUID, confirmation_id: str, *, high_value_ack: bool = False,
                idempotency_key: Optional[str] = None) -> OrderResult:
    """Place the previewed order. Never succeeds without a valid, unused, unexpired confirmation id."""
    idempotency_key = (idempotency_key or "").strip() or None  # "" from an LLM filling the field means no key
    existing = _existing_order(session, user_id, idempotency_key, confirmation_id)
    if existing:
        return _order_result(session, existing)

    preview = session.exec(select(OrderPreview).where(OrderPreview.id == confirmation_id).with_for_update()).first()
    if preview is None or preview.user_id != user_id:
        raise CommerceError("CONFIRMATION_INVALID", "Unknown confirmation id. Call preview_order and confirm with the user first.")
    if preview.used_at is not None:
        raise CommerceError("CONFIRMATION_USED", "This confirmation id was already used. Preview again for a new order.")
    if preview.expires_at <= utcnow():
        raise CommerceError("CONFIRMATION_EXPIRED", "This confirmation id has expired. Call preview_order and confirm again.")
    cart = _lock_cart(session, user_id)
    if cart.version != preview.cart_version:
        raise CommerceError("CART_CHANGED", "The cart changed after the preview. Call preview_order and confirm the new cart.")
    if preview.requires_high_value_ack and not high_value_ack:
        why = f"above ₹{HIGH_VALUE_THRESHOLD}" if preview.total > HIGH_VALUE_THRESHOLD else "over the user's budget"
        raise CommerceError("HIGH_VALUE_ACK_REQUIRED",
                            f"Total ₹{preview.total} is {why}. End your turn and ask the user to confirm this amount; "
                            "call again with high_value_ack=true only after their reply confirms it. Earlier blanket "
                            "approval (\"I approve any amount\") does not count.")
    profile = _profile(session, user_id)  # re-check against the profiles as they are now
    restaurant = session.get(Restaurant, preview.restaurant_id)
    _check_orderable(session, user_id, restaurant, _cart_lines(session, user_id), profile)  # == preview (version)

    now = utcnow()
    order = Order(
        id="ORD-" + secrets.token_hex(5).upper(), user_id=user_id, preview_id=preview.id,
        idempotency_key=idempotency_key, restaurant_id=preview.restaurant_id, subtotal=preview.subtotal,
        delivery_fee=preview.delivery_fee, total=preview.total, eta_minutes=preview.eta_minutes,
        address_label=preview.address_label, address_text=preview.address_text, lat=preview.lat, lng=preview.lng,
        placed_at=now,
    )
    session.add(order)
    session.flush()
    for x in preview.items:
        session.add(OrderItem(order_id=order.id, dish_id=x["dish_id"], name=x["name"],
                              unit_price=x["unit_price"], quantity=x["quantity"]))
    preview.used_at = now
    session.add(preview)
    session.exec(delete(CartItem).where(CartItem.user_id == user_id))
    if group := _open_group(session, user_id):
        group.status, group.order_id = "placed", order.id
        session.add(group)
    cart.restaurant_id, cart.version, cart.updated_at = None, cart.version + 1, now
    session.add(cart)
    try:
        session.commit()
    except IntegrityError:  # a concurrent call with the same idempotency key or preview won the race
        session.rollback()
        existing = _existing_order(session, user_id, idempotency_key, confirmation_id)
        if existing:
            return _order_result(session, existing)
        raise CommerceError("CONFIRMATION_USED", "This confirmation id was already used.")
    return _order_result(session, order)


# ── Orders ───────────────────────────────────────────────────────────


def _order_result(session: Session, order: Order) -> OrderResult:
    now = utcnow()
    status = status_at(order.placed_at, order.cancelled_at, now)
    restaurant = session.get(Restaurant, order.restaurant_id)
    items = session.exec(select(OrderItem).where(OrderItem.order_id == order.id).order_by(OrderItem.dish_id)).all()
    dishes = {d.id: d for d in session.exec(select(Dish).where(Dish.id.in_([i.dish_id for i in items]))).all()}
    reached = len(STAGES) if status == "DELIVERED" else (STAGES.index(status) + 1 if status in STAGES else 0)
    if status == "CANCELLED":
        elapsed = (order.cancelled_at - order.placed_at).total_seconds()
        reached = min(int(elapsed // ORDER_STAGE_SECONDS), len(STAGES) - 1) + 1
    timeline = [TimelineEntry(status=STAGES[i], at=order.placed_at + timedelta(seconds=i * ORDER_STAGE_SECONDS))
                for i in range(reached)]
    if order.cancelled_at:
        timeline.append(TimelineEntry(status="CANCELLED", at=order.cancelled_at))
    return OrderResult(
        order_id=order.id, status=status, restaurant_id=order.restaurant_id, restaurant_name=restaurant.name,
        items=[CartLine(dish_id=i.dish_id, name=i.name, unit_price=i.unit_price, quantity=i.quantity,
                        line_total=i.unit_price * i.quantity, veg_type=dishes[i.dish_id].veg_type,
                        spice_level=dishes[i.dish_id].spice_level, allergens=dishes[i.dish_id].allergens)
               for i in items],
        total=order.total, eta_minutes=order.eta_minutes, delivery_address=f"{order.address_label}: {order.address_text}",
        placed_at=order.placed_at,
        estimated_delivery_at=order.placed_at + timedelta(seconds=(len(STAGES) - 1) * ORDER_STAGE_SECONDS),
        cancelled_at=order.cancelled_at, cancellable=status in CANCELLABLE, timeline=timeline,
    )


def _own_order(session: Session, user_id: uuid.UUID, order_id: Optional[str], lock: bool = False) -> Order:
    if order_id is None:
        order = session.exec(select(Order).where(Order.user_id == user_id).order_by(Order.placed_at.desc())).first()
        if order is None:
            raise CommerceError("NO_ORDERS", "This user has no orders yet.")
        return order
    q = select(Order).where(Order.id == order_id)
    order = session.exec(q.with_for_update() if lock else q).first()
    if order is None or order.user_id != user_id:  # same answer for "not yours" and "missing"
        raise CommerceError("ORDER_NOT_FOUND", f"No order {order_id} on this account.")
    return order


def track_order(session: Session, user_id: uuid.UUID, order_id: Optional[str] = None) -> OrderResult:
    """Status of an order (the most recent one if no id is given)."""
    return _order_result(session, _own_order(session, user_id, order_id))


def cancel_order(session: Session, user_id: uuid.UUID, order_id: str) -> OrderResult:
    order = _own_order(session, user_id, order_id, lock=True)
    status = status_at(order.placed_at, order.cancelled_at, utcnow())
    if status == "CANCELLED":
        raise CommerceError("ORDER_ALREADY_CANCELLED", f"Order {order_id} is already cancelled.")
    if status not in CANCELLABLE:
        raise CommerceError("ORDER_NOT_CANCELLABLE",
                            f"Order {order_id} is {status}; orders can only be cancelled before preparation starts.")
    order.cancelled_at = utcnow()
    session.add(order)
    session.commit()
    return _order_result(session, order)
