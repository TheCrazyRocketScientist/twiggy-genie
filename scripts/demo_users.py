"""Create the README's test logins on a deployment (idempotent: existing accounts are left alone).

    uv run python -m scripts.demo_users https://twiggy-joni.onrender.com
"""

import sys

import httpx

PASSWORD = "genie-demo-2026"  # public on purpose: these are demo accounts listed in the README
USERS = [
    {"email": "veg.bengaluru@twiggy.test", "name": "Asha (veg, peanut allergy)", "diet": "veg", "allergens": ["peanut"],
     "city": "Bengaluru", "budget": 500, "address": {"label": "Home", "locality": "Koramangala", "address_text": "4th Block"}},
    {"email": "jain.mumbai@twiggy.test", "name": "Rohan (jain)", "diet": "jain", "allergens": [],
     "city": "Mumbai", "budget": 400, "address": {"label": "Home", "locality": "Bandra West", "address_text": "Hill Road"}},
    {"email": "nonveg.chennai@twiggy.test", "name": "Priya (non-veg, shellfish allergy)", "diet": "nonveg",
     "allergens": ["shellfish"], "city": "Chennai", "budget": 2500,
     "address": {"label": "Office", "locality": "T. Nagar", "address_text": "Usman Road"}},
]

base = sys.argv[1].rstrip("/")
for u in USERS:
    r = httpx.post(f"{base}/api/auth/signup", json={**u, "password": PASSWORD}, timeout=60)
    print(u["email"], {201: "created", 409: "already exists"}.get(r.status_code, f"error {r.status_code}: {r.text}"))
