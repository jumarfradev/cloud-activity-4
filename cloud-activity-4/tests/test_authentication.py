"""Authentication endpoints, backed by PostgreSQL (users) and Redis (sessions)."""

import uuid

import pytest


def test_register_assigns_unique_integer_external_id(client):
    a = client.post("/register", json={"email": f"{uuid.uuid4().hex}@x.com", "password": "p"})
    b = client.post("/register", json={"email": f"{uuid.uuid4().hex}@x.com", "password": "p"})
    assert a.status_code == 201 and b.status_code == 201
    assert isinstance(a.json()["external_id"], int)
    assert a.json()["external_id"] != b.json()["external_id"]


def test_register_duplicate_email_conflicts(client):
    email = f"{uuid.uuid4().hex}@x.com"
    assert client.post("/register", json={"email": email, "password": "p"}).status_code == 201
    assert client.post("/register", json={"email": email, "password": "p"}).status_code == 409


@pytest.mark.parametrize(
    "payload",
    [
        {"email": "ghost@example.com", "password": "whatever"},  # unknown user
        {"email": "known", "password": "wrong"},  # bad password (patched below)
    ],
)
def test_login_failures_return_uniform_401(client, payload):
    """The same 401 for both cases: it must not leak which e-mails exist."""
    if payload["email"] == "known":
        email = f"{uuid.uuid4().hex}@x.com"
        client.post("/register", json={"email": email, "password": "right"})
        payload = {"email": email, "password": "wrong"}
    assert client.post("/login", json=payload).status_code == 401


def test_introspect_returns_user_and_never_the_password(client, user):
    external_id, headers = user
    r = client.get("/introspect", headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert body["external_id"] == external_id
    assert "password" not in body and "password_hash" not in body


def test_introspect_rejects_unknown_token(client):
    assert client.get("/introspect", headers={"Auth": "not-a-token"}).status_code == 401


def test_logout_removes_the_session_from_redis(client, user):
    _, headers = user
    assert client.post("/logout", headers=headers).status_code == 200
    assert client.get("/introspect", headers=headers).status_code == 401
    assert client.post("/logout", headers=headers).status_code == 401  # already gone
