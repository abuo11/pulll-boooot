"""jackpot/kafolat, qurilma himoyasi, promokod, emoji

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for c in (sa.Column("lsid", sa.String(64)), sa.Column("fp", sa.String(64)), sa.Column("ip", sa.String(64)),
              sa.Column("dup", sa.Boolean, nullable=False, server_default=sa.false())):
        op.add_column("users", c)
    op.create_index("ix_users_lsid", "users", ["lsid"])
    op.add_column("rewards", sa.Column("pity", sa.Integer, nullable=False, server_default="0"))
    op.add_column("rewards", sa.Column("kind", sa.String(12), nullable=False, server_default="normal"))
    op.add_column("spin_log", sa.Column("reward_id", sa.Integer))
    op.add_column("spin_log", sa.Column("n", sa.Integer, nullable=False, server_default="0"))
    op.add_column("spin_log", sa.Column("jackpot", sa.Boolean, nullable=False, server_default=sa.false()))
    op.create_index("ix_spin_log_reward_id", "spin_log", ["reward_id"])
    op.create_table(
        "promos",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("code", sa.String(32), nullable=False, unique=True),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("value", sa.BigInteger, nullable=False),
        sa.Column("max_uses", sa.Integer, nullable=False, server_default="0"),
        sa.Column("used", sa.Integer, nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "promo_uses",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.BigInteger, nullable=False),
        sa.Column("promo_id", sa.Integer, sa.ForeignKey("promos.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("user_id", "promo_id", name="uq_promo_use"),
    )
    op.create_table(
        "emoji_map",
        sa.Column("char", sa.String(16), primary_key=True),
        sa.Column("custom_id", sa.String(32), nullable=False),
    )


def downgrade() -> None:
    pass
