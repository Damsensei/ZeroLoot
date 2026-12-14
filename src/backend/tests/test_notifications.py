"""API des notifications et worker d'envoi, hors ligne (faux client Discord)."""

import asyncio
import base64
import logging
import os
import secrets
import threading
import time
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import insert, select, update

from zeroloot import main, outbox
from zeroloot.config import notify_interval, timezone
from zeroloot.connectors import Connector, DiscoveredOffer
from zeroloot.crypto import SecretBox
from zeroloot.db import database
from zeroloot.discord import SendResult
from zeroloot.main import app
from zeroloot.notifier import PURPOSE, Notifier
from zeroloot.tables import notification_channels, notifications

BASE = "/api/v1/notifications"
CHANNELS = BASE + "/channels"
HISTORY = BASE + "/history"
SETTINGS = BASE + "/settings"
T0 = datetime(2026, 12, 14, 10, 0)
UNAVAILABLE = "Chiffrement indisponible : clé maîtresse absente ou invalide"
CHANNEL_KEYS = {
    "id",
    "name",
    "enabled",
    "webhook_hint",
    "events",
    "platforms",
    "kinds",
    "created_at",
    "updated_at",
    "last_sent_at",
}


def at(seconds: float) -> datetime:
    return T0 + timedelta(seconds=seconds)


def webhook() -> tuple[str, str]:
    """URL de webhook factice générée à l'exécution, et son jeton."""
    token = secrets.token_urlsafe(48)
    ident = 10**17 + secrets.randbelow(9 * 10**17)
    return f"https://discord.com/api/webhooks/{ident}/{token}", token


class FakeSender:
    """Faux client Discord : enregistre les appels, renvoie des résultats prévus."""

    def __init__(self, delay: float = 0.0):
        self.calls: list[tuple[str, dict]] = []
        self.results: list[SendResult] = []
        self.delay = delay
        self.lock = threading.Lock()

    def send(self, url: str, payload: dict) -> SendResult:
        if self.delay:
            time.sleep(self.delay)
        with self.lock:
            self.calls.append((url, payload))
            return self.results.pop(0) if self.results else SendResult(True, 204)

    def embeds(self) -> list[list[str]]:
        return [
            [embed["title"] for embed in payload.get("embeds", [])]
            for _, payload in self.calls
        ]


class Fake(Connector):
    def __init__(self, slug):
        super().__init__(fetch=self.no_network)
        self.slug = slug
        self.name = slug.title()
        self.result: list[DiscoveredOffer] = []

    @staticmethod
    def no_network(url):
        pytest.fail("Accès réseau interdit")

    def discover(self):
        return list(self.result)


def offer(slug, external_id, kind="game", ends_in_days=10):
    return DiscoveredOffer(
        platform=slug,
        external_id=external_id,
        title=external_id.title(),
        kind=kind,
        url=f"https://example.invalid/{slug}/{external_id}",
        ends_at=datetime(2026, 12, 14, tzinfo=UTC) + timedelta(days=ends_in_days),
    )


@pytest.fixture(autouse=True)
def config(monkeypatch, tmp_path):
    key = tmp_path / "master.key"
    key.write_bytes(base64.b64encode(os.urandom(32)))
    monkeypatch.setenv("ZEROLOOT_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("ZEROLOOT_STATIC_DIR", raising=False)
    monkeypatch.setenv("ZEROLOOT_COOKIE_SECURE", "false")
    monkeypatch.setenv("ZEROLOOT_MASTER_KEY_FILE", str(key))
    monkeypatch.setenv("TZ", "UTC")


@pytest.fixture
def connector(monkeypatch):
    fake = Fake("alpha")
    monkeypatch.setattr(main, "all_connectors", lambda: [fake])
    return fake


@pytest.fixture
def sender():
    return FakeSender()


def sign_up(client):
    credentials = {"username": "admin", "password": secrets.token_urlsafe(24)}
    assert client.post("/api/v1/auth/setup", json=credentials).status_code == 200


@pytest.fixture
def client(connector, sender):
    with TestClient(app) as client:
        app.state.clock = lambda: T0
        app.state.discord_sender = sender
        sign_up(client)
        yield client


def set_clock(value: datetime):
    app.state.clock = lambda: value


def scan(client, now: datetime):
    set_clock(now)
    assert client.post("/api/v1/scans", json={}).status_code == 202
    for _ in range(500):
        if not client.get("/api/v1/scans").json()["running"]:
            return
        time.sleep(0.01)
    pytest.fail("Scan non terminé")


def create(client, url=None, **extra):
    body = {"name": "Mon serveur", "webhook_url": url or webhook()[0], **extra}
    result = client.post(CHANNELS, json=body)
    assert result.status_code == 201, result.text
    return result.json()


def run(client, coroutine_function):
    """Exécute une coroutine dans la boucle de l'application de test."""
    return client.portal.call(coroutine_function)


def stored(channel_id=None):
    query = select(notifications).order_by(notifications.c.id)
    if channel_id is not None:
        query = query.where(notifications.c.channel_id == channel_id)
    with app.state.db.connect() as conn:
        return list(conn.execute(query))


def history(client, **params):
    result = client.get(HISTORY, params=params)
    assert result.status_code == 200
    return result.json()


# --- API ---------------------------------------------------------------------


def test_crud_never_exposes_webhook(client, caplog):
    caplog.set_level(logging.DEBUG)
    url, token = webhook()
    responses = []
    result = client.post(CHANNELS, json={"name": " Alertes ", "webhook_url": url})
    responses.append(result)
    assert result.status_code == 201
    channel = result.json()
    assert set(channel) == CHANNEL_KEYS
    assert channel["name"] == "Alertes" and channel["enabled"] is True
    assert channel["events"] == {
        "new_offer": True,
        "reminder_3d": True,
        "reminder_1d": True,
        "reminder_6h": True,
        "weekly_summary": True,
    }
    assert channel["platforms"] == [] and channel["kinds"] == []
    assert channel["webhook_hint"].startswith("https://discord.com/api/webhooks/")
    assert channel["created_at"].endswith("+00:00")
    assert channel["last_sent_at"] is None

    with app.state.db.connect() as conn:
        encrypted = conn.scalar(select(notification_channels.c.webhook_encrypted))
    assert (
        encrypted.startswith("v1.") and url not in encrypted and token not in encrypted
    )
    box = SecretBox.from_env()
    assert box.decrypt(encrypted, purpose=PURPOSE, ident=str(channel["id"])) == url

    path = f"{CHANNELS}/{channel['id']}"
    result = client.put(
        path,
        json={
            "name": "Renommé",
            "enabled": False,
            "events": {"weekly_summary": False},
            "platforms": ["alpha", "alpha"],
            "kinds": ["dlc"],
        },
    )
    responses.append(result)
    assert result.status_code == 200
    updated = result.json()
    assert updated["name"] == "Renommé" and updated["enabled"] is False
    assert updated["events"]["weekly_summary"] is False
    assert updated["events"]["new_offer"] is True
    assert updated["platforms"] == ["alpha"] and updated["kinds"] == ["dlc"]
    assert updated["webhook_hint"] == channel["webhook_hint"]

    new_url, new_token = webhook()
    result = client.put(path, json={"webhook_url": new_url})
    responses.append(result)
    assert result.status_code == 200
    assert result.json()["webhook_hint"] != channel["webhook_hint"]
    with app.state.db.connect() as conn:
        encrypted = conn.scalar(select(notification_channels.c.webhook_encrypted))
    assert box.decrypt(encrypted, purpose=PURPOSE, ident=str(channel["id"])) == new_url

    bad_url = url.replace("discord.com", "evil.example")
    for method, target in (("post", CHANNELS), ("put", path)):
        body = {"name": "x", "webhook_url": bad_url}
        if method == "put":
            body = {"webhook_url": bad_url + "/" + token}
        result = getattr(client, method)(target, json=body)
        responses.append(result)
        assert result.status_code == 422
        assert result.json() == {"detail": "URL de webhook Discord invalide"}
    result = client.post(CHANNELS, json={"name": "x", "webhook_url": url, "x": token})
    responses.append(result)
    assert result.status_code == 422 and result.json() == {
        "detail": "Données invalides"
    }

    responses += [client.get(CHANNELS), client.get(HISTORY), client.get(SETTINGS)]
    assert [item["id"] for item in responses[-3].json()] == [channel["id"]]
    for response in responses:
        for secret in (url, token, new_url, new_token):
            assert secret not in response.text

    for method in ("put", "delete"):
        result = client.request(method.upper(), f"{CHANNELS}/999", json={})
        assert result.status_code == 404
    assert client.request("DELETE", path, json={}).status_code == 204
    assert client.get(CHANNELS).json() == []
    for secret in (url, token, new_url, new_token):
        assert secret not in caplog.text


def test_validation(client):
    url = webhook()[0]
    for body in (
        {"name": "", "webhook_url": url},
        {"name": "   ", "webhook_url": url},
        {"name": "x" * 101, "webhook_url": url},
        {"name": "x", "webhook_url": url, "kinds": ["bundle"]},
        {"name": "x", "webhook_url": url, "platforms": ["Bad Slug"]},
        {"name": "x", "webhook_url": url, "events": {"new_offer": "oui"}},
        {"name": "x", "webhook_url": url, "enabled": "true"},
        {"name": "x"},
    ):
        result = client.post(CHANNELS, json=body)
        assert result.status_code == 422, body
        assert url not in result.text
    assert client.get(CHANNELS).json() == []


def test_requires_session(connector):
    with TestClient(app) as client:
        assert client.get(CHANNELS).status_code == 401
        assert client.get(HISTORY).status_code == 401
        assert client.get(SETTINGS).status_code == 401
        body = {"name": "x", "webhook_url": webhook()[0]}
        assert client.post(CHANNELS, json=body).status_code == 401
        assert client.put(SETTINGS, json={}).status_code == 401
        assert client.post(f"{CHANNELS}/1/test", json={}).status_code == 401
        assert client.request("DELETE", f"{CHANNELS}/1", json={}).status_code == 401


def test_json_required(client):
    channel = create(client)
    path = f"{CHANNELS}/{channel['id']}"
    for method, target in (
        ("POST", CHANNELS),
        ("PUT", path),
        ("DELETE", path),
        ("POST", path + "/test"),
        ("POST", path + "/send-current"),
        ("PUT", SETTINGS),
    ):
        result = client.request(
            method, target, content="{}", headers={"Content-Type": "text/plain"}
        )
        assert result.status_code == 415, (method, target)
        assert result.headers["cache-control"] == "no-store"
    assert len(client.get(CHANNELS).json()) == 1


def test_without_master_key(client, connector, sender, monkeypatch):
    channel = create(client)
    path = f"{CHANNELS}/{channel['id']}"
    monkeypatch.delenv("ZEROLOOT_MASTER_KEY_FILE")
    for method, target, body in (
        ("POST", CHANNELS, {"name": "x", "webhook_url": webhook()[0]}),
        ("PUT", path, {"webhook_url": webhook()[0]}),
        ("POST", path + "/test", {}),
        ("POST", path + "/send-current", {}),
    ):
        result = client.request(method, target, json=body)
        assert result.status_code == 503, (method, target)
        assert result.json() == {"detail": UNAVAILABLE}
    assert client.put(path, json={"name": "Sans clé"}).status_code == 200
    assert client.get(CHANNELS).status_code == 200
    assert client.get(SETTINGS).json()["encryption_available"] is False
    info = client.get("/api/v1/system/info").json()
    assert info["encryption_available"] is False

    # La découverte continue ; l'annonce reste en attente, sans envoi.
    connector.result = [offer("alpha", "nouveau")]
    scan(client, at(60))
    assert client.get("/api/v1/offers").json()["total"] == 1
    assert sender.calls == []
    (row,) = stored()
    assert (row.status, row.error, row.attempts) == (
        "pending",
        "Clé maîtresse indisponible",
        0,
    )
    assert client.request("DELETE", path, json={}).status_code == 204


def test_key_restored_sends_pending(client, connector, sender, monkeypatch, tmp_path):
    create(client)
    key_file = os.environ["ZEROLOOT_MASTER_KEY_FILE"]
    monkeypatch.delenv("ZEROLOOT_MASTER_KEY_FILE")
    connector.result = [offer("alpha", "nouveau")]
    scan(client, at(60))
    assert sender.calls == []
    monkeypatch.setenv("ZEROLOOT_MASTER_KEY_FILE", key_file)
    set_clock(at(60 + 301))
    assert run(client, app.state.notifier.deliver) == 1
    assert stored()[0].status == "sent"


def test_test_endpoint(client, sender):
    url = webhook()[0]
    channel = create(client, url, enabled=False)  # envoi manuel même désactivé
    result = client.post(f"{CHANNELS}/{channel['id']}/test", json={})
    assert result.status_code == 202
    notification_id = result.json()["notification_id"]
    assert result.json() == {"notification_id": notification_id}
    (call,) = sender.calls
    assert call[0] == url
    assert call[1]["content"].startswith("Test ZeroLoot")
    item = history(client)["items"][0]
    assert (item["id"], item["type"], item["status"]) == (
        notification_id,
        "test",
        "sent",
    )
    assert item["sent_at"] and item["error"] is None
    assert client.get(CHANNELS).json()[0]["last_sent_at"] is not None
    assert client.post(f"{CHANNELS}/999/test", json={}).status_code == 404


def test_send_current_single_summary(client, connector, sender):
    connector.result = [offer("alpha", f"jeu{index}") for index in range(12)]
    scan(client, T0)
    channel = create(client)
    scan(client, at(60))
    assert sender.calls == []  # anti-inondation
    result = client.post(f"{CHANNELS}/{channel['id']}/send-current", json={})
    assert result.status_code == 202
    assert result.json() == {
        "notification_id": result.json()["notification_id"],
        "offers": 12,
    }
    (row,) = stored()
    assert row.type == "current_offers" and row.status == "sent"
    assert [len(titles) for titles in sender.embeds()] == [10, 2]
    assert history(client)["items"][0]["type"] == "current_offers"


def test_after_scan_anti_flood(client, connector, sender):
    connector.result = [offer("alpha", "ancien")]
    scan(client, T0)
    set_clock(at(60))
    create(client)
    scan(client, at(120))
    assert sender.calls == []
    connector.result = [offer("alpha", "ancien"), offer("alpha", "nouveau")]
    scan(client, at(180))
    assert sender.embeds() == [["Nouveau"]]
    scan(client, at(240))
    assert len(sender.calls) == 1
    (row,) = stored()
    assert row.status == "sent" and row.type == "new_offer"


def test_grouping_25_offers(client, connector, sender):
    channel = create(client)
    connector.result = [offer("alpha", f"jeu{index:02d}") for index in range(25)]
    scan(client, at(60))
    assert [len(titles) for titles in sender.embeds()] == [10, 10, 5]
    assert {row.status for row in stored()} == {"sent"}
    assert len(stored(channel["id"])) == 25


def test_partial_group_failure_never_resends(client, connector, sender):
    create(client)
    sender.results = [SendResult(True, 204), SendResult(False, 500, error="x")]
    connector.result = [offer("alpha", f"jeu{index:02d}") for index in range(25)]
    scan(client, at(60))
    first = sender.embeds()
    assert [len(titles) for titles in first] == [10, 10]
    rows = stored()
    assert sum(row.status == "sent" for row in rows) == 10
    failed = [row for row in rows if row.attempts == 1 and row.status == "pending"]
    assert len(failed) == 10
    assert {row.error for row in failed} == {"Erreur du serveur Discord (500)"}
    set_clock(at(60 + 3600))
    run(client, app.state.notifier.deliver)
    titles = [title for batch in sender.embeds()[2:] for title in batch]
    assert len(titles) == 15 and not set(titles) & set(first[0])
    assert {row.status for row in stored()} == {"sent"}


def test_partial_summary_resumes(client, connector, sender):
    connector.result = [offer("alpha", f"jeu{index:02d}") for index in range(12)]
    scan(client, T0)
    channel = create(client)
    sender.results = [SendResult(True, 204), SendResult(False, None, error="x")]
    client.post(f"{CHANNELS}/{channel['id']}/send-current", json={})
    (row,) = stored()
    assert row.status == "pending" and row.content["sent_parts"] == 1
    assert row.error == "Erreur réseau"
    set_clock(at(3600))
    run(client, app.state.notifier.deliver)
    assert [len(titles) for titles in sender.embeds()] == [10, 2, 2]
    assert stored()[0].status == "sent"


def test_rate_limit_429(client, sender):
    channel = create(client)
    path = f"{CHANNELS}/{channel['id']}/test"
    sender.results = [SendResult(False, 429, retry_after=120.0, error="x")]
    client.post(path, json={})
    (row,) = stored()
    assert row.status == "pending" and row.attempts == 1
    assert row.next_attempt_at == T0 + timedelta(seconds=120)
    assert row.error == "Limite de débit Discord (429)"
    # Le canal reste bloqué : rien avant le délai indiqué par Discord.
    set_clock(at(100))
    assert run(client, app.state.notifier.deliver) == 0
    set_clock(at(121))
    assert run(client, app.state.notifier.deliver) == 1
    assert len(sender.calls) == 2 and stored()[0].status == "sent"


def test_rate_limit_wait_postpones_channel(client, sender):
    channel = create(client)
    with app.state.db.begin() as conn:
        outbox.queue_test(conn, channel["id"], T0)
        outbox.queue_test(conn, channel["id"], T0)
    sender.results = [SendResult(True, 204, rate_limit_wait=30.0)]
    assert run(client, app.state.notifier.deliver) == 1
    first, second = stored()
    assert first.status == "sent"
    assert (second.status, second.attempts) == ("pending", 0)
    assert second.next_attempt_at == T0 + timedelta(seconds=30)


def test_permanent_failure(client, sender):
    channel = create(client)
    sender.results = [SendResult(False, 404, permanent=True, error="x")]
    client.post(f"{CHANNELS}/{channel['id']}/test", json={})
    (row,) = stored()
    assert row.status == "failed"
    assert row.error == "Discord a refusé le webhook (404)"
    item = history(client)["items"][0]
    assert item["status"] == "failed" and item["attempts"] == 1


def test_five_server_errors(client, sender):
    channel = create(client)
    sender.results = [SendResult(False, 500, error="x") for _ in range(6)]
    client.post(f"{CHANNELS}/{channel['id']}/test", json={})
    now = T0
    for _ in range(4):
        now = stored()[0].next_attempt_at
        set_clock(now)
        run(client, app.state.notifier.deliver)
    (row,) = stored()
    assert (row.status, row.attempts) == ("failed", 5)
    assert len(sender.calls) == 5
    set_clock(now + timedelta(days=1))
    run(client, app.state.notifier.deliver)
    assert len(sender.calls) == 5


def test_unreadable_webhook(client, sender):
    channel = create(client)
    other = SecretBox.from_env().encrypt(webhook()[0], purpose=PURPOSE, ident="999")
    with app.state.db.begin() as conn:
        conn.execute(update(notification_channels).values(webhook_encrypted=other))
    client.post(f"{CHANNELS}/{channel['id']}/test", json={})
    (row,) = stored()
    assert (row.status, row.error) == ("failed", "Webhook illisible")
    assert sender.calls == []


def test_settings(client):
    expected = {
        "weekly_summary_day": 0,
        "weekly_summary_hour": 9,
        "timezone": "UTC",
        "encryption_available": True,
    }
    assert client.get(SETTINGS).json() == expected
    result = client.put(
        SETTINGS, json={"weekly_summary_day": 4, "weekly_summary_hour": 18}
    )
    assert result.status_code == 200
    expected |= {"weekly_summary_day": 4, "weekly_summary_hour": 18}
    assert result.json() == expected
    assert client.get(SETTINGS).json() == expected
    for body in (
        {"weekly_summary_day": 7},
        {"weekly_summary_hour": 24},
        {"weekly_summary_hour": -1},
        {"weekly_summary_day": "3"},
        {"weekly_summary_day": True},
        {"timezone": "UTC"},
    ):
        result = client.put(SETTINGS, json=body)
        assert result.status_code == 422, body
    assert client.get(SETTINGS).json() == expected


def test_history_pagination(client):
    channel = create(client)
    other = create(client)
    with app.state.db.begin() as conn:
        for index in range(30):
            target = other if index % 3 == 0 else channel
            outbox.queue_test(conn, target["id"], at(index))
    body = history(client, page=2, page_size=20)
    assert body["total"] == 30 and body["page"] == 2 and body["page_size"] == 20
    assert len(body["items"]) == 10
    item = body["items"][0]
    assert set(item) == {
        "id",
        "channel_id",
        "channel_name",
        "type",
        "offer_id",
        "offer_title",
        "status",
        "attempts",
        "created_at",
        "sent_at",
        "next_attempt_at",
        "error",
    }
    assert item["channel_name"] == "Mon serveur"
    assert history(client, channel_id=other["id"])["total"] == 10
    for params in ({"page_size": 101}, {"page": 0}, {"channel_id": 0}):
        assert client.get(HISTORY, params=params).status_code == 422


def test_system_info(client):
    info = client.get("/api/v1/system/info").json()
    assert info["encryption_available"] is True
    assert info["master_key_configured"] is True


# --- Worker hors application -------------------------------------------------


def standalone(tmp_path, sender, name="db"):
    state = SimpleNamespace(
        db=database(tmp_path / name),
        clock=lambda: T0,
        settings=SimpleNamespace(timezone=UTC, notify_interval_seconds=0),
        discord_sender=sender,
    )
    return Notifier(state)


def add_channel(notifier, url):
    with notifier.state.db.begin() as conn:
        channel_id = conn.execute(
            insert(notification_channels).values(
                name="Canal", webhook_encrypted="", created_at=T0
            )
        ).inserted_primary_key[0]
        token = SecretBox.from_env().encrypt(
            url, purpose=PURPOSE, ident=str(channel_id)
        )
        conn.execute(
            update(notification_channels)
            .where(notification_channels.c.id == channel_id)
            .values(webhook_encrypted=token)
        )
    return channel_id


def test_concurrent_deliveries_send_once(tmp_path):
    sender = FakeSender(delay=0.02)
    first = standalone(tmp_path, sender)
    # Second consommateur sur la même base (verrou distinct) : seule la
    # réservation en base empêche alors le double envoi.
    second = Notifier(SimpleNamespace(**vars(first.state)))
    channel_id = add_channel(first, webhook()[0])
    with first.state.db.begin() as conn:
        for _ in range(6):
            outbox.queue_test(conn, channel_id, T0)

    async def both():
        return await asyncio.gather(first.deliver(), first.deliver(), second.deliver())

    try:
        assert sum(asyncio.run(both())) == 6
        assert len(sender.calls) == 6
        with first.state.db.connect() as conn:
            statuses = list(conn.scalars(select(notifications.c.status)))
        assert statuses == ["sent"] * 6
    finally:
        first.state.db.dispose()


def test_orphan_sending_recovered(tmp_path):
    sender = FakeSender()
    notifier = standalone(tmp_path, sender)
    channel_id = add_channel(notifier, webhook()[0])
    with notifier.state.db.begin() as conn:
        outbox.queue_test(conn, channel_id, T0)
        assert len(outbox.reserve(conn, T0)) == 1  # puis arrêt brutal

    async def restart():
        assert await notifier.deliver() == 0  # toujours réservée
        await notifier.startup()
        sent = await notifier.deliver()
        await notifier.shutdown()
        return sent

    try:
        assert asyncio.run(restart()) == 1
        assert len(sender.calls) == 1
    finally:
        notifier.state.db.dispose()


def test_notify_interval_setting():
    assert notify_interval("60") == 60
    assert notify_interval(" 0 ") == 0
    assert notify_interval("3600") == 3600
    for raw in ("", "abc", "-1", "1", "4", "3601", "1.5"):
        with pytest.raises(ValueError, match="ZEROLOOT_NOTIFY_INTERVAL_SECONDS"):
            notify_interval(raw)


def test_invalid_interval_fails_startup(monkeypatch):
    monkeypatch.setenv("ZEROLOOT_NOTIFY_INTERVAL_SECONDS", "souvent")
    with (
        pytest.raises(ValueError, match="ZEROLOOT_NOTIFY_INTERVAL_SECONDS"),
        TestClient(app),
    ):
        pass


def test_timezone_fallback(caplog):
    assert timezone("UTC") == (UTC, "UTC")
    with caplog.at_level(logging.WARNING, logger="zeroloot.config"):
        assert timezone("Nulle/Part") == (UTC, "UTC")
    assert "repli sur UTC" in caplog.text
    _, name = timezone("")
    assert name in ("Europe/Paris", "UTC")  # tzdata absent sous Windows
