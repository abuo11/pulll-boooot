"""kanalga autopost olib tashlandi

Revision ID: 0002
Revises: 0001
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DROP TABLE IF EXISTS autopost_posts")
    op.execute("DROP TABLE IF EXISTS autopost_runs")
    op.execute("DROP TABLE IF EXISTS autopost")


def downgrade() -> None:
    pass  # autopost funksiyasi qaytarilmaydi
