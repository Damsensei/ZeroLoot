"""Marquage manuel des offres (D011), hors ligne : aucun compte, aucun réseau."""

import test_migrations
import test_notifications as support
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import delete, inspect, select, text

from zeroloot import outbox
from zeroloot.db import database
from zeroloot.main import app
from zeroloot.tables import notifications

config = support.config
connector = support.connector
sender = support.sender
client = support.client
at = support.at
scan = support.scan

OFFERS = "/api/v1/offers"


def by_external(client):
    items = client.get(OFFERS, params={"status": "all"}).json()["items"]
    return {item["external_id"]: item for item in items}


def mark(client, offer_id, value):
    return client.put(f"{OFFERS}/{offer_id}/mark", json={"mark": value})


def seed(client, connector, **extra):
    connector.result = [
        support.offer("alpha", "a", **extra),
        support.offer("alpha", "b", **extra),
    ]
    scan(client, at(0))
    return by_external(client)


def test_mark_lifecycle(client, connector):
    offers = seed(client, connector)
    assert offers["a"]["mark"] is None and offers["b"]["mark"] is None
    target = offers["a"]["id"]

    result = mark(client, target, "owned")
    assert result.status_code == 200
    assert result.json() == {"id": target, "mark": "owned"}
    assert by_external(client)["a"]["mark"] == "owned"

    assert mark(client, target, "ignored").json()["mark"] == "ignored"
    assert by_external(client)["a"]["mark"] == "ignored"
    assert by_external(client)["b"]["mark"] is None

    assert mark(client, target, None).json() == {"id": target, "mark": None}
    assert by_external(client)["a"]["mark"] is None
    # Retirer un marquage absent : sans effet.
    assert mark(client, target, None).status_code == 200


def test_mark_survives_rescan(client, connector):
    offers = seed(client, connector)
    mark(client, offers["a"]["id"], "owned")
    scan(client, at(3600))
    assert by_external(client)["a"]["mark"] == "owned"


def test_mark_validation(client, connector):
    offers = seed(client, connector)
    target = offers["a"]["id"]
    path = f"{OFFERS}/{target}/mark"
    for body in ({"mark": "possede"}, {"mark": 1}, {}, {"mark": "owned", "x": 1}):
        assert client.put(path, json=body).status_code == 422, body
    assert mark(client, 999_999, "owned").status_code == 404
    result = client.request(
        "PUT", path, content='{"mark": "owned"}', headers={"Content-Type": "text/plain"}
    )
    assert result.status_code == 415
    assert by_external(client)["a"]["mark"] is None


def test_mark_requires_session(connector):
    with TestClient(app) as anonymous:
        assert (
            anonymous.put(f"{OFFERS}/1/mark", json={"mark": "owned"}).status_code == 401
        )


def test_marked_offers_not_announced(client, connector):
    # Canal antérieur aux offres : sinon l'anti-inondation les écarterait déjà.
    support.set_clock(at(-60))
    support.create(client)
    offers = seed(client, connector)
    owned, ignored = offers["a"]["id"], offers["b"]["id"]
    connector.result.append(support.offer("alpha", "c"))
    scan(client, at(60))
    fresh = by_external(client)["c"]["id"]
    mark(client, owned, "owned")
    mark(client, ignored, "ignored")
    with app.state.db.begin() as conn:
        conn.execute(delete(notifications))
        outbox.queue_new_offers(conn, at(120))
        queued = {
            row.offer_id for row in conn.execute(select(notifications.c.offer_id))
        }
    assert queued == {fresh}


def test_marked_offers_not_reminded(client, connector):
    offers = seed(client, connector, ends_in_days=2)
    support.create(client)
    mark(client, offers["a"]["id"], "ignored")
    with app.state.db.begin() as conn:
        outbox.queue_reminders(conn, at(3600))
        rows = conn.execute(select(notifications.c.offer_id)).all()
    assert {row.offer_id for row in rows} == {offers["b"]["id"]}


def test_marks_skip_even_without_skip_owned_setting(client, connector):
    offers = seed(client, connector, ends_in_days=2)
    support.create(client)
    client.put("/api/v1/accounts/settings", json={"notify_skip_owned": False})
    mark(client, offers["a"]["id"], "owned")
    with app.state.db.begin() as conn:
        outbox.queue_reminders(conn, at(3600))
        rows = conn.execute(select(notifications.c.offer_id)).all()
    assert {row.offer_id for row in rows} == {offers["b"]["id"]}


def test_migration(tmp_path):
    engine = database(tmp_path)
    try:
        assert "offer_marks" in inspect(engine).get_table_names()
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO platforms (slug, name) VALUES ('p', 'P')"))
            conn.execute(
                text("""
                    INSERT INTO offers (platform_id, title, url, external_id,
                        first_seen_at, last_seen_at)
                    VALUES (1, 'Jeu', 'https://example.invalid/x', 'x',
                        '2026-12-01 10:00:00', '2026-12-02 10:00:00')
                """)
            )
            conn.execute(
                text(
                    "INSERT INTO offer_marks (offer_id, mark, marked_at) "
                    "VALUES (1, 'owned', CURRENT_TIMESTAMP)"
                )
            )
        with engine.begin() as conn:
            # Valeur hors liste refusée par la contrainte.
            try:
                conn.execute(text("UPDATE offer_marks SET mark = 'autre'"))
            except Exception as exc:  # noqa: BLE001
                assert "CHECK" in str(exc).upper()
            else:
                raise AssertionError("contrainte CHECK absente")
        with engine.begin() as conn:
            # Offre supprimée : marquage supprimé en cascade.
            conn.execute(text("DELETE FROM offers"))
            assert conn.scalar(text("SELECT count(*) FROM offer_marks")) == 0

        test_migrations.migrate(engine, command.downgrade, "0004")
        assert "offer_marks" not in inspect(engine).get_table_names()
        test_migrations.migrate(engine, command.upgrade, "head")
        assert test_migrations.version(engine) == "0005"
    finally:
        engine.dispose()
