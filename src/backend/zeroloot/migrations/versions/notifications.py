"""Canaux de notification (webhooks Discord chiffrés) et file d'envoi persistante.

`notification_channels.webhook_encrypted` contient le jeton « v1 » de
`zeroloot.crypto`, chiffré avec l'usage `notification_channel.webhook` et
l'identifiant `str(id)` comme données associées. L'identifiant n'étant connu
qu'après l'INSERT, l'API insère le canal avec `webhook_encrypted = ''` puis le
met à jour dans la même transaction : la valeur vide n'est donc jamais visible
d'une autre connexion, et `outbox.due` ignore de toute façon un canal sans
webhook chiffré. La colonne reste NOT NULL (pas de valeur par défaut serveur)
pour qu'un oubli côté code échoue immédiatement.

`notifications.status` vaut `pending`, `sending` (ligne réservée par le worker,
remise en `pending` au démarrage après un arrêt brutal), `sent` ou `failed`.
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"


def flag(name, default=True):
    return sa.Column(
        name,
        sa.Boolean,
        nullable=False,
        server_default=sa.true() if default else sa.false(),
    )


def upgrade():
    op.create_table(
        "notification_channels",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("kind", sa.Text, nullable=False, server_default="discord"),
        sa.Column("webhook_encrypted", sa.Text, nullable=False),
        sa.Column("webhook_hint", sa.Text),
        flag("enabled"),
        flag("notify_new_offer"),
        flag("notify_reminder_3d"),
        flag("notify_reminder_1d"),
        flag("notify_reminder_6h"),
        flag("notify_weekly_summary"),
        sa.Column("platforms", sa.JSON, nullable=False, server_default="[]"),
        sa.Column("kinds", sa.JSON, nullable=False, server_default="[]"),
        sa.Column(
            "created_at",
            sa.DateTime,
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column("updated_at", sa.DateTime),
        sa.Column("last_sent_at", sa.DateTime),
        # AUTOINCREMENT : l'identifiant d'un canal supprimé n'est jamais réutilisé
        # (il sert de données associées au chiffrement du webhook).
        sqlite_autoincrement=True,
    )
    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "channel_id",
            sa.Integer,
            sa.ForeignKey("notification_channels.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("type", sa.Text, nullable=False),
        sa.Column(
            "offer_id",
            sa.Integer,
            sa.ForeignKey("offers.id", ondelete="SET NULL"),
        ),
        sa.Column("dedup_key", sa.Text, nullable=False),
        sa.Column("content", sa.JSON, nullable=False),
        sa.Column("status", sa.Text, nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer, nullable=False, server_default="0"),
        sa.Column("next_attempt_at", sa.DateTime),
        sa.Column(
            "created_at",
            sa.DateTime,
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column("updated_at", sa.DateTime),
        sa.Column("sent_at", sa.DateTime),
        sa.Column("error", sa.Text),
        sa.UniqueConstraint("channel_id", "dedup_key"),
    )
    op.create_index(
        "ix_notifications_due", "notifications", ["status", "next_attempt_at"]
    )
    op.create_index("ix_notifications_created", "notifications", ["created_at"])


def downgrade():
    op.drop_index("ix_notifications_created", "notifications")
    op.drop_index("ix_notifications_due", "notifications")
    op.drop_table("notifications")
    op.drop_table("notification_channels")
    op.execute("DELETE FROM settings WHERE key = 'notifications'")
