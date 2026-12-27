"""Group orders (bonus): a host opens their cart to friends via a code. Each member's portion goes into the host's
cart (so preview/place and the confirmation id work unchanged) and is recorded in group_items, so commerce checks
it against that member's own diet and allergens at view, preview and place time. Only the host can place."""

import secrets
import uuid

from sqlmodel import Session, select

from app.commerce import CommerceError, _lock_cart, _member_portions, _open_group, _order_result, _profile
from app.constants import MAX_QUANTITY
from app.guardrails import block_reason
from app.models import CartItem, Dish, GroupItem, GroupOrder, Order, OrderItem, Restaurant, User, utcnow


def _group(session: Session, code: str, lock: bool = False) -> GroupOrder:
    q = select(GroupOrder).where(GroupOrder.code == code)
    group = session.exec(q.with_for_update() if lock else q).first()
    if group is None:
        raise CommerceError("GROUP_NOT_FOUND", "No group order with that code.")
    return group


def _bump(session: Session, cart) -> None:
    cart.version += 1  # a member's change invalidates the host's outstanding preview
    cart.updated_at = utcnow()
    session.add(cart)


def create(session: Session, host_id: uuid.UUID) -> dict:
    """Open the host's current cart to friends (returns the existing open group if there is one)."""
    cart = _lock_cart(session, host_id)  # before the check: a double-click must not open two groups
    existing = _open_group(session, host_id)
    if existing:
        if cart.restaurant_id and existing.restaurant_id != cart.restaurant_id:  # cart moved before anyone joined in
            existing.restaurant_id = cart.restaurant_id
            session.add(existing)
        session.commit()
        return view(session, host_id, existing.code)
    if cart.restaurant_id is None:
        raise CommerceError("CART_EMPTY", "Add something from a restaurant first; the group orders from it.")
    group = GroupOrder(code=secrets.token_urlsafe(6), host_user_id=host_id, restaurant_id=cart.restaurant_id)
    session.add(group)
    session.commit()
    return view(session, host_id, group.code)


def set_item(session: Session, member_id: uuid.UUID, code: str, dish_id: str, quantity: int) -> dict:
    """Set the member's own quantity of a dish in the group order (0 removes it)."""
    group = _group(session, code, lock=True)
    if group.status != "open":
        raise CommerceError("GROUP_CLOSED", f"This group order is {group.status}.")
    if member_id == group.host_user_id:
        raise CommerceError("HOST_USES_CART", "The host adds dishes to their own cart, not through the group.")
    if not 0 <= quantity <= MAX_QUANTITY:
        raise CommerceError("INVALID_QUANTITY", f"Quantity must be between 0 and {MAX_QUANTITY}.")
    dish = session.get(Dish, dish_id)
    if dish is None or dish.restaurant_id != group.restaurant_id:
        raise CommerceError("DISH_NOT_IN_GROUP", "That dish is not on this group order's restaurant menu.")
    if quantity > 0:  # removing is always allowed, even if it has become unsafe
        restaurant = session.get(Restaurant, group.restaurant_id)
        if not restaurant.is_open:
            raise CommerceError("RESTAURANT_CLOSED", f"{restaurant.name} is closed and cannot take orders.")
        member = _profile(session, member_id)
        if block := block_reason(dish, member.diet, member.allergens):
            raise CommerceError(block.code, block.message + " Pick a different dish.", dish_id=dish.id)

    cart = _lock_cart(session, group.host_user_id)
    if cart.restaurant_id not in (None, group.restaurant_id):
        raise CommerceError("GROUP_RESTAURANT_CHANGED", "The host's cart is now from a different restaurant.")
    mine = session.get(GroupItem, (code, member_id, dish_id))
    delta = quantity - (mine.quantity if mine else 0)
    line = session.get(CartItem, (group.host_user_id, dish_id))
    new_total = (line.quantity if line else 0) + delta
    if new_total > MAX_QUANTITY:
        raise CommerceError("INVALID_QUANTITY", f"At most {MAX_QUANTITY} of one dish per order.")
    if quantity == 0:
        if mine:
            session.delete(mine)
    elif mine:
        mine.quantity = quantity
        session.add(mine)
    else:
        session.add(GroupItem(group_code=code, member_user_id=member_id, dish_id=dish_id, quantity=quantity))
    if new_total == 0 and line:
        session.delete(line)
    elif line:
        line.quantity = new_total
        session.add(line)
    elif new_total:
        session.add(CartItem(user_id=group.host_user_id, dish_id=dish_id, quantity=new_total))
    session.flush()
    has_items = session.exec(select(CartItem).where(CartItem.user_id == group.host_user_id)).first() is not None
    cart.restaurant_id = group.restaurant_id if has_items else None
    _bump(session, cart)
    session.commit()
    return view(session, member_id, code)


def close(session: Session, host_id: uuid.UUID, code: str) -> dict:
    """Host ends the group without ordering: members' portions leave the host's cart."""
    group = _group(session, code, lock=True)
    if group.host_user_id != host_id:
        raise CommerceError("NOT_GROUP_HOST", "Only the host can close the group order.")
    if group.status == "open":
        cart = _lock_cart(session, host_id)
        for dish_id, members in _member_portions(session, host_id).items():
            line = session.get(CartItem, (host_id, dish_id))
            if line:
                line.quantity -= sum(q for _, q in members)
                session.delete(line) if line.quantity <= 0 else session.add(line)
        session.flush()
        if session.exec(select(CartItem).where(CartItem.user_id == host_id)).first() is None:
            cart.restaurant_id = None
        _bump(session, cart)
        group.status = "closed"
        session.add(group)
        session.commit()
    return view(session, host_id, code)


def view(session: Session, user_id: uuid.UUID, code: str) -> dict:
    """The group as the caller sees it: everyone's items, and the menu marked against the caller's own profile."""
    group = _group(session, code)
    restaurant = session.get(Restaurant, group.restaurant_id)
    is_host = user_id == group.host_user_id
    profile = _profile(session, user_id)
    dishes = {d.id: d for d in session.exec(select(Dish).where(Dish.restaurant_id == restaurant.id)
                                            .order_by(Dish.price)).all()}
    items = []
    group_items = session.exec(select(GroupItem).where(GroupItem.group_code == code)).all()
    for gi in group_items:
        d = dishes[gi.dish_id]
        items.append({"member": session.get(User, gi.member_user_id).name or "Guest", "mine": gi.member_user_id == user_id,
                      "dish_id": d.id, "name": d.name, "quantity": gi.quantity, "line_total": d.price * gi.quantity})
    menu = []
    if not is_host:  # members choose from the menu; blocked dishes are shown with the reason, never addable
        for d in dishes.values():
            block = block_reason(d, profile.diet, profile.allergens)
            menu.append({"dish_id": d.id, "name": d.name, "price": d.price, "veg_type": d.veg_type,
                         "allergens": d.allergens, "blocked": block.message if block else None})
    host_name = session.get(User, group.host_user_id).name or "Host"
    order = None
    if group.order_id:  # members follow the order the host placed; only the host can cancel it
        order = _order_result(session, session.get(Order, group.order_id)).model_dump(mode="json")
        if not is_host:
            order.update(delivery_address="", cancellable=False)
    return {"code": code, "status": group.status, "order_id": group.order_id, "is_host": is_host,
            "host": host_name, "restaurant": {"id": restaurant.id, "name": restaurant.name, "is_open": restaurant.is_open},
            "items": items, "menu": menu, "split": _split(session, group, dishes, group_items, user_id, host_name),
            "order": order}


def _split(session: Session, group: GroupOrder, dishes: dict, group_items: list[GroupItem], user_id: uuid.UUID,
           host_name: str) -> list[dict]:
    """Who pays what: each member pays for their own dishes and the host pays for the rest of the cart (or of the
    placed order, at the prices it was placed at). Delivery is free, so there is nothing else to share."""
    if group.status == "closed":
        return []
    if group.order_id:
        lines = session.exec(select(OrderItem).where(OrderItem.order_id == group.order_id)).all()
        price = {li.dish_id: li.unit_price for li in lines}
        total = session.get(Order, group.order_id).total
    else:
        lines = session.exec(select(CartItem).where(CartItem.user_id == group.host_user_id)).all()
        price = {d.id: d.price for d in session.exec(select(Dish).where(Dish.id.in_([li.dish_id for li in lines])))}
        total = sum(price[li.dish_id] * li.quantity for li in lines)
    owed: dict[uuid.UUID, int] = {}
    for gi in group_items:
        owed[gi.member_user_id] = owed.get(gi.member_user_id, 0) + price.get(gi.dish_id, dishes[gi.dish_id].price) * gi.quantity
    split = [{"name": host_name, "amount": total - sum(owed.values()), "mine": user_id == group.host_user_id, "host": True}]
    for member_id, amount in owed.items():
        split.append({"name": session.get(User, member_id).name or "Guest", "amount": amount,
                      "mine": member_id == user_id, "host": False})
    return split
