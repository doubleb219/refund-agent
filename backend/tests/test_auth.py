"""Customer + admin authentication: login, identity-from-token, and the rule
that a customer can only ever act as themselves (identity is never client-supplied)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import auth
from app import main as main_module
from app.database import get_session
from app.main import app

CUSTOMER_EMAIL = "liam.chen@outlook.com"  # seed customer #2
PASSWORD = "demo1234"  # config.seed_customer_password used by the seeder


@pytest.fixture
def client(seeded_session, monkeypatch):
    monkeypatch.setattr(main_module.settings, "auth_secret", "test-auth-secret")
    monkeypatch.setattr(main_module.settings, "admin_username", "admin")
    monkeypatch.setattr(main_module.settings, "admin_password", "admin1234")
    app.dependency_overrides[get_session] = lambda: seeded_session
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def _login(client, email=CUSTOMER_EMAIL, password=PASSWORD):
    return client.post("/auth/login", json={"email": email, "password": password})


# --- password hashing primitive ---
def test_password_hash_roundtrip():
    h = auth.hash_password("s3cret")
    assert h.startswith("pbkdf2_sha256$")
    assert auth.verify_password("s3cret", h)
    assert not auth.verify_password("wrong", h)
    assert not auth.verify_password("s3cret", None)


# --- customer login ---
def test_login_rejects_bad_password(client):
    assert _login(client, password="nope").status_code == 401


def test_login_rejects_unknown_email(client):
    assert _login(client, email="ghost@example.com").status_code == 401


def test_login_succeeds_and_returns_token(client):
    r = _login(client)
    assert r.status_code == 200
    body = r.json()
    assert body["token"]
    assert body["customer"]["email"] == CUSTOMER_EMAIL
    assert "password_hash" not in body["customer"]  # never leak the hash


def test_login_is_case_insensitive_on_email(client):
    assert _login(client, email=CUSTOMER_EMAIL.upper()).status_code == 200


# --- identity from token ---
def test_me_requires_token(client):
    assert client.get("/me").status_code == 401


def test_me_returns_authenticated_customer(client):
    token = _login(client).json()["token"]
    r = client.get("/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["id"] == 2


def test_my_orders_returns_only_own_orders(client):
    token = _login(client).json()["token"]
    orders = client.get("/my/orders", headers={"Authorization": f"Bearer {token}"}).json()
    assert orders, "customer 2 should have seeded orders"
    assert all(o["customer_id"] == 2 for o in orders)


# --- chat is gated and identity is not client-supplied ---
def test_chat_requires_auth(client):
    assert client.post("/chat", json={"message": "refund order 101"}).status_code == 401


def test_chat_rejects_customer_id_in_body(client):
    # extra="forbid" means a client cannot smuggle an identity into the body.
    token = _login(client).json()["token"]
    r = client.post(
        "/chat",
        headers={"Authorization": f"Bearer {token}"},
        json={"message": "refund", "customer_id": 999},
    )
    assert r.status_code == 422


def test_chat_history_requires_auth(client):
    assert client.get("/my/chat").status_code == 401
    assert client.delete("/my/chat").status_code == 401


def test_chat_history_persists_and_clears(client):
    token = _login(client).json()["token"]
    h = {"Authorization": f"Bearer {token}"}
    assert client.get("/my/chat", headers=h).json() == []

    client.post("/chat", headers=h, json={"message": "refund order 101"})
    hist = client.get("/my/chat", headers=h).json()
    assert [m["role"] for m in hist] == ["user", "agent"]
    assert hist[0]["text"] == "refund order 101"
    assert hist[1]["order_id"] == 101  # resolved from the message and stored

    assert client.delete("/my/chat", headers=h).status_code == 204
    assert client.get("/my/chat", headers=h).json() == []


def test_chat_multi_item_refund(client):
    # Liam (customer 2) owns order 101 (clean -> approved) and 114 (90d -> denied).
    token = _login(client).json()["token"]
    h = {"Authorization": f"Bearer {token}"}
    r = client.post("/chat", headers=h, json={"message": "Please refund order 101 and order 114"})
    assert r.status_code == 200
    body = r.json()
    assert body["results"] and len(body["results"]) == 2
    by_order = {it["order_id"]: it for it in body["results"]}
    assert by_order[101]["decision"] == "approved"
    assert by_order[114]["decision"] == "denied"
    assert all(it["trace_id"] for it in body["results"])
    # Combined reply mentions both products.
    assert "Headphones" in body["reply"] and "Jacket" in body["reply"]


def test_refund_all_requires_confirmation(client):
    token = _login(client).json()["token"]
    h = {"Authorization": f"Bearer {token}"}

    orders = client.get("/my/orders", headers=h).json()
    actionable = [o for o in orders if o["refund_status"] in ("none", "requested")]
    refunded = [o for o in orders if o["refund_status"] == "refunded"]
    assert actionable  # sanity

    # Turn 1: "refund all" asks to confirm and does NOT process anything, and only
    # offers refundable orders (already-refunded ones are excluded).
    r1 = client.post("/chat", headers=h, json={"message": "Can you refund all products?"}).json()
    assert r1["reason"] == "confirm_refund_all"
    assert r1["results"] is None
    assert "confirm" in r1["reply"].lower()
    for o in refunded:
        assert f"order {o['id']}" not in r1["reply"]

    # Turn 2: confirming processes every REFUNDABLE order (structured reply).
    r2 = client.post("/chat", headers=h, json={"message": "yes"}).json()
    assert r2["results"] and len(r2["results"]) == len(actionable)
    by = {it["order_id"]: it["decision"] for it in r2["results"]}
    assert by.get(101) == "approved"
    assert r2["reply"].startswith("Here's the status")
    assert "•" in r2["reply"]  # per-product bullets


def test_chat_runs_as_authenticated_customer(client):
    token = _login(client).json()["token"]
    r = client.post(
        "/chat",
        headers={"Authorization": f"Bearer {token}"},
        json={"message": "I'd like to return my headphones (order 101).", "order_id": 101},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["decision"] in {"approved", "denied", "escalated", None}
    assert body["trace_id"]


# --- admin login ---
def test_admin_login_rejects_bad_credentials(client):
    assert client.post("/auth/admin/login", json={"username": "admin", "password": "x"}).status_code == 401


def test_admin_login_issues_token_that_unlocks_dashboard(client):
    token = client.post(
        "/auth/admin/login", json={"username": "admin", "password": "admin1234"}
    ).json()["token"]
    # Bearer admin token unlocks the admin endpoints.
    assert client.get("/policy", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    assert client.get("/traces", headers={"Authorization": f"Bearer {token}"}).status_code == 200


def test_customer_token_cannot_access_admin(client):
    token = _login(client).json()["token"]
    assert client.get("/traces", headers={"Authorization": f"Bearer {token}"}).status_code == 401
    assert client.get("/policy", headers={"Authorization": f"Bearer {token}"}).status_code == 401
