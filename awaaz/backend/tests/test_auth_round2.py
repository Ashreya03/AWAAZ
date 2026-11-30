from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import User


def test_register_with_email_identifier_and_sign_back_in(client):
    payload = {
        "username": "Resident.One@example.com",
        "name": "Resident One",
        "password": "a-long-demo-password",
        "preferred_language": "te",
    }
    created = client.post("/api/v1/auth/register", json=payload)
    assert created.status_code == 201, created.text
    first = created.json()
    assert first["user"]["role"] == "citizen"
    assert first["user"]["preferred_language"] == "te"

    with SessionLocal() as db:
        stored = db.execute(select(User).where(User.username == "resident.one@example.com")).scalar_one()
        assert "argon2" in stored.password_hash.lower()
        assert stored.password_hash != payload["password"]

    signed_out = client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {first['access_token']}"})
    assert signed_out.status_code == 204

    signed_in = client.post("/api/v1/auth/login", json={
        "username": "resident.one@example.com",
        "password": payload["password"],
    })
    assert signed_in.status_code == 200, signed_in.text
    second = signed_in.json()
    assert second["user"]["id"] == first["user"]["id"]
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {second['access_token']}"})
    assert me.status_code == 200
    assert me.json()["username"] == "resident.one@example.com"


def test_register_with_plain_username_and_duplicate_is_rejected(client):
    payload = {
        "username": "resident_two",
        "name": "Resident Two",
        "password": "another-long-password",
        "preferred_language": "hi",
    }
    assert client.post("/api/v1/auth/register", json=payload).status_code == 201
    duplicate = client.post("/api/v1/auth/register", json=payload)
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"]


def test_weak_password_is_rejected_and_bad_login_returns_401(client):
    weak = client.post("/api/v1/auth/register", json={
        "username": "weak_user",
        "name": "Weak User",
        "password": "short",
    })
    assert weak.status_code == 422
    bad = client.post("/api/v1/auth/login", json={"username": "weak_user", "password": "short"})
    assert bad.status_code == 401
    assert "incorrect" in bad.json()["detail"].lower()


def test_logout_requires_authentication(client):
    assert client.post("/api/v1/auth/logout").status_code == 401


def test_password_hash_helper_uses_argon2():
    hashed = hash_password("a-long-demo-password")
    assert "argon2" in hashed.lower()
