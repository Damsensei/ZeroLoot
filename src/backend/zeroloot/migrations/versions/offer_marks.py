"""Marquage manuel des offres (D011) : « déjà possédée » ou « ignorée ».

Table distincte de `offers` : les scans réécrivent les offres sans jamais
toucher au choix de l'utilisateur. Une offre marquée n'est plus annoncée ni
rappelée, sur toutes les plateformes, sans aucun compte ni identifiant.
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade():
    op.create_table(
        "offer_marks",
        sa.Column(
            "offer_id",
            sa.Integer,
            sa.ForeignKey("offers.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("mark", sa.Text, nullable=False),
        sa.Column("marked_at", sa.DateTime, nullable=False),
        sa.CheckConstraint("mark IN ('owned', 'ignored')", name="ck_offer_marks_mark"),
    )


def downgrade():
    op.drop_table("offer_marks")
