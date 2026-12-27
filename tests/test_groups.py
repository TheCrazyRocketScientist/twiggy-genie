"""Group orders: each portion is checked against the person who eats it; the host's own checks are unchanged.

R001 (Bengaluru, open): D0001 Mysore Masala Dosa veg, D0002 Chettinad Chicken non-veg,
D0003 Rava Upma with gluten + tree nut. D1201 is from another restaurant (R049).
"""

from tests.test_mcp import call
from tests.helpers import auth, track


def group_with(client, eval_user, host_diet="veg", member_diet="nonveg", member_allergens=()):
    host = eval_user(diet=host_diet, allergens=[], city="Bengaluru", budget=None)
    member = eval_user(diet=member_diet, allergens=list(member_allergens), city="Mumbai", budget=None)
    assert not call(client, host, "add_to_cart", dish_id="D0001")[0]
    g = client.post("/api/groups", headers=auth(host))
    assert g.status_code == 200, g.text
    return host, member, g.json()["code"]


def put(client, tok, code, dish, qty):
    return client.put(f"/api/groups/{code}/items", headers=auth(tok), json={"dish_id": dish, "quantity": qty})


def test_nonveg_friend_can_add_chicken_to_veg_hosts_order_and_host_places_it(client, eval_user):
    host, member, code = group_with(client, eval_user)
    assert put(client, member, code, "D0002", 1).status_code == 200
    # The host's own attempt is still refused: their checks are unchanged.
    err, body = call(client, host, "add_to_cart", dish_id="D0002")
    assert err and body["error"] == "DIET_CONFLICT"
    err, p = call(client, host, "preview_order")
    assert not err and {(i["dish_id"], i["quantity"]) for i in p["items"]} == {("D0001", 1), ("D0002", 1)}
    err, order = call(client, host, "place_order", confirmation_id=p["confirmation_id"])
    assert not err
    g = client.get(f"/api/groups/{code}", headers=auth(member)).json()
    assert g["status"] == "placed" and g["order_id"] == order["order_id"]
    assert put(client, member, code, "D0002", 2).json()["detail"]["error"] == "GROUP_CLOSED"


def test_member_is_checked_against_their_own_profile(client, eval_user):
    host, member, code = group_with(client, eval_user, member_diet="veg", member_allergens=["tree_nut"])
    assert put(client, member, code, "D0002", 1).json()["detail"]["error"] == "DIET_CONFLICT"
    assert put(client, member, code, "D0003", 1).json()["detail"]["error"] == "ALLERGEN_CONFLICT"
    menu = {d["dish_id"]: d["blocked"] for d in client.get(f"/api/groups/{code}", headers=auth(member)).json()["menu"]}
    assert menu["D0001"] is None and menu["D0002"] and menu["D0003"]


def test_member_change_invalidates_hosts_preview(client, eval_user):
    host, member, code = group_with(client, eval_user)
    _, p = call(client, host, "preview_order")
    put(client, member, code, "D0002", 1)
    err, body = call(client, host, "place_order", confirmation_id=p["confirmation_id"])
    assert err and body["error"] == "CART_CHANGED"


def test_member_profile_change_after_adding_blocks_checkout(client, eval_user):
    host, member, code = group_with(client, eval_user)
    put(client, member, code, "D0002", 1)
    assert client.patch("/api/me/profile", headers=auth(member), json={"diet": "veg"}).status_code == 200
    err, body = call(client, host, "preview_order")
    assert err and body["error"] == "DIET_CONFLICT" and "group order" in body["message"]
    assert any("group order" in w for w in call(client, host, "view_cart")[1]["warnings"])
    assert put(client, member, code, "D0002", 0).status_code == 200  # removing is always allowed
    assert not call(client, host, "preview_order")[0]


def test_host_cannot_remove_members_portions_or_switch_restaurant(client, eval_user):
    host, member, code = group_with(client, eval_user, member_diet="veg")
    put(client, member, code, "D0001", 2)  # host has 1, member 2 -> cart has 3
    err, body = call(client, host, "add_to_cart", dish_id="D0001", quantity=1, set_quantity=True)
    assert err and body["error"] == "GROUP_ORDER_OPEN"
    err, body = call(client, host, "add_to_cart", dish_id="D1201", replace_cart=True)
    assert err and body["error"] == "GROUP_ORDER_OPEN"
    assert not call(client, host, "add_to_cart", dish_id="D0001", quantity=2, set_quantity=True)[0]  # >= members' 2


def test_close_removes_member_portions_only(client, eval_user):
    host, member, code = group_with(client, eval_user, member_diet="veg")
    put(client, member, code, "D0001", 2)
    assert client.delete(f"/api/groups/{code}", headers=auth(member)).status_code == 403
    assert client.delete(f"/api/groups/{code}", headers=auth(host)).json()["status"] == "closed"
    cart = call(client, host, "view_cart")[1]
    assert [(i["dish_id"], i["quantity"]) for i in cart["items"]] == [("D0001", 1)]


def test_group_rules(client, eval_user):
    host, member, code = group_with(client, eval_user)
    assert put(client, host, code, "D0001", 1).status_code == 403  # host uses the cart
    assert put(client, member, code, "D1201", 1).json()["detail"]["error"] == "DISH_NOT_IN_GROUP"
    assert client.get("/api/groups/nope", headers=auth(member)).status_code == 404
    assert client.post("/api/groups", headers=auth(host)).json()["code"] == code  # one open group per host
    empty = eval_user()
    assert client.post("/api/groups", headers=auth(empty)).json()["detail"]["error"] == "CART_EMPTY"


def test_users_without_groups_see_no_change(client, eval_user):
    tok = eval_user(diet="veg", allergens=[], city="Bengaluru", budget=None)
    call(client, tok, "add_to_cart", dish_id="D0001")
    cart = call(client, tok, "view_cart")[1]
    assert not any("Group order" in w for w in cart["warnings"])
    err, body = call(client, tok, "add_to_cart", dish_id="D0002")
    assert err and body["error"] == "DIET_CONFLICT"


def test_guest_joins_by_link_without_signup_and_everyone_sees_the_bill_split_and_the_order(client, eval_user):
    host, _, code = group_with(client, eval_user)
    r = client.post(f"/api/groups/{code}/guest", json={"name": "Asha", "diet": "nonveg", "allergens": ["tree_nut"]})
    assert r.status_code == 200, r.text
    guest = track(client, r.json()["token"])
    assert put(client, guest, code, "D0003", 1).json()["detail"]["error"] == "ALLERGEN_CONFLICT"  # her own profile
    assert put(client, guest, code, "D0002", 2).status_code == 200

    err, p = call(client, host, "preview_order")
    assert not err
    price = {i["dish_id"]: i["unit_price"] for i in p["items"]}
    split = {m["name"]: m["amount"] for m in client.get(f"/api/groups/{code}", headers=auth(host)).json()["split"]}
    assert split == {"Host": price["D0001"], "Asha": 2 * price["D0002"]} and sum(split.values()) == p["total"]

    err, order = call(client, host, "place_order", confirmation_id=p["confirmation_id"])
    assert not err
    g = client.get(f"/api/groups/{code}", headers=auth(guest)).json()
    assert g["order"]["order_id"] == order["order_id"] and g["order"]["status"]
    assert g["order"]["cancellable"] is False and g["order"]["delivery_address"] == ""  # host's details stay private
    assert [m for m in g["split"] if m["mine"]] == [{"name": "Asha", "amount": 2 * price["D0002"], "mine": True, "host": False}]
    # The link stops creating accounts once the group is no longer open.
    assert client.post(f"/api/groups/{code}/guest", json={"name": "Late", "diet": "veg"}).status_code == 404


def test_genie_can_add_a_friends_dishes_to_the_group_but_never_for_the_host(client, eval_user):
    import uuid as _uuid
    from app.api_chat import _group_context, _group_set
    host, member, code = group_with(client, eval_user, member_diet="veg", member_allergens=["tree_nut"])
    me = lambda tok: _uuid.UUID(client.get("/api/me", headers=auth(tok)).json()["id"])
    assert _group_context(me(host), code) is None  # the host's chat stays ordinary
    ctx = _group_context(me(member), code)
    assert ctx["restaurant_id"] == "R001" and ctx["mine"] == "none yet"
    err, body = _group_set(me(member), code, "D0003", 1)  # tree nut: the friend's own allergy still applies
    assert err and body["error"] == "ALLERGEN_CONFLICT"
    err, body = _group_set(me(member), code, "D0001", 2)
    assert not err and body["your_items"][0]["quantity"] == 2 and len(body["bill_split"]) == 2
    assert "2 x" in _group_context(me(member), code)["mine"]


def test_host_switching_restaurant_before_anyone_joins_moves_the_group_instead_of_crashing(client, eval_user):
    host, member, code = group_with(client, eval_user)
    assert not call(client, host, "add_to_cart", dish_id="D0001", quantity=0, set_quantity=True)[0]
    assert not call(client, host, "add_to_cart", dish_id="D1201")[0]  # R049, while the group is still empty
    g = client.get(f"/api/groups/{code}", headers=auth(host))
    assert g.status_code == 200 and g.json()["restaurant"]["id"] == "R049"
    again = client.post("/api/groups", headers=auth(host))  # clicking Invite again: same group, no 500
    assert again.status_code == 200 and again.json()["code"] == code
    assert put(client, member, code, "D1201", 1).status_code == 200  # friends now order from the new restaurant
