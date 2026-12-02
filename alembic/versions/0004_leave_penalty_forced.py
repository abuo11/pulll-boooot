"""kanaldan chiqib ketsa jarima + majburiy obuna kanallari

Revision ID: 0004
Revises: 0003
"""
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE task_done ADD COLUMN IF NOT EXISTS bonus INTEGER NOT NULL DEFAULT 0")
    op.execute("ALTER TABLE task_done ADD COLUMN IF NOT EXISTS penalized BOOLEAN NOT NULL DEFAULT FALSE")
    op.execute("ALTER TABLE task_done ADD COLUMN IF NOT EXISTS checked_at TIMESTAMPTZ")
    op.execute("UPDATE task_done SET bonus = (SELECT spins FROM tasks WHERE tasks.id = task_done.task_id) WHERE bonus = 0")
    op.execute("""CREATE TABLE IF NOT EXISTS forced_channels (
        id SERIAL PRIMARY KEY, title VARCHAR(200) NOT NULL, chat_id VARCHAR(64) NOT NULL,
        url VARCHAR(300) NOT NULL, is_active BOOLEAN NOT NULL DEFAULT TRUE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now())""")


def downgrade() -> None:
    pass
