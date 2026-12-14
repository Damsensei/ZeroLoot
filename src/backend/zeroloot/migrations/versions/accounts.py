"""Comptes de plateforme (Steam) et possession des offres.

`platform_accounts.secret` contient le jeton « v1 » de `zeroloot.crypto` (clé
Web API Steam), chiffré avec l'usage `platform_account` et l'identifiant
`str(id)` comme données associées. Comme pour les canaux de notification,
l'API insère la ligne avec `secret = ''` puis la met à jour dans la même
transaction. `public_id` est le SteamID64 (identifiant public).

`account_ownership` (table `ownership`) mémorise, par compte et par offre, le
dernier statut connu : `owned`, `not_owned` ou `unknown`. Sans rapport avec la
colonne `offers.ownership` (permanent | subscription).
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade():
    op.create_table(
        "platform_accounts",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("platform", sa.Text, nullable=False, server_default="steam"),
        sa.Column("label", sa.Text, nullable=False),
        sa.Column("public_id", sa.Text, nullable=False),
        sa.Column("secret", sa.Text, nullable=False),
        sa.Column("enabled", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("last_checked_at", sa.DateTime),
        sa.Column("state", sa.Text, nullable=False, server_default="unknown"),
        sa.Column("message", sa.Text),
        sa.Column(
            "created_at",
            sa.DateTime,
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column("updated_at", sa.DateTime),
        # Identifiant jamais réutilisé : il sert de données associées au chiffrement.
        sqlite_autoincrement=True,
    )
    op.create_table(
        "ownership",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "account_id",
            sa.Integer,
            sa.ForeignKey("platform_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "offer_id",
            sa.Integer,
            sa.ForeignKey("offers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("external_id", sa.Text, nullable=False),
        sa.Column("status", sa.Text, nullable=False, server_default="unknown"),
        sa.Column("checked_at", sa.DateTime, nullable=False),
        sa.UniqueConstraint("account_id", "offer_id"),
    )
    op.create_index("ix_ownership_offer", "ownership", ["offer_id"])


def downgrade():
    op.drop_index("ix_ownership_offer", "ownership")
    op.drop_table("ownership")
    op.drop_table("platform_accounts")
    op.execute("DELETE FROM settings WHERE key = 'ownership'")
