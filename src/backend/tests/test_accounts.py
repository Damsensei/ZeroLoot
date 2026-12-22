"""Comptes Steam et possession, hors ligne (faux client Steam injecté).

Clés Web API et SteamID générés à l'exécution : aucune valeur réelle.
"""

import logging
import secrets
import threading

import pytest
import test_migrations
import test_notifications as support
from alembic import command
from sqlalchemy import inspect, select, text, update
from sqlalchemy.exc import IntegrityError

from zeroloot import main, outbox, ownership
from zeroloot.db import database
from zeroloot.main import app
from zeroloot.steam_api import OwnedGamesResult
from zeroloot.tables import account_ownership, notifications, platform_accounts

config = support.config
sender = support.sender
client = support.client
at = support.at
scan = support.scan

ACCOUNTS = "/api/v1/accounts"
SETTINGS = ACCOUNTS + "/settings"
OFFERS = "/api/v1/offers"
UNAVAILABLE = (
    "Chiffrement indisponible : configurez ZEROLOOT_MASTER_KEY_FILE "
    "pour enregistrer un compte"
)
ACCOUNT_KEYS = {
    "id",
    "platform",
    "label",
    "steam_id",
    "key_hint",
    "enabled",
    "state",
    "message",
    "last_checked_at",
    "created_at",
}


def steam_id() -> str:
    return "7656119" + f"{secrets.randbelow(10**10):010d}"


def api_key() -> str:
    return secrets.token_hex(16).upper()


def appid() -> str:
    return str(10_000 + secrets.randbelow(10**6))


def ok(*appids) -> OwnedGamesResult:
    return OwnedGamesResult(
        "ok", frozenset(int(a) for a in appids), "Bibliothèque Steam consultée"
    )


class FakeSteam:
    """Faux client Steam : résultat par SteamID, appels enregistrés."""

    def __init__(self):
        self.results: dict[str, OwnedGamesResult] = {}
        self.calls: list[tuple[str, str]] = []
        self.lock = threading.Lock()

    def get_owned_games(self, key, steam):
        with self.lock:
            self.calls.append((key, steam))
        return self.results.get(steam, ok())


@pytest.fixture
def connector(monkeypatch):
    fake = support.Fake("steam")
    monkeypatch.setattr(main, "all_connectors", lambda: [fake])
    return fake


@pytest.fixture
def steam(client):
    fake = FakeSteam()
    app.state.steam_client = fake
    return fake


def create(client, **extra):
    body = {"label": "Principal", "steam_id": steam_id(), "api_key": api_key()}
    body.update(extra)
    result = client.post(ACCOUNTS, json=body)
    assert result.status_code == 201, result.text
    return result.json(), body


def check(client, account_id):
    result = client.post(f"{ACCOUNTS}/{account_id}/check", json={})
    assert result.status_code == 202
    assert result.json() == {"status": "queued"}


def offers_by_id(client):
    items = client.get(OFFERS, params={"status": "all"}).json()["items"]
    return {item["external_id"]: item for item in items}


def statuses(client, account_id):
    result = {}
    for external_id, item in offers_by_id(client).items():
        for entry in item["account_ownership"]:
            if entry["account_id"] == account_id:
                result[external_id] = entry["status"]
    return result


def account_row(account_id):
    with app.state.db.connect() as conn:
        return conn.execute(
            select(platform_accounts).where(platform_accounts.c.id == account_id)
        ).one()


# --- Migration ---------------------------------------------------------------


def test_migration(tmp_path):
    engine = database(tmp_path)
    try:
        assert test_migrations.version(engine) == "0005"
        tables = set(inspect(engine).get_table_names())
        assert {"platform_accounts", "ownership"} <= tables
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO platforms (slug, name) VALUES ('s', 'S')"))
            conn.execute(
                text("""
                    INSERT INTO offers (platform_id, title, url, external_id,
                        first_seen_at, last_seen_at)
                    VALUES (1, 'Jeu', 'https://example.invalid/x', '10',
                        '2026-12-01 10:00:00', '2026-12-02 10:00:00')
                """)
            )
            conn.execute(
                text(
                    "INSERT INTO platform_accounts (label, public_id, secret) "
                    "VALUES ('a', 'x', 'v1.x')"
                )
            )
            row = conn.execute(
                text("SELECT platform, enabled, state FROM platform_accounts")
            ).one()
            assert tuple(row) == ("steam", 1, "unknown")
            add = text(
                "INSERT INTO ownership (account_id, offer_id, external_id, "
                "checked_at) VALUES (1, 1, '10', CURRENT_TIMESTAMP)"
            )
            conn.execute(add)
            with pytest.raises(IntegrityError):
                conn.execute(add)
        with engine.begin() as conn:
            # Suppression du compte : statuts supprimés en cascade.
            conn.execute(text("DELETE FROM platform_accounts"))
            assert conn.scalar(text("SELECT count(*) FROM ownership")) == 0
            conn.execute(
                text(
                    "INSERT INTO settings (key, value, updated_at) "
                    "VALUES ('ownership', '{}', CURRENT_TIMESTAMP)"
                )
            )

        test_migrations.migrate(engine, command.downgrade, "0003")
        assert test_migrations.version(engine) == "0003"
        tables = set(inspect(engine).get_table_names())
        assert not {"platform_accounts", "ownership"} & tables
        with engine.connect() as conn:
            assert conn.scalar(text("SELECT count(*) FROM settings")) == 0

        test_migrations.migrate(engine, command.upgrade, "head")
        assert test_migrations.version(engine) == "0005"
    finally:
        engine.dispose()


# --- API ---------------------------------------------------------------------


def test_crud_never_exposes_key(client, steam, caplog):
    caplog.set_level(logging.DEBUG)
    key, sid = api_key(), steam_id()
    responses = []
    result = client.post(
        ACCOUNTS,
        json={
            "platform": "steam",
            "label": " Principal ",
            "steam_id": f"https://steamcommunity.com/profiles/{sid}/",
            "api_key": key,
        },
    )
    responses.append(result)
    assert result.status_code == 201
    account = result.json()
    assert set(account) == ACCOUNT_KEYS
    assert account["label"] == "Principal" and account["steam_id"] == "••••" + sid[-4:]
    assert account["key_hint"] == "••••" + key[-4:]
    assert (account["enabled"], account["state"], account["message"]) == (
        True,
        "unknown",
        None,
    )
    assert account["last_checked_at"] is None

    row = account_row(account["id"])
    assert row.secret.startswith("v1.") and key not in row.secret
    assert key.lower() not in row.secret.lower()

    path = f"{ACCOUNTS}/{account['id']}"
    responses.append(client.get(ACCOUNTS))
    assert responses[-1].json() == [account]
    result = client.patch(path, json={"label": "Salon", "enabled": False})
    responses.append(result)
    assert result.json()["label"] == "Salon" and result.json()["enabled"] is False
    assert account_row(account["id"]).secret == row.secret

    other = api_key()
    result = client.patch(path, json={"api_key": other})
    responses.append(result)
    assert result.status_code == 200
    assert result.json()["key_hint"] == "••••" + other[-4:]
    new_secret = account_row(account["id"]).secret
    assert new_secret != row.secret and other not in new_secret
    assert ownership.decrypt_secret(account_row(account["id"])) == other

    assert client.patch(path, json={"enabled": True}).status_code == 200
    check(client, account["id"])
    assert steam.calls == [(other, sid)]
    responses.append(client.get(ACCOUNTS))
    responses.append(client.get(OFFERS))

    assert client.request("DELETE", path, json={}).status_code == 204
    assert client.request("DELETE", path, json={}).status_code == 404
    assert client.patch(path, json={"label": "x"}).status_code == 404
    assert client.get(ACCOUNTS).json() == []

    for response in responses:
        for secret in (key, other, key.lower(), other.lower(), sid):
            assert secret not in response.text
    for secret in (key, other, sid):
        assert secret not in caplog.text


def test_validation_without_echo(client):
    key, sid = api_key(), steam_id()
    cases = [
        {"label": "a", "steam_id": sid[:-1], "api_key": key},
        {
            "label": "a",
            "steam_id": "https://steamcommunity.com/id/pseudo",
            "api_key": key,
        },
        {
            "label": "a",
            "steam_id": f"http://steamcommunity.com/profiles/{sid}",
            "api_key": key,
        },
        {"label": "a", "steam_id": sid, "api_key": key[:-1]},
        {"label": "a", "steam_id": sid, "api_key": key[:-1] + "Z"},
        {"label": f"Ma clé {key}", "steam_id": sid, "api_key": key},
        {"label": f"Mon profil {sid}", "steam_id": sid, "api_key": key},
        {"label": "", "steam_id": sid, "api_key": key},
        {"label": "a" * 101, "steam_id": sid, "api_key": key},
        {"label": "a", "steam_id": sid, "api_key": key, "platform": "epic"},
        {"label": "a", "steam_id": sid, "api_key": key, "secret": "x"},
        {"label": "a", "steam_id": sid},
    ]
    for body in cases:
        result = client.post(ACCOUNTS, json=body)
        assert result.status_code == 422, body
        assert set(result.json()) == {"detail"}
        assert isinstance(result.json()["detail"], str)
        assert key not in result.text and sid not in result.text
        assert key[:-1] not in result.text and sid[:-1] not in result.text
    assert client.get(ACCOUNTS).json() == []

    account, _ = create(client)
    path = f"{ACCOUNTS}/{account['id']}"
    for body in ({"api_key": "x" + key}, {"steam_id": "123"}, {"enabled": "yes"}):
        result = client.patch(path, json=body)
        assert result.status_code == 422 and key not in result.text
    assert client.patch(f"{ACCOUNTS}/{2**63}", json={}).status_code == 422
    assert client.patch(f"{ACCOUNTS}/999", json={}).status_code == 404


def test_requires_session_and_json(client):
    account, _ = create(client)
    path = f"{ACCOUNTS}/{account['id']}"
    result = client.post(path + "/check", content=b"{}")
    assert result.status_code == 415
    client.post("/api/v1/auth/logout", json={})
    for method, target in (
        ("GET", ACCOUNTS),
        ("POST", ACCOUNTS),
        ("PATCH", path),
        ("DELETE", path),
        ("POST", path + "/check"),
        ("GET", SETTINGS),
        ("PUT", SETTINGS),
    ):
        assert client.request(method, target, json={}).status_code == 401


def test_without_master_key(client, steam, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    account, body = create(client)
    path = f"{ACCOUNTS}/{account['id']}"
    monkeypatch.delenv("ZEROLOOT_MASTER_KEY_FILE")
    result = client.post(
        ACCOUNTS, json={"label": "b", "steam_id": steam_id(), "api_key": api_key()}
    )
    assert result.status_code == 503
    assert result.json() == {"detail": UNAVAILABLE}
    result = client.patch(path, json={"api_key": api_key()})
    assert result.status_code == 503 and result.json() == {"detail": UNAVAILABLE}
    with app.state.db.connect() as conn:
        ids = list(conn.scalars(select(platform_accounts.c.id)))
    assert ids == [account["id"]]  # aucune ligne créée
    # Liste et modifications sans clé restent possibles ; clé illisible masquée.
    (listed,) = client.get(ACCOUNTS).json()
    assert listed["key_hint"] == "••••"
    assert client.patch(path, json={"label": "Sans clé"}).status_code == 200
    check(client, account["id"])
    assert steam.calls == []
    row = account_row(account["id"])
    assert (row.state, row.message) == ("error", "Clé illisible : ressaisissez-la")
    assert body["api_key"] not in caplog.text


def test_settings(client):
    assert client.get(SETTINGS).json() == {"notify_skip_owned": True}
    result = client.put(SETTINGS, json={"notify_skip_owned": False})
    assert result.status_code == 200 and result.json() == {"notify_skip_owned": False}
    assert client.get(SETTINGS).json() == {"notify_skip_owned": False}
    for body in ({"notify_skip_owned": "non"}, {"autre": True}):
        assert client.put(SETTINGS, json=body).status_code == 422
    assert client.put(SETTINGS, json={}).json() == {"notify_skip_owned": False}
    # Les réglages de notifications existants ne sont pas touchés.
    notif = client.get("/api/v1/notifications/settings").json()
    assert notif["weekly_summary_day"] == 0 and "notify_skip_owned" not in notif


def test_check_404_409(client, steam):
    result = client.post(f"{ACCOUNTS}/999/check", json={})
    assert result.status_code == 404
    account, _ = create(client, enabled=False)
    result = client.post(f"{ACCOUNTS}/{account['id']}/check", json={})
    assert result.status_code == 409
    assert steam.calls == []


# --- Règles de possession ----------------------------------------------------


def test_ownership_rules(client, connector, steam, caplog):
    caplog.set_level(logging.DEBUG)
    owned, missing, dlc_in, dlc_out = (appid() for _ in range(4))
    connector.result = [
        support.offer("steam", owned),
        support.offer("steam", missing),
        support.offer("steam", dlc_in, kind="dlc"),
        support.offer("steam", dlc_out, kind="dlc"),
        support.offer("steam", "pas-un-appid"),
    ]
    scan(client, at(0))
    account, body = create(client)
    sid = body["steam_id"]
    steam.results[sid] = ok(owned, dlc_in)
    check(client, account["id"])
    assert statuses(client, account["id"]) == {
        owned: "owned",
        missing: "not_owned",
        dlc_in: "owned",
        dlc_out: "unknown",  # GetOwnedGames ne liste pas les DLC
        "pas-un-appid": "unknown",
    }
    (listed,) = client.get(ACCOUNTS).json()
    assert listed["state"] == "ok"
    assert listed["message"] == "Bibliothèque Steam consultée"
    assert listed["last_checked_at"] is not None

    # Offre : champ account_ownership ajouté, champ ownership inchangé.
    item = offers_by_id(client)[owned]
    assert item["ownership"] == "permanent"
    (entry,) = item["account_ownership"]
    assert set(entry) == {"account_id", "account_label", "status", "checked_at"}
    assert entry["account_label"] == "Principal" and entry["status"] == "owned"

    # Clé refusée : compte en erreur, statuts précédents conservés.
    steam.results[sid] = OwnedGamesResult(
        "invalid_key", frozenset(), "Clé Web API refusée par Steam"
    )
    check(client, account["id"])
    row = account_row(account["id"])
    assert (row.state, row.message) == ("error", "Clé Web API refusée par Steam")
    assert statuses(client, account["id"])[owned] == "owned"
    assert statuses(client, account["id"])[missing] == "not_owned"

    # Steam injoignable : idem.
    steam.results[sid] = OwnedGamesResult("error", frozenset(), "Steam injoignable")
    check(client, account["id"])
    assert account_row(account["id"]).state == "error"
    assert statuses(client, account["id"])[missing] == "not_owned"

    # Bibliothèque privée : jamais not_owned, tout devient inconnu.
    steam.results[sid] = OwnedGamesResult(
        "private", frozenset(), "Bibliothèque privée ou vide : possession inconnue"
    )
    check(client, account["id"])
    assert account_row(account["id"]).state == "unknown"
    assert set(statuses(client, account["id"]).values()) == {"unknown"}

    # Secret corrompu : clé illisible, statuts conservés.
    steam.results[sid] = ok(owned)
    check(client, account["id"])
    corrupt = "v1." + secrets.token_urlsafe(12)  # jeton illisible généré
    with app.state.db.begin() as conn:
        conn.execute(
            update(platform_accounts)
            .where(platform_accounts.c.id == account["id"])
            .values(secret=corrupt)
        )
    calls = len(steam.calls)
    check(client, account["id"])
    assert len(steam.calls) == calls
    row = account_row(account["id"])
    assert (row.state, row.message) == ("error", "Clé illisible : ressaisissez-la")
    assert statuses(client, account["id"])[owned] == "owned"

    assert body["api_key"] not in caplog.text and sid not in caplog.text


def test_expired_offers_and_steam_id_change(client, connector, steam):
    live, gone = appid(), appid()
    connector.result = [
        support.offer("steam", live),
        support.offer("steam", gone, ends_in_days=-1),
    ]
    scan(client, at(0))
    account, body = create(client)
    steam.results[body["steam_id"]] = ok(live, gone)
    check(client, account["id"])
    # Seules les offres actives ou à venir sont vérifiées.
    assert statuses(client, account["id"]) == {live: "owned"}

    path = f"{ACCOUNTS}/{account['id']}"
    result = client.patch(path, json={"steam_id": steam_id()})
    assert result.json()["state"] == "unknown"
    assert result.json()["last_checked_at"] is None
    assert statuses(client, account["id"]) == {}


def test_disabled_accounts_skipped(client, connector, steam):
    game = appid()
    connector.result = [support.offer("steam", game)]
    scan(client, at(0))
    active, _ = create(client)
    disabled, _ = create(client, enabled=False)
    count = client.portal.call(ownership.check_accounts, app.state)
    assert count == 1
    assert len(steam.calls) == 1
    assert statuses(client, disabled["id"]) == {}
    assert statuses(client, active["id"]) == {game: "not_owned"}


def test_disable_during_check(client, connector, steam):
    game = appid()
    connector.result = [support.offer("steam", game)]
    scan(client, at(0))
    first, body = create(client)
    create(client)
    steam.results[body["steam_id"]] = ok(game)
    check(client, first["id"])
    assert statuses(client, first["id"]) == {game: "owned"}

    def disable(key, sid):
        with app.state.db.begin() as conn:
            conn.execute(update(platform_accounts).values(enabled=False))
        return ok()

    steam.get_owned_games = disable
    assert client.portal.call(ownership.check_accounts, app.state) == 1
    assert statuses(client, first["id"]) == {}
    with app.state.db.connect() as conn:
        assert conn.execute(select(account_ownership.c.status)).scalars().all() == [
            "owned"
        ]


def test_untrusted_result(client, steam, caplog):
    account, body = create(client)
    sid = body["steam_id"]
    steam.results[sid] = OwnedGamesResult(sid, frozenset(), body["api_key"])
    caplog.set_level(logging.INFO)
    check(client, account["id"])
    assert account_row(account["id"]).message == "Steam injoignable"
    assert sid not in caplog.text
    assert body["api_key"] not in client.get(ACCOUNTS).text


def test_invalid_appid_and_private_library():
    assert ownership.classify(ok(), "9" * 5000, "game") == "unknown"
    private = OwnedGamesResult("private", frozenset({1}), "")
    assert ownership.classify(private, "1", "game") == "unknown"


def test_delete_cascades(client, connector, steam):
    connector.result = [support.offer("steam", appid())]
    scan(client, at(0))
    account, _ = create(client)
    check(client, account["id"])
    with app.state.db.connect() as conn:
        assert conn.scalar(select(account_ownership.c.id)) is not None
    client.request("DELETE", f"{ACCOUNTS}/{account['id']}", json={})
    with app.state.db.connect() as conn:
        assert conn.scalar(select(account_ownership.c.id)) is None
    assert all(
        item["account_ownership"] == [] for item in offers_by_id(client).values()
    )


# --- Planificateur et notifications ------------------------------------------


def new_offer_ids():
    with app.state.db.connect() as conn:
        rows = conn.execute(
            select(notifications.c.offer_id).where(notifications.c.type == "new_offer")
        )
        return {row.offer_id for row in rows}


def offer_id(client, external_id):
    return offers_by_id(client)[external_id]["id"]


def test_scan_checks_before_notifying(client, connector, steam):
    owned, missing = appid(), appid()
    account, body = create(client)
    steam.results[body["steam_id"]] = ok(owned)
    support.create(client)  # canal créé à T0 (anti-inondation)
    connector.result = [support.offer("steam", owned), support.offer("steam", missing)]
    scan(client, at(60))
    # La vérification a eu lieu pendant le scan, avant les annonces.
    assert statuses(client, account["id"]) == {owned: "owned", missing: "not_owned"}
    assert new_offer_ids() == {offer_id(client, missing)}


def test_one_unknown_account_notifies(client, connector, steam):
    game = appid()
    first, body1 = create(client)
    second, body2 = create(client)
    steam.results[body1["steam_id"]] = ok(game)
    steam.results[body2["steam_id"]] = OwnedGamesResult(
        "private", frozenset(), "Bibliothèque privée ou vide : possession inconnue"
    )
    support.create(client)
    connector.result = [support.offer("steam", game)]
    scan(client, at(60))
    assert statuses(client, first["id"]) == {game: "owned"}
    assert statuses(client, second["id"]) == {game: "unknown"}
    assert new_offer_ids() == {offer_id(client, game)}


def test_all_accounts_own_no_notification(client, connector, steam):
    game = appid()
    _, body1 = create(client)
    _, body2 = create(client)
    steam.results[body1["steam_id"]] = ok(game)
    steam.results[body2["steam_id"]] = ok(game)
    support.create(client)
    connector.result = [support.offer("steam", game)]
    scan(client, at(60))
    assert new_offer_ids() == set()
    # Réglage désactivé : l'offre est annoncée.
    client.put(SETTINGS, json={"notify_skip_owned": False})
    scan(client, at(120))
    assert new_offer_ids() == {offer_id(client, game)}


def test_setting_disabled_notifies(client, connector, steam):
    game = appid()
    _, body = create(client)
    steam.results[body["steam_id"]] = ok(game)
    client.put(SETTINGS, json={"notify_skip_owned": False})
    support.create(client)
    connector.result = [support.offer("steam", game)]
    scan(client, at(60))
    assert new_offer_ids() == {offer_id(client, game)}


def test_no_account_notifies_and_display_unchanged(client, connector, steam):
    game = appid()
    support.create(client)
    connector.result = [support.offer("steam", game)]
    scan(client, at(60))
    assert new_offer_ids() == {offer_id(client, game)}
    assert steam.calls == []


def test_reminders_skip_owned(client, connector, steam):
    owned, missing = appid(), appid()
    _, body = create(client)
    steam.results[body["steam_id"]] = ok(owned)
    connector.result = [
        support.offer("steam", owned, ends_in_days=2),
        support.offer("steam", missing, ends_in_days=2),
    ]
    scan(client, at(0))
    support.create(client)
    with app.state.db.begin() as conn:
        outbox.queue_reminders(conn, at(3600))
        rows = conn.execute(
            select(notifications.c.offer_id, notifications.c.type)
        ).all()
        # Envoi manuel inchangé : l'offre possédée reste dans le récapitulatif.
        channel_id = conn.scalar(select(notifications.c.channel_id))
        _, count = outbox.queue_current_offers(conn, channel_id, at(3600))
    assert {row.offer_id for row in rows} == {offer_id(client, missing)}
    assert {row.type for row in rows} == {"reminder_3d"}
    assert count == 2
    # Affichage inchangé : les deux offres restent listées.
    assert offers_by_id(client).keys() >= {owned, missing}


def test_failing_steam_client_never_blocks_discovery(client, connector, steam, caplog):
    caplog.set_level(logging.DEBUG)
    game = appid()
    account, body = create(client)

    def boom(key, sid):
        raise RuntimeError(f"fuite {key} {sid}")

    steam.get_owned_games = boom
    support.create(client)
    connector.result = [support.offer("steam", game)]
    scan(client, at(60))
    assert offers_by_id(client).keys() == {game}
    assert new_offer_ids() == {offer_id(client, game)}
    row = account_row(account["id"])
    assert (row.state, row.message) == ("error", "Steam injoignable")
    assert body["api_key"] not in caplog.text and body["steam_id"] not in caplog.text
    assert "RuntimeError" in caplog.text


def test_check_lock_serializes(client, connector, steam):
    connector.result = [support.offer("steam", appid())]
    scan(client, at(0))
    create(client)
    create(client)
    active = []
    peak = []

    def slow(key, sid):
        active.append(1)
        peak.append(len(active))
        threading.Event().wait(0.02)
        active.pop()
        return ok()

    steam.get_owned_games = slow

    async def twice():
        import asyncio

        await asyncio.gather(
            ownership.check_accounts(app.state), ownership.check_accounts(app.state)
        )

    client.portal.call(twice)
    assert len(peak) == 4 and max(peak) == 1
