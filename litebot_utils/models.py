from copy import deepcopy
from enum import IntEnum

from async_lru import alru_cache
from nonebot import require
from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Index,
    Integer,
    String,
    Text,
    delete,
    select,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from .cache import register_cache

require("nonebot_plugin_orm")
from nonebot_plugin_orm import Model, get_session


class CaptchaFormat(IntEnum):
    """验证码格式枚举"""

    NUMERIC = 0  # 纯数字
    MIXED = 1  # 字母数字混合
    ALPHA = 2  # 纯字母 (大小写混合)


class SubAdmin(Model):
    """子管理员表"""

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    group_id: Mapped[int] = mapped_column(BigInteger)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)

    __tablename__ = "sub_admin"
    __table_args__ = (
        Index("uq_sub_admin_group_user", "group_id", "user_id", unique=True),
    )

    @classmethod
    async def add(cls, group_id: int, user_id: int) -> bool:
        """添加子管理员，返回是否成功（False表示已存在）"""
        async with get_session() as session:
            session.add(cls(group_id=group_id, user_id=user_id))
            try:
                await session.commit()
            except IntegrityError:
                await session.rollback()
                # 仅将同群同用户的唯一键冲突作为重复添加处理。
                stmt = select(cls.id).where(
                    cls.group_id == group_id, cls.user_id == user_id
                )
                if await session.scalar(stmt) is None:
                    raise
                _sub_admin_ids.cache_invalidate(group_id)
                return False
            _sub_admin_ids.cache_invalidate(group_id)
            return True

    @classmethod
    async def remove(cls, group_id: int, user_id: int) -> bool:
        """移除子管理员，返回是否成功（False表示不存在）"""
        return bool(await cls._delete(group_id, user_id))

    @classmethod
    async def get_list(cls, group_id: int) -> list[int]:
        """获取群组的所有子管理员用户ID列表"""
        return list(await _sub_admin_ids(group_id))

    @classmethod
    async def exists(cls, group_id: int, user_id: int) -> bool:
        return user_id in await _sub_admin_ids(group_id)

    @classmethod
    async def clear(cls, group_id: int) -> int:
        """清空群组的所有子管理员，返回删除的数量"""
        return await cls._delete(group_id)

    @classmethod
    async def _delete(cls, group_id: int, user_id: int | None = None) -> int:
        stmt = delete(cls).where(cls.group_id == group_id)
        if user_id is not None:
            stmt = stmt.where(cls.user_id == user_id)
        async with get_session() as session:
            result = await session.execute(stmt)
            await session.commit()
            _sub_admin_ids.cache_invalidate(group_id)
            return result.rowcount


@alru_cache(maxsize=1024, ttl=30)
async def _sub_admin_ids(group_id: int) -> tuple[int, ...]:
    async with get_session() as session:
        stmt = select(SubAdmin.user_id).where(SubAdmin.group_id == group_id)
        return tuple((await session.scalars(stmt)).all())


class GroupConfig(Model):
    """群配置"""

    group_id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=False
    )
    switch: Mapped[bool] = mapped_column(Boolean, default=True)
    welcome: Mapped[bool] = mapped_column(Boolean, default=False)
    # judge: Mapped[bool] = mapped_column(Boolean, default=False)
    # anti_recall: Mapped[bool] = mapped_column(Boolean, default=False)
    welcome_message: Mapped[str] = mapped_column(Text, default="欢迎加入群组！")
    # nailong: Mapped[bool] = mapped_column(Boolean, default=False)
    # anti_spam: Mapped[dict] = mapped_column(
    #    JSON,
    #    default=lambda: {"limit": 5, "interval": 5, "ban_time": 5, "enable": False},
    # )
    anti_link: Mapped[bool] = mapped_column(Boolean, default=False)
    auto_manage_join: Mapped[bool] = mapped_column(Boolean, default=False)
    captcha_timeout: Mapped[int] = mapped_column(BigInteger, default=5)
    captcha_format: Mapped[CaptchaFormat] = mapped_column(
        BigInteger, default=CaptchaFormat.NUMERIC
    )
    captcha_length: Mapped[int] = mapped_column(BigInteger, default=6)
    badwords_check: Mapped[bool] = mapped_column(Boolean, nullable=True)
    custom_badwords: Mapped[list[str]] = mapped_column(JSON, nullable=True)
    badwords_check_mode: Mapped[str] = mapped_column(String(20), default="builtin")
    __tablename__ = "group_config"


@alru_cache(maxsize=1024, ttl=30)
async def _group_snapshot(group_id: int) -> GroupConfig | None:
    async with get_session() as session:
        return await session.get(GroupConfig, group_id)


async def get_group_config(group_id: int) -> GroupConfig | None:
    # 不共享 ORM 状态或可变 JSON 字段；调用方可将副本附加到自己的会话。
    return deepcopy(await _group_snapshot(group_id))


async def commit_group_config(session: AsyncSession, config: GroupConfig) -> None:
    group_id = config.group_id
    await session.commit()
    _group_snapshot.cache_invalidate(group_id)


async def get_or_create_group_config(group_id: int) -> tuple[GroupConfig, bool]:
    """获取或创建群配置，返回 (config, created)。"""
    config = await get_group_config(group_id)
    if config is not None:
        return config, False

    async with get_session() as session:
        config = GroupConfig(group_id=group_id)
        session.add(config)
        try:
            await commit_group_config(session, config)
        except IntegrityError:
            # 并发创建时，另一个请求可能已经提交了同一群的配置。
            await session.rollback()
            _group_snapshot.cache_invalidate(group_id)
            existing = await get_group_config(group_id)
            if existing is None:
                raise
            return existing, False
        await session.refresh(config)
        return config, True


register_cache("group_config", _group_snapshot)
register_cache("sub_admin", _sub_admin_ids)
