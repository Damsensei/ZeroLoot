import secrets
import threading
import time
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import insert, select, text

from zeroloot import main
from zeroloot.config import scan_interval
from zeroloot.connectors import (
    Connector,
    ConnectorDegraded,
    ConnectorError,
    DiscoveredOffer,
)
from zeroloot.db import database
from zeroloot.main import app
from zeroloot.scheduler import INTERRUPTED, UNEXPECTED
from zeroloot.store import offer_status, sync_platforms, upsert_offers, utcnow
from zeroloot.tables import offers, platforms, scan_runs

OFFERS = "/api/v1/offers"
PLATFORMS = "/api/v1/platforms"
SCANS = "/api/v1/scans"
T0 = datetime(2026, 12, 13, 10, 0)


def at(hours: float) -> datetime:
    return T0 + timedelta(hours=hours)


def offer(platform, external_id, title=None, **extra):
    return DiscoveredOffer(
        platform=platform,
        external_id=external_id,
        title=title or external_id.title(),
        kind=extra.pop("kind", "game"),
        url=f"https://example.invalid/{platform}/{external_id}",
        **extra,
    )


class Fake(Connector):
    """Faux connecteur : renvoie une liste, lève une exception ou appelle une fonction."""

    def __init__(self, slug, result=()):
        super().__init__(fetch=self.no_network)
        self.slug = slug
        self.name = slug.upper()
        self.result = result
        self.calls = 0

    @staticmethod
    def no_network(url):
        pytest.fail("Accès réseau interdit")

    def discover(self):
        self.calls += 1
        result = self.result
        if callable(result):
            result = result()
        if isinstance(result, BaseException):
            raise result
        return list(result)


@pytest.fixture(autouse=True)
def config(monkeypatch, tmp_path):
    monkeypatch.setenv("ZEROLOOT_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("ZEROLOOT_STATIC_DIR", raising=False)
    monkeypatch.setenv("ZEROLOOT_COOKIE_SECURE", "false")
    monkeypatch.delenv("ZEROLOOT_MASTER_KEY_FILE", raising=False)


@pytest.fixture
def connectors(monkeypatch):
    fakes = [Fake("alpha"), Fake("beta")]
    monkeypatch.setattr(main, "all_connectors", lambda: fakes)
    return fakes


def sign_up(client):
    credentials = {"username": "admin", "password": secrets.token_urlsafe(24)}
    assert client.post("/api/v1/auth/setup", json=credentials).status_code == 200


@pytest.fixture
def client(connectors):
    with TestClient(app) as client:
        app.state.clock = lambda: T0
        sign_up(client)
        yield client


def wait(client):
    for _ in range(500):
        if not client.get(SCANS).json()["running"]:
            return
        time.sleep(0.01)
    pytest.fail("Scan non terminé")


def scan(client, now=None):
    if now is not None:
        app.state.clock = lambda: now
    result = client.post(SCANS, json={})
    assert result.status_code == 202
    assert result.json() == {"status": "started"}
    wait(client)


def parse(value):
    date = datetime.fromisoformat(value)
    assert date.utcoffset() == timedelta(0)
    return date.replace(tzinfo=None)


def titles(client, **params):
    result = client.get(OFFERS, params=params)
    assert result.status_code == 200
    body = result.json()
    assert body["total"] == len(body["items"])
    return [item["title"] for item in body["items"]]


def test_scan_interval_setting():
    assert scan_interval("6") == 6
    assert scan_interval(" 0.5 ") == 0.5
    assert scan_interval("0") == 0
    for raw in ("", "abc", "-1", "nan", "inf", "0.1", "9000"):
        with pytest.raises(ValueError, match="ZEROLOOT_SCAN_INTERVAL_HOURS"):
            scan_interval(raw)


def test_invalid_interval_fails_startup(monkeypatch):
    monkeypatch.setenv("ZEROLOOT_SCAN_INTERVAL_HOURS", "souvent")
    with (
        pytest.raises(ValueError, match="ZEROLOOT_SCAN_INTERVAL_HOURS"),
        TestClient(app),
    ):
        pass


def test_upsert_keeps_history(tmp_path):
    engine = database(tmp_path)
    try:
        with engine.begin() as conn:
            sync_platforms(conn, [Fake("alpha")])
            sync_platforms(conn, [Fake("alpha")])  # idempotent
            pid = conn.scalar(select(platforms.c.id))
            assert conn.scalar(select(platforms.c.enabled)) is True
            found = [
                offer("alpha", "a", ends_at=datetime(2026, 12, 20, tzinfo=UTC)),
                offer("alpha", "a", "Doublon du lot"),
                offer("alpha", "b", kind="dlc"),
                offer("alpha", "c", kind="bundle"),  # invalide : ignorée
            ]
            assert upsert_offers(conn, pid, found, at(0)) == 2
            renamed = [offer("alpha", "a", "Nouveau titre", image_url="https://i/x")]
            assert upsert_offers(conn, pid, renamed, at(6)) == 1
            rows = {r.external_id: r for r in conn.execute(select(offers))}
        assert set(rows) == {"a", "b"}  # b n'est jamais supprimée
        a = rows["a"]
        assert (a.title, a.image_url, a.ends_at) == (
            "Nouveau titre",
            "https://i/x",
            None,
        )
        assert (a.first_seen_at, a.last_seen_at) == (at(0), at(6))
        assert rows["b"].last_seen_at == at(0)
        assert rows["b"].kind == "dlc"
    finally:
        engine.dispose()


def test_offer_status():
    class Row:
        def __init__(self, starts=None, ends=None, seen=T0):
            self.starts_at, self.ends_at, self.last_seen_at = starts, ends, seen

    assert offer_status(Row(starts=at(1), ends=at(5)), T0, None) == "upcoming"
    assert offer_status(Row(starts=at(-1), ends=at(5)), T0, None) == "active"
    assert offer_status(Row(ends=T0), T0, None) == "expired"
    assert offer_status(Row(ends=at(-1)), T0, at(-10)) == "expired"
    assert offer_status(Row(), T0, None) == "active"
    assert offer_status(Row(seen=at(-6)), T0, at(-6)) == "active"
    assert offer_status(Row(seen=at(-12)), T0, at(-6)) == "expired"


def test_scan_isolation_and_status(client, connectors):
    alpha, beta = connectors
    alpha.result = [
        offer("alpha", "open", "Sans fin"),
        offer("alpha", "soon", "Bientôt", starts_at=at(24), ends_at=at(48)),
        offer("alpha", "week", "Semaine", ends_at=at(72)),
    ]
    beta.result = [offer("beta", "keep", "Conservé", ends_at=at(100))]
    scan(client, T0)
    assert client.get(OFFERS).json()["total"] == 4

    # Second scan : alpha n'a plus "open", beta dégradé, gamma plante.
    gamma = Fake("gamma", RuntimeError("token=" + secrets.token_hex(8)))
    app.state.connectors = [alpha, beta, gamma]
    alpha.result = alpha.result[1:]
    beta.result = ConnectorDegraded("HTTP 403")
    scan(client, at(6))

    runs = client.get(SCANS).json()
    assert runs["total"] == 5 and runs["running"] is False
    latest = {run["connector"]: run for run in runs["items"][:3]}
    assert {k: v["status"] for k, v in latest.items()} == {
        "alpha": "ok",
        "beta": "degraded",
        "gamma": "error",
    }
    assert latest["gamma"]["message"] == UNEXPECTED
    assert "token" not in client.get(SCANS).text
    assert latest["beta"]["message"] == "HTTP 403"
    assert latest["alpha"]["offers_found"] == 2
    assert all(run["trigger"] == "manual" for run in runs["items"])
    assert parse(latest["alpha"]["started_at"]) == at(6)
    assert parse(latest["alpha"]["finished_at"]) == at(6)

    # Offre sans fin absente du dernier scan ok : expirée mais conservée.
    everything = client.get(OFFERS, params={"status": "all"}).json()["items"]
    status = {item["external_id"]: item["status"] for item in everything}
    assert status == {
        "open": "expired",
        "soon": "upcoming",
        "week": "active",
        "keep": "active",  # beta dégradé : ses offres sont conservées
    }
    week = next(item for item in everything if item["external_id"] == "week")
    assert week["platform"] == "alpha" and week["platform_name"] == "ALPHA"
    assert week["license_platform"] == "alpha"
    assert parse(week["first_seen_at"]) == T0
    assert parse(week["last_seen_at"]) == at(6)
    assert parse(week["ends_at"]) == at(72)
    assert week["starts_at"] is None and week["image_url"] is None

    items = {p["slug"]: p for p in client.get(PLATFORMS).json()["items"]}
    assert list(items) == ["alpha", "beta", "gamma"]
    assert items["alpha"]["state"] == "ok"
    assert items["alpha"]["active_offers"] == 1
    assert items["alpha"]["capabilities"] == ["discover_public"]
    assert items["alpha"]["enabled"] is True
    assert parse(items["alpha"]["last_success_at"]) == at(6)
    assert items["beta"]["state"] == "degraded"
    assert parse(items["beta"]["last_success_at"]) == T0
    assert items["beta"]["last_scan"]["status"] == "degraded"
    assert items["gamma"]["state"] == "error"
    assert items["gamma"]["last_success_at"] is None

    # Plus tard, la semaine est passée.
    app.state.clock = lambda: at(80)
    assert titles(client) == ["Conservé"]
    assert titles(client, status="expired") == ["Bientôt", "Semaine", "Sans fin"]


def test_connector_error_message(client, connectors):
    connectors[0].result = ConnectorError("JSON invalide")
    connectors[1].result = lambda: None  # renvoie un type inattendu
    scan(client)
    runs = {run["connector"]: run for run in client.get(SCANS).json()["items"]}
    assert runs["alpha"]["status"] == "error"
    assert runs["alpha"]["message"] == "JSON invalide"
    assert runs["beta"]["status"] == "error"
    assert runs["beta"]["message"] == UNEXPECTED


def test_scan_lock(client, connectors):
    started, release = threading.Event(), threading.Event()

    def blocking():
        started.set()
        assert release.wait(5)
        return [offer("alpha", "x")]

    connectors[0].result = blocking
    assert client.post(SCANS, json={}).status_code == 202
    assert started.wait(5)
    assert client.get(SCANS).json()["running"] is True
    conflict = client.post(SCANS, json={})
    assert conflict.status_code == 409
    assert conflict.json() == {"detail": "Un scan est déjà en cours"}
    release.set()
    wait(client)
    assert connectors[0].calls == 1
    assert client.post(SCANS, json={}).status_code == 202
    wait(client)
    assert connectors[0].calls == 2


def test_scan_requires_json(client):
    assert client.post(SCANS, content="{}").status_code == 415


def seed(tmp_path, *runs):
    engine = database(tmp_path)
    try:
        with engine.begin() as conn:
            for values in runs:
                conn.execute(insert(scan_runs).values(offers_found=0, **values))
    finally:
        engine.dispose()


@pytest.mark.parametrize(
    ("age", "expected"),
    [(None, True), (7, True), (1, False)],
)
def test_startup_scan(monkeypatch, tmp_path, connectors, age, expected):
    monkeypatch.setenv("ZEROLOOT_SCAN_INTERVAL_HOURS", "6")
    if age is not None:
        started = utcnow() - timedelta(hours=age)
        seed(
            tmp_path,
            {
                "connector": "alpha",
                "trigger": "manual",
                "status": "ok",
                "started_at": started,
                "finished_at": started,
            },
        )
    with TestClient(app) as client:
        sign_up(client)
        deadline = time.monotonic() + 5
        while expected and connectors[1].calls == 0 and time.monotonic() < deadline:
            time.sleep(0.01)
        wait(client)
        items = client.get(SCANS).json()["items"]
    triggers = [run["trigger"] for run in items if run["trigger"] == "startup"]
    assert len(triggers) == (2 if expected else 0)
    assert connectors[0].calls == (1 if expected else 0)


def test_orphan_run_marked_interrupted(tmp_path, connectors):
    seed(
        tmp_path,
        {
            "connector": "alpha",
            "trigger": "scheduled",
            "status": "running",
            "started_at": at(-1),
        },
    )
    with TestClient(app) as client:
        sign_up(client)
        (run,) = client.get(SCANS).json()["items"]
    assert run["status"] == "error"
    assert run["message"] == INTERRUPTED
    assert run["finished_at"] is not None


def test_offers_filters_and_sort(client, connectors):
    alpha, beta = connectors
    alpha.result = [
        offer("alpha", "z", "Zèbre", ends_at=at(10)),
        offer("alpha", "n", "Éternel"),
        offer(
            "alpha",
            "d",
            "Zèbre DLC",
            kind="dlc",
            ends_at=at(5),
            ownership="subscription",
            license_platform="beta",
        ),
        offer("alpha", "old", "Ancien", ends_at=at(-1)),
    ]
    beta.result = [offer("beta", "b", "Beta zèbre", starts_at=at(2), ends_at=at(3))]
    scan(client)
    assert titles(client) == ["Beta zèbre", "Zèbre DLC", "Zèbre", "Éternel"]
    assert titles(client, sort="ends_at", status="current") == titles(client)
    assert titles(client, status="active") == ["Zèbre DLC", "Zèbre", "Éternel"]
    assert titles(client, status="upcoming") == ["Beta zèbre"]
    assert titles(client, status="expired") == ["Ancien"]
    assert len(titles(client, status="all")) == 5
    assert titles(client, platform="beta") == ["Beta zèbre"]
    assert titles(client, platform="inconnue") == []
    assert titles(client, kind="dlc") == ["Zèbre DLC"]
    assert titles(client, q="ZÈBRE", kind="game") == ["Beta zèbre", "Zèbre"]
    assert titles(client, q="éter") == ["Éternel"]
    dlc = client.get(OFFERS, params={"kind": "dlc"}).json()["items"][0]
    assert (dlc["ownership"], dlc["license_platform"]) == ("subscription", "beta")
    for params in (
        {"status": "soon"},
        {"kind": "bundle"},
        {"sort": "title"},
        {"q": "x" * 201},
    ):
        result = client.get(OFFERS, params=params)
        assert result.status_code == 422
        assert result.json() == {"detail": "Données invalides"}


def test_scans_pagination(client, connectors):
    with app.state.db.begin() as conn:
        for hour in range(5):
            conn.execute(
                insert(scan_runs).values(
                    connector="alpha",
                    trigger="scheduled",
                    status="ok",
                    offers_found=hour,
                    started_at=at(hour),
                    finished_at=at(hour),
                )
            )
    page = client.get(SCANS, params={"limit": 2, "offset": 1}).json()
    assert (page["total"], page["limit"], page["offset"]) == (5, 2, 1)
    assert [run["offers_found"] for run in page["items"]] == [3, 2]
    assert client.get(SCANS).json()["limit"] == 20
    for params in ({"limit": 0}, {"limit": 101}, {"offset": -1}, {"limit": "a"}):
        assert client.get(SCANS, params=params).status_code == 422


def test_authentication_required(connectors):
    with TestClient(app) as client:
        for method, path in (
            ("GET", OFFERS),
            ("GET", PLATFORMS),
            ("GET", SCANS),
            ("POST", SCANS),
        ):
            result = client.request(method, path, json={} if method == "POST" else None)
            assert result.status_code == 401
            assert result.headers["cache-control"] == "no-store"
        assert client.get(OFFERS, params={"status": "bad"}).status_code == 401
        with app.state.db.connect() as conn:
            assert conn.scalar(text("SELECT COUNT(*) FROM scan_runs")) == 0
        assert connectors[0].calls == 0
