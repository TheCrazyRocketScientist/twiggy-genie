import uuid

# Users created during the test session; conftest deletes them at the end.
created_users: list[uuid.UUID] = []


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def track(client, token: str) -> str:
    created_users.append(uuid.UUID(client.get("/api/me", headers=auth(token)).json()["id"]))
    return token
