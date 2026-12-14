import base64
import hashlib
import json
import secrets

import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text

from zeroloot.auth import COOKIE, hasher
from zeroloot.main import app

AUTH = "/api/v1/auth/"
INFO = "/api/v1/system/info"


@pytest.fixture(autouse=True)
def config(monkeypatch, tmp_path):
    monkeypatch.setenv("ZEROLOOT_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ZEROLOOT_STATIC_DIR", str(tmp_path / "static"))
    monkeypatch.setenv("ZEROLOOT_COOKIE_SECURE", "false")
    monkeypatch.delenv("ZEROLOOT_MASTER_KEY_FILE", raising=False)


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


@pytest.fixture
def credentials():
    return {"username": "admin", "password": secrets.token_urlsafe(24)}


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/").status_code == 404
    assert set(inspect(app.state.db).get_table_names()) >= {
        "platforms",
        "settings",
        "offers",
        "users",
        "ui_sessions",
        "scan_runs",
    }
    columns = {c["name"] for c in inspect(app.state.db).get_columns("scan_runs")}
    assert columns == {
        "id",
        "connector",
        "trigger",
        "started_at",
        "finished_at",
        "status",
        "offers_found",
        "message",
    }
    with app.state.db.connect() as conn:
        assert conn.scalar(text("PRAGMA journal_mode")) == "wal"
        assert conn.scalar(text("PRAGMA foreign_keys")) == 1


def test_auth(client, credentials):
    assert client.get(INFO).status_code == 401
    assert client.get(AUTH + "status").json() == {
        "setup_required": True,
        "authenticated": False,
        "username": None,
    }
    short = secrets.token_hex(4)
    bad = client.post(AUTH + "setup", json={**credentials, "password": short})
    assert bad.status_code == 422
    assert short not in bad.text
    result = client.post(AUTH + "setup", json=credentials)
    assert result.status_code == 200
    assert result.json() == {"username": "admin"}
    header = result.headers["set-cookie"].lower()
    assert all(v in header for v in ("httponly", "samesite=strict", "path=/"))
    assert client.post(AUTH + "setup", json=credentials).status_code == 409
    assert client.get(AUTH + "status").json() == {
        "setup_required": False,
        "authenticated": True,
        "username": "admin",
    }
    info = client.get(INFO)
    assert info.status_code == 200
    assert info.json()["database"] == {
        "engine": "sqlite",
        "revision": "0003",
        "journal_mode": "wal",
    }
    assert not info.json()["master_key_configured"]
    assert not info.json()["encryption_available"]
    token = client.cookies[COOKIE]
    with app.state.db.connect() as conn:
        stored = conn.scalar(text("SELECT token_hash FROM ui_sessions"))
        assert stored == hashlib.sha256(token.encode()).hexdigest()
    assert client.post(AUTH + "logout", json={}).status_code == 204
    assert COOKIE not in client.cookies
    client.cookies.set(COOKIE, token)
    assert client.get(INFO).status_code == 401
    client.cookies.clear()
    for change in ({"username": "unknown"}, {"password": short}):
        failure = client.post(AUTH + "login", json={**credentials, **change})
        assert failure.status_code == 401
        assert failure.json() == {"detail": "Identifiants invalides"}
    assert client.post(AUTH + "login", json=credentials).status_code == 200
    assert client.get(INFO).status_code == 200
    with app.state.db.begin() as conn:
        conn.execute(text("UPDATE ui_sessions SET expires_at = CURRENT_TIMESTAMP"))
    assert client.get(INFO).status_code == 401


def test_login_rehash(client, credentials):
    weak = PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1)
    with app.state.db.begin() as conn:
        conn.execute(
            text("INSERT INTO users (username, password_hash) VALUES (:n, :h)"),
            {"n": credentials["username"], "h": weak.hash(credentials["password"])},
        )
    query = text("SELECT password_hash FROM users")
    with app.state.db.connect() as conn:
        before = conn.scalar(query)
    assert hasher.check_needs_rehash(before)
    assert client.post(AUTH + "login", json=credentials).status_code == 200
    with app.state.db.connect() as conn:
        after = conn.scalar(query)
    assert after != before
    assert not hasher.check_needs_rehash(after)
    client.cookies.clear()
    assert client.post(AUTH + "login", json=credentials).status_code == 200
    assert client.get(INFO).status_code == 200


@pytest.mark.parametrize("route", ["login", "setup", "logout"])
def test_json_required(client, route):
    result = client.post(AUTH + route, content="{}")
    assert result.status_code == 415
    assert result.headers["cache-control"] == "no-store"


def test_login_text_plain(client, credentials):
    result = client.post(
        AUTH + "login",
        content=json.dumps(credentials),
        headers={"Content-Type": "text/plain"},
    )
    assert result.status_code == 415
    assert result.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    ("media", "accepted"),
    [
        ("application/json; charset=utf-8", True),
        ("application/jsonx", False),
        ("text/plain", False),
    ],
)
def test_json_media_type(client, credentials, media, accepted):
    result = client.post(
        AUTH + "setup",
        content=json.dumps(credentials),
        headers={"Content-Type": media},
    )
    assert result.status_code == (200 if accepted else 415)
    assert result.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("size", [None, 31, 32, 33, 0])
def test_key(monkeypatch, tmp_path, size, credentials):
    key = tmp_path / "key"
    if size is not None:
        key.write_bytes(base64.b64encode(secrets.token_bytes(size)) if size else b"!")
    monkeypatch.setenv("ZEROLOOT_MASTER_KEY_FILE", str(key))
    monkeypatch.setenv("ZEROLOOT_COOKIE_SECURE", "true")
    with TestClient(app, base_url="https://testserver") as client:
        result = client.post(AUTH + "setup", json=credentials)
        assert "Secure" in result.headers["set-cookie"]
        info = client.get(INFO).json()
        assert info["master_key_configured"] is (size == 32)
        assert info["encryption_available"] is (size == 32)


def test_frontend(tmp_path):
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("Accueil")
    (static / "app.js").write_text("script")
    with TestClient(app) as client:
        assert client.get("/app.js").text == "script"
        assert client.get("/offers/123").text == "Accueil"
        for method in ("GET", "POST"):
            result = client.request(method, "/api/missing")
            assert result.status_code == 404
            assert "detail" in result.json()
