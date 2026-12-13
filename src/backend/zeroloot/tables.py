"""Description SQLAlchemy Core des tables (le schéma réel vient des migrations)."""

from sqlalchemy import Boolean, Column, DateTime, Integer, MetaData, Table, Text

metadata = MetaData()

platforms = Table(
    "platforms",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("slug", Text, nullable=False),
    Column("name", Text, nullable=False),
    Column("enabled", Boolean, nullable=False),
    Column("created_at", DateTime),
    Column("state", Text, nullable=False),
    Column("last_scan_at", DateTime),
    Column("last_success_at", DateTime),
    Column("last_message", Text),
)

offers = Table(
    "offers",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("platform_id", Integer, nullable=False),
    Column("external_id", Text, nullable=False),
    Column("title", Text, nullable=False),
    Column("kind", Text, nullable=False),
    Column("ownership", Text, nullable=False),
    Column("license_platform", Text),
    Column("url", Text, nullable=False),
    Column("image_url", Text),
    Column("starts_at", DateTime),
    Column("ends_at", DateTime),
    Column("first_seen_at", DateTime, nullable=False),
    Column("last_seen_at", DateTime, nullable=False),
    Column("created_at", DateTime),
)

scan_runs = Table(
    "scan_runs",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("connector", Text, nullable=False),
    Column("trigger", Text, nullable=False),
    Column("started_at", DateTime, nullable=False),
    Column("finished_at", DateTime),
    Column("status", Text, nullable=False),
    Column("offers_found", Integer, nullable=False),
    Column("message", Text),
)
