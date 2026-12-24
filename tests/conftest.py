"""Integration tests run against a real Postgres.

Set TEST_DATABASE_URL in .env (e.g. a Neon `dev` branch) to keep test users
out of the main database. Users created by tests are deleted afterwards.
"""

import os
import uuid
from pathlib import Path

import pytest
from dotenv import dotenv_values

_env = dotenv_values(Path(__file__).resolve().parent.parent / ".env")
if _env.get("TEST_DATABASE_URL"):
    os.environ["DATABASE_URL"] = _env["TEST_DATABASE_URL"]

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import delete  # noqa: E402
from sqlmodel import Session  # noqa: E402

from app.db import engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402

_created: list[uuid.UUID] = []


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c
    if _created:
        with Session(engine) as s:
            s.exec(delete(User).where(User.id.in_(_created)))
            s.commit()


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def track(client, token: str) -> str:
    _created.append(uuid.UUID(client.get("/api/me", headers=auth(token)).json()["id"]))
    return token


@pytest.fixture
def eval_user(client):
    def make(**profile) -> str:
        body = {"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500, **profile}
        r = client.post("/api/eval/token", json=body)
        assert r.status_code == 200, r.text
        return track(client, r.json()["token"])
    return make
