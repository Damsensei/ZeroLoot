from datetime import datetime

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from zeroloot.db import database


def migrate(engine, action, target):
    config = Config()
    config.set_main_option("script_location", "zeroloot:migrations")
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        action(config, target)


def columns(engine, table):
    return {column["name"] for column in inspect(engine).get_columns(table)}


def test_upgrade_downgrade(tmp_path):
    engine = database(tmp_path)
    try:
        assert {"kind", "ownership", "license_platform", "image_url"} <= columns(
            engine, "offers"
        )
        assert "status" not in columns(engine, "offers")
        assert {"state", "last_scan_at", "last_success_at", "last_message"} <= columns(
            engine, "platforms"
        )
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
            row = conn.execute(text("SELECT kind, ownership, starts_at FROM offers"))
            assert tuple(row.one()) == ("game", "permanent", None)
            assert conn.scalar(text("SELECT state FROM platforms")) == "unknown"

        migrate(engine, command.downgrade, "0001")
        assert "scan_runs" not in inspect(engine).get_table_names()
        assert "status" in columns(engine, "offers")
        assert "kind" not in columns(engine, "offers")
        assert "state" not in columns(engine, "platforms")
        with engine.connect() as conn:
            row = conn.execute(text("SELECT status, starts_at FROM offers")).one()
            assert row.status == "active" and row.starts_at is not None

        migrate(engine, command.upgrade, "head")
        assert "scan_runs" in inspect(engine).get_table_names()
        with engine.begin() as conn:
            assert (
                conn.scalar(text("SELECT version_num FROM alembic_version")) == "0004"
            )
            seen = conn.execute(text("SELECT first_seen_at, last_seen_at FROM offers"))
            first, last = seen.one()
            assert first == last  # recopiés depuis created_at
            datetime.fromisoformat(first)
            # La contrainte d'unicité (plateforme, identifiant) survit à la recréation.
            with pytest.raises(IntegrityError):
                conn.execute(
                    text("""
                        INSERT INTO offers (platform_id, title, url, external_id)
                        VALUES (1, 'Doublon', 'https://example.invalid/y', 'x')
                    """)
                )
    finally:
        engine.dispose()


def version(engine):
    with engine.connect() as conn:
        return conn.scalar(text("SELECT version_num FROM alembic_version"))


def test_notifications_migration(tmp_path):
    engine = database(tmp_path)
    try:
        assert version(engine) == "0004"
        tables = set(inspect(engine).get_table_names())
        assert {"notification_channels", "notifications"} <= tables
        assert {"webhook_encrypted", "webhook_hint", "notify_reminder_6h"} <= columns(
            engine, "notification_channels"
        )
        with engine.begin() as conn:
            sql = conn.scalar(
                text("SELECT sql FROM sqlite_master WHERE name = :n"),
                {"n": "notification_channels"},
            )
            assert "AUTOINCREMENT" in sql.upper()
            add = text(
                "INSERT INTO notification_channels (name, webhook_encrypted) "
                "VALUES ('c', 'v1.x')"
            )
            conn.execute(add)
            conn.execute(text("DELETE FROM notification_channels WHERE id = 1"))
            conn.execute(add)
            # Identifiant jamais réutilisé (données associées du chiffrement).
            assert conn.scalar(text("SELECT id FROM notification_channels")) == 2
            conn.execute(
                text(
                    "INSERT INTO settings (key, value, updated_at) "
                    "VALUES ('notifications', '{}', CURRENT_TIMESTAMP)"
                )
            )

        migrate(engine, command.downgrade, "0002")
        assert version(engine) == "0002"
        tables = set(inspect(engine).get_table_names())
        assert not {"notification_channels", "notifications"} & tables
        with engine.connect() as conn:
            assert conn.scalar(text("SELECT count(*) FROM settings")) == 0

        migrate(engine, command.upgrade, "head")
        assert version(engine) == "0004"
        assert "notifications" in inspect(engine).get_table_names()
    finally:
        engine.dispose()
