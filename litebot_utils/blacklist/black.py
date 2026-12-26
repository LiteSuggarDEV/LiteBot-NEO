from typing import Literal

from nonebot import logger, require
from sqlalchemy import delete, insert, select
from sqlalchemy.exc import IntegrityError

require("nonebot_plugin_orm")
from async_lru import alru_cache as lru_cache
from nonebot_plugin_orm import get_session

from ..cache import register_cache
from .models import GroupBlacklist, PrivateBlacklist


class BL_Manager:
    @staticmethod
    def del_cache(which: Literal["private", "group", "all"] = "all"):
        if which != "private":
            BL_Manager._group_list.cache_clear()
            BL_Manager.is_group_black.cache_clear()
        if which != "group":
            BL_Manager._private_list.cache_clear()
            BL_Manager.is_private_black.cache_clear()

    async def private_append(self, user_id: str, reason: str = "违反使用规则！"):
        async with get_session() as session:
            stmt = insert(PrivateBlacklist).values(user_id=user_id, reason=reason)
            await session.execute(stmt)
            await session.commit()
            BL_Manager.del_cache("private")
        logger.info(f"添加黑名单用户：{user_id}")

    async def group_append(self, group_id: str, reason: str = "违反使用规则！"):
        async with get_session() as session:
            try:
                stmt = insert(GroupBlacklist).values(group_id=group_id, reason=reason)
                await session.execute(stmt)
                await session.commit()
                BL_Manager.del_cache("group")
            except IntegrityError:
                await session.rollback()
                if await session.get(GroupBlacklist, group_id) is None:
                    raise
                BL_Manager.del_cache("group")
                logger.warning(f"群组{group_id}已存在")
                return
        logger.info(f"添加黑名单群组：{group_id}")

    async def private_remove(self, user_id: str):
        async with get_session() as session:
            stmt = delete(PrivateBlacklist).where(PrivateBlacklist.user_id == user_id)
            result = await session.execute(stmt)
            await session.commit()
            BL_Manager.del_cache("private")
            deleted_count = result.rowcount
            if deleted_count:
                logger.info(f"移除黑名单用户：{user_id}")
            else:
                logger.warning(f"用户{user_id}不在黑名单中")

    async def group_remove(self, group_id: str):
        async with get_session() as session:
            stmt = delete(GroupBlacklist).where(GroupBlacklist.group_id == group_id)
            result = await session.execute(stmt)
            await session.commit()
            BL_Manager.del_cache("group")
            deleted_count = result.rowcount
            if deleted_count:
                logger.info(f"移除黑名单群组：{group_id}")
            else:
                logger.warning(f"群组{group_id}不在黑名单中")

    @lru_cache(maxsize=1024, ttl=30)
    async def is_private_black(self, user_id: str) -> bool:
        async with get_session() as session:
            stmt = select(PrivateBlacklist.user_id).where(
                PrivateBlacklist.user_id == user_id
            )
            result = await session.execute(stmt)
            return result.scalar_one_or_none() is not None

    @lru_cache(maxsize=1024, ttl=30)
    async def is_group_black(self, group_id: str) -> bool:
        async with get_session() as session:
            stmt = select(GroupBlacklist.group_id).where(
                GroupBlacklist.group_id == group_id
            )
            result = await session.execute(stmt)
            return result.scalar_one_or_none() is not None

    async def get_private_blacklist(self) -> dict[str, str]:
        return dict(await self._private_list())

    @lru_cache(maxsize=1, ttl=30)
    async def _private_list(self) -> dict[str, str]:
        async with get_session() as session:
            stmt = select(PrivateBlacklist.user_id, PrivateBlacklist.reason)
            result = await session.execute(stmt)
            return dict(result.tuples().all())

    async def get_group_blacklist(self) -> dict[str, str]:
        return dict(await self._group_list())

    @lru_cache(maxsize=1, ttl=30)
    async def _group_list(self) -> dict[str, str]:
        async with get_session() as session:
            stmt = select(GroupBlacklist.group_id, GroupBlacklist.reason)
            result = await session.execute(stmt)
            return dict(result.tuples().all())


bl_manager = BL_Manager()
register_cache("blacklist_group", bl_manager.is_group_black)
register_cache("blacklist_group_list", bl_manager._group_list)
register_cache("blacklist_private", bl_manager.is_private_black)
register_cache("blacklist_private_list", bl_manager._private_list)
