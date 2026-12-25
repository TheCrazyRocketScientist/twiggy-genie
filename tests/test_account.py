import uuid

from tests.helpers import auth, track

SIGNUP = {
    "password": "correct horse battery", "name": "Asha", "diet": "jain", "allergens": ["peanut"],
    "city": "Pune", "budget": 400,
    "address": {"label": "Home", "locality": "Kothrud", "address_text": "Flat 4, Lane 2"},
}


def signup(client, **over):
    body = {**SIGNUP, "email": f"{uuid.uuid4().hex[:10]}@test.twiggy.local", **over}
    r = client.post("/api/auth/signup", json=body)
    return body, r


# ── eval token contract ──────────────────────────────────────────────

def test_eval_token_contract(client, eval_user):
    token = eval_user(diet="veg", allergens=["peanut"], city="Bengaluru", budget=500)
    me = client.get("/api/me", headers=auth(token)).json()
    assert (me["diet"], me["allergens"], me["city"], me["budget"]) == ("veg", ["peanut"], "Bengaluru", 500)
    assert len(me["addresses"]) == 1 and me["addresses"][0]["is_default"]


def test_eval_token_each_call_creates_fresh_user(client, eval_user):
    a, b = eval_user(), eval_user()
    assert a != b
    assert client.get("/api/me", headers=auth(a)).json()["id"] != client.get("/api/me", headers=auth(b)).json()["id"]


def test_eval_token_normalises_aliases(client, eval_user):
    me = client.get("/api/me", headers=auth(eval_user(diet="Non-Veg", allergens=["nuts", "milk"], city="bangalore"))).json()
    assert me["diet"] == "nonveg" and me["city"] == "Bengaluru"
    assert me["allergens"] == ["dairy", "peanut", "tree_nut"]  # "nuts" -> both nut allergens


def test_eval_token_keeps_untracked_allergens(client, eval_user):
    me = client.get("/api/me", headers=auth(eval_user(allergens=["Sesame", "peanut"]))).json()
    assert me["allergens"] == ["peanut", "sesame"]


def test_eval_token_rejects_unknown_values(client):
    for bad in ({"diet": "carnivore"}, {"city": "Atlantis"}):
        body = {"diet": "veg", "allergens": [], "city": "Pune", "budget": 500, **bad}
        assert client.post("/api/eval/token", json=body).status_code == 422, bad


# ── signup / login / logout ──────────────────────────────────────────

def test_signup_login_logout(client):
    body, r = signup(client)
    assert r.status_code == 201
    track(client, r.json()["token"])
    me = client.get("/api/me", headers=auth(r.json()["token"])).json()
    assert me["addresses"][0]["locality"] == "Kothrud"

    login = client.post("/api/auth/login", json={"email": body["email"].upper(), "password": body["password"]})
    assert login.status_code == 200
    token = login.json()["token"]
    assert client.post("/api/auth/logout", headers=auth(token)).status_code == 204
    assert client.get("/api/me", headers=auth(token)).status_code == 401


def test_passwords_over_72_bytes_are_refused_not_a_500(client):
    _, r = signup(client, password="é" * 40)  # 40 characters, 80 bytes
    assert r.status_code == 422
    r = client.post("/api/auth/login", json={"email": "nobody@test.twiggy.local", "password": "x" * 100})
    assert r.status_code == 401


def test_duplicate_email_rejected(client):
    body, r = signup(client)
    track(client, r.json()["token"])
    _, r2 = signup(client, email=body["email"])
    assert r2.status_code == 409


def test_wrong_password_and_unknown_email(client):
    body, r = signup(client)
    track(client, r.json()["token"])
    assert client.post("/api/auth/login", json={"email": body["email"], "password": "wrong-password"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "nobody@test.twiggy.local", "password": "x" * 10}).status_code == 401


def test_bad_or_missing_token(client):
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers=auth("twg_not-a-real-token")).status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Basic abc"}).status_code == 401


def test_unknown_locality_rejected(client):
    _, r = signup(client, address={"label": "Home", "locality": "Koramangala", "address_text": "x"})  # Bengaluru, not Pune
    assert r.status_code == 422


# ── profile & addresses ──────────────────────────────────────────────

def test_profile_update(client, eval_user):
    token = eval_user()
    r = client.patch("/api/me/profile", headers=auth(token), json={"allergens": ["eggs"], "budget": None})
    assert r.status_code == 200 and r.json()["allergens"] == ["egg"] and r.json()["budget"] is None
    assert client.patch("/api/me/profile", headers=auth(token), json={"diet": None}).status_code == 422


def test_addresses_default_switch_and_delete(client, eval_user):
    token = eval_user(city="Mumbai")
    first = client.get("/api/me", headers=auth(token)).json()["addresses"][0]
    office = client.post("/api/me/addresses", headers=auth(token),
                         json={"label": "Office", "locality": "Lower Parel", "address_text": "Tower B"}).json()
    assert not office["is_default"]

    assert client.delete(f"/api/me/addresses/{first['id']}", headers=auth(token)).status_code == 409
    assert client.post(f"/api/me/addresses/{office['id']}/default", headers=auth(token)).json()["is_default"]
    # setting the current default again must keep exactly one default
    client.post(f"/api/me/addresses/{office['id']}/default", headers=auth(token))
    addrs = client.get("/api/me", headers=auth(token)).json()["addresses"]
    assert [a["is_default"] for a in addrs].count(True) == 1
    assert client.delete(f"/api/me/addresses/{first['id']}", headers=auth(token)).status_code == 204


def test_user_isolation_addresses(client, eval_user):
    alice, bob = eval_user(), eval_user()
    bob_addr = client.get("/api/me", headers=auth(bob)).json()["addresses"][0]["id"]
    assert client.post(f"/api/me/addresses/{bob_addr}/default", headers=auth(alice)).status_code == 404
    assert client.delete(f"/api/me/addresses/{bob_addr}", headers=auth(alice)).status_code == 404


def test_rate_limit_table_drops_idle_users():
    import time
    from collections import deque

    from app.auth import per_minute_limit
    stale = time.monotonic() - 120
    recent = {uuid.uuid4(): deque([stale]) for _ in range(1001)}
    per_minute_limit(recent, uuid.uuid4(), 5, "slow down")
    assert len(recent) == 1
