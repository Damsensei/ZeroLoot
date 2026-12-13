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
                conn.scalar(text("SELECT version_num FROM alembic_version")) == "0002"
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
