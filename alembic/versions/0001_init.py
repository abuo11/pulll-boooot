"""initial schema

Revision ID: 0001
Revises:
"""
import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def ts():
    return sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=False),
        sa.Column("username", sa.String(64)),
        sa.Column("first_name", sa.String(128), nullable=False, server_default=""),
        sa.Column("balance", sa.BigInteger, nullable=False, server_default="0"),
        sa.Column("spins", sa.Integer, nullable=False, server_default="0"),
        sa.Column("total_spins", sa.Integer, nullable=False, server_default="0"),
        sa.Column("total_won", sa.BigInteger, nullable=False, server_default="0"),
        sa.Column("referrer_id", sa.BigInteger),
        sa.Column("ref_valid", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("is_banned", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("last_daily", sa.Date),
        ts(),
    )
    op.create_index("ix_users_referrer_id", "users", ["referrer_id"])

    op.create_table(
        "tasks",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("chat_id", sa.String(64), nullable=False),
        sa.Column("url", sa.String(300), nullable=False),
        sa.Column("spins", sa.Integer, nullable=False, server_default="1"),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        ts(),
    )

    op.create_table(
        "task_done",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.BigInteger, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("task_id", sa.Integer, sa.ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False),
        ts(),
        sa.UniqueConstraint("user_id", "task_id", name="uq_task_done"),
    )
    op.create_index("ix_task_done_user_id", "task_done", ["user_id"])

    op.create_table(
        "rewards",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("label", sa.String(60), nullable=False),
        sa.Column("amount", sa.BigInteger, nullable=False, server_default="0"),
        sa.Column("weight", sa.Integer, nullable=False, server_default="10"),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("sort", sa.Integer, nullable=False, server_default="0"),
    )

    op.create_table(
        "spin_log",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.BigInteger, nullable=False),
        sa.Column("label", sa.String(60), nullable=False),
        sa.Column("amount", sa.BigInteger, nullable=False),
        ts(),
    )
    op.create_index("ix_spin_log_user_id", "spin_log", ["user_id"])

    op.create_table(
        "withdrawals",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.BigInteger, nullable=False),
        sa.Column("amount", sa.BigInteger, nullable=False),
        sa.Column("card", sa.String(32), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("note", sa.Text),
        ts(),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_withdrawals_user_id", "withdrawals", ["user_id"])
    op.create_index("ix_withdrawals_status", "withdrawals", ["status"])

    op.create_table(
        "settings",
        sa.Column("key", sa.String(64), primary_key=True),
        sa.Column("value", sa.String(255), nullable=False),
    )

    op.create_table(
        "autopost",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("channel", sa.String(64)),
        sa.Column("image_data", sa.LargeBinary),
        sa.Column("image_file_id", sa.String(255)),
        sa.Column("slots", sa.String(100), nullable=False, server_default="09:00,11:30,14:00,16:30,19:00,21:30"),
        sa.Column("enabled", sa.Boolean, nullable=False, server_default=sa.false()),
    )

    op.create_table(
        "autopost_runs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("slot_key", sa.String(32), nullable=False, unique=True),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("sent", sa.Integer, nullable=False, server_default="0"),
        sa.Column("failed", sa.Integer, nullable=False, server_default="0"),
    )

    op.create_table(
        "autopost_posts",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("slot_key", sa.String(32), nullable=False),
        sa.Column("summary", sa.String(200), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("error", sa.Text),
        ts(),
    )
    op.create_index("ix_autopost_posts_slot_key", "autopost_posts", ["slot_key"])


def downgrade() -> None:
    for t in ("autopost_posts", "autopost_runs", "autopost", "settings", "withdrawals",
              "spin_log", "rewards", "task_done", "tasks", "users"):
        op.drop_table(t)
