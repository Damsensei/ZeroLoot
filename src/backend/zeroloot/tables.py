"""Description SQLAlchemy Core des tables (le schéma réel vient des migrations)."""

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    MetaData,
    Table,
    Text,
    UniqueConstraint,
)

metadata = MetaData()

settings = Table(
    "settings",
    metadata,
    Column("key", Text, primary_key=True),
    Column("value", JSON, nullable=False),
    Column("updated_at", DateTime, nullable=False),
)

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

notification_channels = Table(
    "notification_channels",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("name", Text, nullable=False),
    Column("kind", Text, nullable=False, default="discord"),
    # Jeton v1 de zeroloot.crypto (voir migration 0003) ; jamais l'URL en clair.
    Column("webhook_encrypted", Text, nullable=False),
    Column("webhook_hint", Text),
    Column("enabled", Boolean, nullable=False, default=True),
    Column("notify_new_offer", Boolean, nullable=False, default=True),
    Column("notify_reminder_3d", Boolean, nullable=False, default=True),
    Column("notify_reminder_1d", Boolean, nullable=False, default=True),
    Column("notify_reminder_6h", Boolean, nullable=False, default=True),
    Column("notify_weekly_summary", Boolean, nullable=False, default=True),
    Column("platforms", JSON, nullable=False, default=list),
    Column("kinds", JSON, nullable=False, default=list),
    Column("created_at", DateTime, nullable=False),
    Column("updated_at", DateTime),
    Column("last_sent_at", DateTime),
    sqlite_autoincrement=True,
)

notifications = Table(
    "notifications",
    metadata,
    Column("id", Integer, primary_key=True),
    Column(
        "channel_id",
        Integer,
        ForeignKey("notification_channels.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("type", Text, nullable=False),
    Column("offer_id", Integer, ForeignKey("offers.id", ondelete="SET NULL")),
    Column("dedup_key", Text, nullable=False),
    Column("content", JSON, nullable=False),
    Column("status", Text, nullable=False, default="pending"),
    Column("attempts", Integer, nullable=False, default=0),
    Column("next_attempt_at", DateTime),
    Column("created_at", DateTime, nullable=False),
    Column("updated_at", DateTime),
    Column("sent_at", DateTime),
    Column("error", Text),
    UniqueConstraint("channel_id", "dedup_key"),
)
