import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None


def identity():
    return sa.Column("id", sa.Integer, primary_key=True)


def field(name, kind=sa.Text, **kwargs):
    return sa.Column(name, kind, nullable=False, **kwargs)


def created():
    return field("created_at", sa.DateTime, server_default=sa.func.current_timestamp())


def upgrade():
    op.create_table(
        "settings",
        field("key", primary_key=True),
        field("value", sa.JSON),
        field("updated_at", sa.DateTime, server_default=sa.func.current_timestamp()),
    )
    op.create_table(
        "platforms",
        identity(),
        field("slug", unique=True),
        field("name"),
        field("enabled", sa.Boolean, server_default=sa.false()),
        created(),
    )
    op.create_table(
        "offers",
        identity(),
        sa.Column(
            "platform_id", sa.Integer, sa.ForeignKey("platforms.id"), nullable=False
        ),
        field("title"),
        field("url"),
        field("starts_at", sa.DateTime),
        sa.Column("ends_at", sa.DateTime),
        field("status"),
        field("external_id"),
        created(),
        sa.UniqueConstraint("platform_id", "external_id"),
    )
    op.create_table(
        "users",
        identity(),
        field("username", unique=True),
        field("password_hash"),
        created(),
    )
    op.create_table(
        "ui_sessions",
        identity(),
        field("token_hash", unique=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        created(),
        field("expires_at", sa.DateTime),
    )


def downgrade():
    for table in ("ui_sessions", "users", "offers", "platforms", "settings"):
        op.drop_table(table)
