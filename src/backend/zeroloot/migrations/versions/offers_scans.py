"""Offres enrichies, état des connecteurs et historique des scans."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"

PLATFORM_COLUMNS = ("state", "last_scan_at", "last_success_at", "last_message")


def upgrade():
    op.add_column(
        "platforms",
        sa.Column("state", sa.Text, nullable=False, server_default="unknown"),
    )
    op.add_column("platforms", sa.Column("last_scan_at", sa.DateTime))
    op.add_column("platforms", sa.Column("last_success_at", sa.DateTime))
    op.add_column("platforms", sa.Column("last_message", sa.Text))

    # offers n'est référencée par aucune table : la recréation SQLite est sûre.
    with op.batch_alter_table("offers", recreate="always") as batch:
        batch.drop_column("status")
        batch.alter_column("starts_at", existing_type=sa.DateTime, nullable=True)
        batch.add_column(
            sa.Column("kind", sa.Text, nullable=False, server_default="game")
        )
        batch.add_column(
            sa.Column("ownership", sa.Text, nullable=False, server_default="permanent")
        )
        batch.add_column(sa.Column("license_platform", sa.Text))
        batch.add_column(sa.Column("image_url", sa.Text))
        for name in ("first_seen_at", "last_seen_at"):
            batch.add_column(
                sa.Column(
                    name,
                    sa.DateTime,
                    nullable=False,
                    server_default=sa.func.current_timestamp(),
                )
            )
    op.execute(
        "UPDATE offers SET first_seen_at = created_at, last_seen_at = created_at"
    )

    op.create_table(
        "scan_runs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("connector", sa.Text, nullable=False),
        sa.Column("trigger", sa.Text, nullable=False),
        sa.Column("started_at", sa.DateTime, nullable=False),
        sa.Column("finished_at", sa.DateTime),
        sa.Column("status", sa.Text, nullable=False),
        sa.Column("offers_found", sa.Integer, nullable=False, server_default="0"),
        sa.Column("message", sa.Text),
    )
    op.create_index("ix_scan_runs_connector", "scan_runs", ["connector", "started_at"])


def downgrade():
    op.drop_index("ix_scan_runs_connector", "scan_runs")
    op.drop_table("scan_runs")
    op.execute("UPDATE offers SET starts_at = created_at WHERE starts_at IS NULL")
    with op.batch_alter_table("offers", recreate="always") as batch:
        for name in (
            "kind",
            "ownership",
            "license_platform",
            "image_url",
            "first_seen_at",
            "last_seen_at",
        ):
            batch.drop_column(name)
        batch.alter_column("starts_at", existing_type=sa.DateTime, nullable=False)
        batch.add_column(
            sa.Column("status", sa.Text, nullable=False, server_default="active")
        )
    # platforms est référencée par offers : DROP COLUMN natif (SQLite >= 3.35)
    # plutôt qu'une recréation qui violerait la clé étrangère.
    for name in PLATFORM_COLUMNS:
        op.drop_column("platforms", name)
