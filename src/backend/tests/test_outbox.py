"""Règles et file des notifications (fonctions pures, base SQLite migrée)."""

from datetime import UTC, datetime, timedelta, timezone

import pytest
from sqlalchemy import insert, select, update

from zeroloot import outbox
from zeroloot.db import database
from zeroloot.tables import (
    notification_channels,
    notifications,
    offers,
    platforms,
    scan_runs,
)

T0 = datetime(2026, 12, 14, 10, 0)  # lundi, UTC naïf
CET = timezone(timedelta(hours=1))  # fuseau fixe (pas de tzdata sous Windows)


def at(hours: float) -> datetime:
    return T0 + timedelta(hours=hours)


@pytest.fixture
def engine(tmp_path):
    engine = database(tmp_path)
    yield engine
    engine.dispose()


@pytest.fixture
def conn(engine):
    with engine.begin() as conn:
        yield conn


def add_platform(conn, slug="alpha"):
    return conn.execute(
        insert(platforms).values(slug=slug, name=slug.title(), enabled=True)
    ).inserted_primary_key[0]


def add_offer(conn, platform_id, ext, first_seen, ends_at=None, kind="game", last=None):
    return conn.execute(
        insert(offers).values(
            platform_id=platform_id,
            external_id=ext,
            title=ext.title(),
            kind=kind,
            ownership="permanent",
            url=f"https://example.invalid/{ext}",
            ends_at=ends_at,
            first_seen_at=first_seen,
            last_seen_at=last or first_seen,
        )
    ).inserted_primary_key[0]


def add_scan(conn, slug, started, status="ok"):
    conn.execute(
        insert(scan_runs).values(
            connector=slug,
            trigger="manual",
            started_at=started,
            status=status,
            offers_found=0,
        )
    )


def add_channel(conn, created_at=T0, **values):
    return conn.execute(
        insert(notification_channels).values(
            **{
                "name": "Canal",
                "webhook_encrypted": "v1.test",
                "created_at": created_at,
                **values,
            }
        )
    ).inserted_primary_key[0]


def rows(conn, **where):
    query = select(notifications).order_by(notifications.c.id)
    for key, value in where.items():
        query = query.where(notifications.c[key] == value)
    return list(conn.execute(query))


def test_anti_flood(conn):
    alpha = add_platform(conn)
    add_offer(conn, alpha, "old", at(-1))
    channel = add_channel(conn, T0)
    assert outbox.queue_new_offers(conn, T0) == 0
    new = add_offer(conn, alpha, "new", at(1))
    assert outbox.queue_new_offers(conn, at(1)) == 1
    assert outbox.queue_new_offers(conn, at(2)) == 0
    (row,) = rows(conn)
    assert (row.channel_id, row.offer_id, row.type) == (channel, new, "new_offer")
    assert row.content["title"] == "New" and row.status == "pending"


def test_filters(conn):
    alpha, beta = add_platform(conn), add_platform(conn, "beta")
    add_channel(conn, at(-5), platforms=["beta"])
    add_channel(conn, at(-5), kinds=["dlc"])
    add_offer(conn, alpha, "game-a", T0)
    dlc = add_offer(conn, alpha, "dlc-a", T0, kind="dlc")
    game_b = add_offer(conn, beta, "game-b", T0)
    assert outbox.queue_new_offers(conn, T0) == 2
    assert {(row.channel_id, row.offer_id) for row in rows(conn)} == {
        (1, game_b),
        (2, dlc),
    }


def test_disabled_channel_and_preferences(conn):
    alpha = add_platform(conn)
    add_channel(conn, at(-5), enabled=False)
    add_channel(conn, at(-5), notify_new_offer=False)
    add_offer(conn, alpha, "game", T0, ends_at=at(2))
    assert outbox.queue_new_offers(conn, T0) == 0
    assert outbox.queue_reminders(conn, T0) == 1  # canal 2 seulement
    assert rows(conn)[0].channel_id == 2


def test_disappeared_offer(conn):
    alpha = add_platform(conn)
    add_channel(conn, at(-5))
    gone = add_offer(conn, alpha, "gone", T0)
    dated = add_offer(conn, alpha, "dated", T0, ends_at=at(30))
    assert outbox.queue_new_offers(conn, T0) == 2
    # Dernier scan réussi postérieur : les deux offres n'y figuraient plus.
    add_scan(conn, "alpha", at(1))
    assert outbox.cancel_stale(conn, at(2)) == 2
    assert {row.error for row in rows(conn)} == {"Offre plus disponible"}
    assert {row.status for row in rows(conn)} == {"failed"}
    assert outbox.queue_new_offers(conn, at(2)) == 0
    assert outbox.queue_reminders(conn, at(10)) == 0
    assert {row.offer_id for row in rows(conn)} == {gone, dated}
    # Un scan en erreur ne fait pas disparaître une offre.
    other = add_offer(conn, alpha, "other", at(3), ends_at=at(30))
    add_scan(conn, "alpha", at(4), status="error")
    assert outbox.queue_new_offers(conn, at(4)) == 1
    assert rows(conn)[-1].offer_id == other


def test_reminder_windows(conn):
    alpha = add_platform(conn)
    add_channel(conn, at(-5))
    add_offer(conn, alpha, "game", at(-5), ends_at=at(80))
    assert outbox.queue_reminders(conn, T0) == 0  # 80 h restantes
    assert outbox.queue_reminders(conn, at(10)) == 1  # 70 h
    assert outbox.queue_reminders(conn, at(20)) == 0  # même fenêtre
    assert outbox.queue_reminders(conn, at(60)) == 1  # 20 h
    assert outbox.queue_reminders(conn, at(76)) == 1  # 4 h
    assert outbox.queue_reminders(conn, at(79)) == 0
    assert outbox.queue_reminders(conn, at(81)) == 0  # expirée
    assert [row.type for row in rows(conn)] == [
        "reminder_3d",
        "reminder_1d",
        "reminder_6h",
    ]


def test_reminder_boundaries():
    hours = timedelta(hours=1)
    assert outbox.reminder_type(72 * hours) == "reminder_3d"
    assert outbox.reminder_type(72 * hours + timedelta(seconds=1)) is None
    assert outbox.reminder_type(24 * hours) == "reminder_1d"
    assert outbox.reminder_type(6 * hours) == "reminder_6h"
    assert outbox.reminder_type(timedelta(seconds=1)) == "reminder_6h"
    assert outbox.reminder_type(timedelta(0)) is None


def test_reminder_end_changed(conn):
    alpha = add_platform(conn)
    add_channel(conn, at(-5))
    offer = add_offer(conn, alpha, "game", at(-5), ends_at=at(50))
    assert outbox.queue_reminders(conn, T0) == 1
    conn.execute(update(offers).where(offers.c.id == offer).values(ends_at=at(60)))
    assert outbox.cancel_stale(conn, T0) == 1
    (old,) = rows(conn)
    assert (old.status, old.error) == ("failed", "Date de fin modifiée")
    assert outbox.queue_reminders(conn, T0) == 1
    assert rows(conn)[-1].status == "pending"
    assert outbox.cancel_stale(conn, T0) == 0


def test_weekly_summary(conn):
    assert T0.weekday() == 0
    alpha = add_platform(conn)
    add_channel(conn, at(-5))
    add_offer(conn, alpha, "game", at(-5), ends_at=at(100))
    # Défaut : lundi 9 h locales (UTC+1) = 8 h UTC.
    assert outbox.queue_weekly_summary(conn, T0.replace(hour=7, minute=59), CET) == 0
    assert outbox.queue_weekly_summary(conn, T0.replace(hour=8), CET) == 1
    assert outbox.queue_weekly_summary(conn, T0.replace(hour=20), CET) == 0
    assert outbox.queue_weekly_summary(conn, at(24), CET) == 0  # mardi
    assert outbox.queue_weekly_summary(conn, at(24 * 7 - 2), CET) == 1
    summaries = rows(conn, type="weekly_summary")
    assert [row.dedup_key for row in summaries] == [
        "weekly:2026-W51",
        "weekly:2026-W52",
    ]
    assert [offer["title"] for offer in summaries[0].content["offers"]] == ["Game"]


def test_weekly_timezone_and_settings(conn):
    add_channel(conn, at(-5))
    outbox.put_settings(conn, {"weekly_summary_day": 0, "weekly_summary_hour": 0}, T0)
    sunday_night = datetime(2026, 12, 13, 23, 30)  # lundi 0 h 30 en UTC+1
    assert outbox.queue_weekly_summary(conn, sunday_night, UTC) == 0
    assert outbox.queue_weekly_summary(conn, sunday_night, CET) == 1
    assert rows(conn)[0].content == {"offers": []}
    assert outbox.get_settings(conn) == {
        "weekly_summary_day": 0,
        "weekly_summary_hour": 0,
    }
    for bad in ({"weekly_summary_day": 7}, {"weekly_summary_hour": True}, {"x": 1}):
        with pytest.raises(ValueError):
            outbox.put_settings(conn, bad, T0)


def test_backoff_and_failure(conn):
    channel = add_channel(conn)
    notification = outbox.queue_test(conn, channel, T0)
    # Non réservée : aucune mise à jour possible.
    assert outbox.mark_retry(conn, notification, T0, code="network") is None
    now = T0
    delays = []
    for attempt in range(1, 6):
        (row,) = outbox.reserve(conn, now)
        assert row.id == notification
        status = outbox.mark_retry(conn, notification, now, code="server", status=502)
        (row,) = rows(conn)
        assert row.attempts == attempt
        if attempt < 5:
            assert status == "pending"
            delays.append((row.next_attempt_at - now).total_seconds())
            assert outbox.reserve(conn, now) == []  # pas encore dû
            now = row.next_attempt_at
        else:
            assert status == "failed" and row.next_attempt_at is None
    assert delays == [30, 60, 120, 240]
    assert row.error == "Erreur du serveur Discord (502)"
    assert outbox.backoff_delay(20) == outbox.BACKOFF_MAX


def test_retry_after_wins(conn):
    channel = add_channel(conn)
    notification = outbox.queue_test(conn, channel, T0)
    outbox.reserve(conn, T0)
    outbox.mark_retry(conn, notification, T0, code="rate_limited", delay_seconds=500)
    assert rows(conn)[0].next_attempt_at == T0 + timedelta(seconds=500)


def test_closed_error_messages():
    assert outbox.error_message("unreadable") == "Webhook illisible"
    assert outbox.error_message("https://x.invalid/secret") == "Erreur interne"
    assert outbox.error_message("rejected", 404) == "Discord a refusé le webhook (404)"
    assert outbox.error_message("rejected", "token") == "Discord a refusé le webhook"
    assert outbox.error_message(None) is None


def test_reservation_and_recover(conn):
    channel = add_channel(conn)
    first = outbox.queue_test(conn, channel, T0)
    assert [row.id for row in outbox.reserve(conn, T0)] == [first]
    assert outbox.reserve(conn, T0) == []
    assert rows(conn)[0].status == "sending"
    assert outbox.recover(conn, at(1)) == 1
    assert rows(conn)[0].status == "pending"
    (row,) = outbox.reserve(conn, at(1))
    assert row.channel_name == "Canal" and row.webhook_encrypted == "v1.test"
    outbox.mark_sent(conn, [first], at(1))
    assert rows(conn)[0].status == "sent"
    last_sent = conn.scalar(select(notification_channels.c.last_sent_at))
    assert last_sent == at(1)
    outbox.mark_failed(conn, [first], "network", at(2))  # plus réservée : ignoré
    assert rows(conn)[0].status == "sent"


def test_due_skips_disabled_and_unencrypted(conn):
    disabled = add_channel(conn, enabled=False)
    empty = add_channel(conn, webhook_encrypted="")
    outbox.queue_test(conn, disabled, T0)
    outbox.queue_test(conn, empty, T0)
    outbox.enqueue(
        conn,
        channel_id=disabled,
        type="weekly_summary",
        dedup_key="weekly:x",
        content={"offers": []},
        now=T0,
    )
    assert [row.type for row in outbox.reserve(conn, T0)] == ["test"]
    with pytest.raises(ValueError):
        outbox.enqueue(
            conn, channel_id=empty, type="bad", dedup_key="k", content={}, now=T0
        )


def test_current_offers(conn):
    alpha = add_platform(conn)
    channel = add_channel(conn, at(-5), kinds=["game"])
    for index in range(12):
        add_offer(conn, alpha, f"game{index}", at(-10), ends_at=at(100 + index))
    add_offer(conn, alpha, "dlc", at(-10), kind="dlc")
    notification_id, count = outbox.queue_current_offers(conn, channel, T0)
    assert count == 12
    (row,) = rows(conn)
    assert row.id == notification_id and row.type == "current_offers"
    assert len(row.content["offers"]) == 12
    assert outbox.queue_current_offers(conn, 99, T0) is None


def test_delete_channel_cascades(conn):
    channel = add_channel(conn)
    outbox.queue_test(conn, channel, T0)
    conn.execute(
        notification_channels.delete().where(notification_channels.c.id == channel)
    )
    assert rows(conn) == []


def test_history(conn):
    first, second = add_channel(conn), add_channel(conn)
    for index in range(25):
        outbox.queue_test(conn, first if index % 5 else second, at(index))
    outbox.reserve(conn, at(30), limit=1)
    items, total = outbox.history(conn, 1, 10)
    assert total == 25 and len(items) == 10
    assert items[0]["created_at"] > items[-1]["created_at"]
    assert {item["status"] for item in items} == {"pending"}  # « sending » masqué
    items, total = outbox.history(conn, 3, 10)
    assert total == 25 and len(items) == 5
    items, total = outbox.history(conn, 1, 100, channel_id=second)
    assert total == 5 and {item["channel_id"] for item in items} == {second}
    assert set(items[0]) == {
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


def test_purge_keeps_live_dedup_keys(conn):
    alpha = add_platform(conn)
    channel = add_channel(conn, at(-500))
    live = add_offer(conn, alpha, "live", at(-400))
    ended = add_offer(conn, alpha, "ended", at(-400), ends_at=at(-300))
    assert outbox.queue_new_offers(conn, at(-400)) == 2
    outbox.queue_test(conn, channel, at(-400))
    outbox.reserve(conn, at(-400))
    outbox.mark_sent(conn, [row.id for row in rows(conn)], at(-400))
    assert outbox.purge(conn, T0) == 2  # test + annonce de l'offre terminée
    assert [row.offer_id for row in rows(conn)] == [live]
    # La clé conservée empêche une seconde annonce de l'offre encore active.
    assert outbox.queue_new_offers(conn, T0) == 0
    assert ended not in [row.offer_id for row in rows(conn)]
