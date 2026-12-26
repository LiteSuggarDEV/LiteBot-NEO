"""Persist safety switches and minimal administration audit records."""

import sqlalchemy as sa
from alembic import op

revision = "e28f6403e202"
down_revision = "d45a6f28b301"
branch_labels = None
depends_on = None


def upgrade(name: str = "") -> None:
    if name:
        return
    op.create_table(
        "litebot_switch",
        sa.Column("scope", sa.BigInteger(), primary_key=True),
        sa.Column("name", sa.String(100), primary_key=True),
    )
    op.create_table(
        "litebot_audit",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("actor", sa.BigInteger(), nullable=False),
        sa.Column("scope", sa.BigInteger(), nullable=False),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("success", sa.Boolean(), nullable=False),
        sa.Column("timestamp", sa.BigInteger(), nullable=False),
    )
    op.create_index("ix_litebot_audit_timestamp", "litebot_audit", ["timestamp"])


def downgrade(name: str = "") -> None:
    if name:
        return
    op.drop_table("litebot_audit")
    op.drop_table("litebot_switch")
