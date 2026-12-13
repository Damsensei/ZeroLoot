import secrets
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from zeroloot import ratelimit
from zeroloot.main import app
from zeroloot.ratelimit import WINDOW_SECONDS, LoginLimiter

AUTH = "/api/v1/auth/"
LOGIN = AUTH + "login"


@pytest.fixture(autouse=True)
def config(monkeypatch, tmp_path):
    monkeypatch.setenv("ZEROLOOT_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ZEROLOOT_STATIC_DIR", str(tmp_path / "static"))
    monkeypatch.setenv("ZEROLOOT_COOKIE_SECURE", "false")
    monkeypatch.setenv("ZEROLOOT_SCAN_INTERVAL_HOURS", "0")
    monkeypatch.delenv("ZEROLOOT_MASTER_KEY_FILE", raising=False)
    ratelimit.reset()
    yield
    ratelimit.reset()


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


@pytest.fixture
def credentials():
    return {"username": "admin", "password": secrets.token_urlsafe(24)}


def fail_login(client, username):
    result = client.post(
        LOGIN,
        json={"username": username, "password": secrets.token_urlsafe(24)},
    )
    assert result.status_code == 401


@pytest.mark.parametrize("username", ["admin", "unknown"])
def test_user_limit(client, credentials, username):
    assert client.post(AUTH + "setup", json=credentials).status_code == 200
    for i in range(5):
        fail_login(client, username.upper() if i % 2 else username)
    result = client.post(LOGIN, json={**credentials, "username": username})
    assert result.status_code == 429
    assert result.json() == {"detail": "Trop de tentatives, réessayez plus tard"}
    assert 1 <= int(result.headers["retry-after"]) <= WINDOW_SECONDS
    assert result.headers["cache-control"] == "no-store"
    assert "set-cookie" not in result.headers


def test_ip_limit_survives_success(client, credentials):
    assert client.post(AUTH + "setup", json=credentials).status_code == 200
    for i in range(4):
        fail_login(client, credentials["username"])
    assert client.post(LOGIN, json=credentials).status_code == 200
    for i in range(4):
        fail_login(client, credentials["username"])
    for i in range(12):
        fail_login(client, f"unknown{i}")
    result = client.post(
        LOGIN, json=credentials, headers={"X-Forwarded-For": "192.0.2.1"}
    )
    assert result.status_code == 429
    assert int(result.headers["retry-after"]) >= 1


def test_sliding_window():
    now = 0
    limiter = LoginLimiter(clock=lambda: now)
    for now in range(5):
        assert limiter.check(str(now), "Straße", lambda: False) == 0
    now = WINDOW_SECONDS - 1.1
    assert limiter.check("other", "STRASSE", pytest.fail) == 2
    now = WINDOW_SECONDS
    assert limiter.check("other", "STRASSE", lambda: False) == 0
    assert limiter.check("other", "Straße", pytest.fail) == 1
    now += WINDOW_SECONDS
    assert limiter.check("other", "Straße", lambda: True) is None


def test_capacity_and_purge():
    now = 0
    limiter = LoginLimiter(clock=lambda: now, max_keys=2)
    for now in range(3):
        limiter.check(str(now), str(now), lambda: False)
    assert list(limiter._ips.entries) == [b"1", b"2"]
    assert len(limiter._users.entries) == 2
    now = WINDOW_SECONDS + 1
    limiter.check("new", "new", lambda: True)
    assert list(limiter._ips.entries) == [b"2"]
    assert len(limiter._users.entries) == 1


def test_concurrent_attempts():
    limiter = LoginLimiter(clock=lambda: 0)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(
            pool.map(lambda _: limiter.check("ip", "user", lambda: False), range(10))
        )
    assert sorted(results) == [0] * 5 + [WINDOW_SECONDS] * 5
