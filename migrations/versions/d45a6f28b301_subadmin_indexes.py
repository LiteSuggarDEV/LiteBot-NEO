"""按群去重协管并建立唯一索引；SQLite 自增主键必须声明为 INTEGER。"""

import sqlalchemy as sa
from alembic import op

revision = "d45a6f28b301"
down_revision = "c1c52311f8be"
branch_labels = None
depends_on = None


def upgrade(name: str = "") -> None:
    if name:
        return
    # 保留最早记录。聚合派生表避免 MySQL 在 DELETE 子查询直接引用目标表。
    admins = sa.table(
        "sub_admin", sa.column("id"), sa.column("group_id"), sa.column("user_id")
    )
    keep = (
        sa.select(sa.func.min(admins.c.id).label("id"))
        .group_by(admins.c.group_id, admins.c.user_id)
        .subquery()
    )
    op.execute(admins.delete().where(admins.c.id.not_in(sa.select(keep.c.id))))
    with op.batch_alter_table("sub_admin") as batch:
        if op.get_context().dialect.name == "sqlite":
            batch.alter_column(
                "id",
                existing_type=sa.BigInteger(),
                type_=sa.Integer(),
                existing_nullable=False,
            )
        batch.create_index(
            "uq_sub_admin_group_user", ["group_id", "user_id"], unique=True
        )
        batch.drop_index("ix_sub_admin_group_id")
    # 群主键已有索引，原单列索引重复。
    op.drop_index("ix_group_config_group_id", table_name="group_config")


def downgrade(name: str = "") -> None:
    """恢复原有表结构；不重新制造重复授权。"""
    if name:
        return
    op.create_index("ix_group_config_group_id", "group_config", ["group_id"])
    with op.batch_alter_table("sub_admin") as batch:
        batch.create_index("ix_sub_admin_group_id", ["group_id"])
        batch.drop_index("uq_sub_admin_group_user")
        if op.get_context().dialect.name == "sqlite":
            batch.alter_column(
                "id",
                existing_type=sa.Integer(),
                type_=sa.BigInteger(),
                existing_nullable=False,
            )
