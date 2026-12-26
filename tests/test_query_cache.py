import asyncio
import sys
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from sqlalchemy import event
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase


class Model(DeclarativeBase):
    pass


class QueryCacheTest(IsolatedAsyncioTestCase):
    async def test_cache(self):
        engine = create_async_engine("sqlite+aiosqlite://")
        self.addAsyncCleanup(engine.dispose)
        sessions = async_sessionmaker(engine)
        # 只替换插件加载器与会话工厂，实际执行 ORM 查询和事务。
        modules = {
            "nonebot": SimpleNamespace(
                require=lambda _: None, logger=__import__("logging")
            ),
            "nonebot_plugin_orm": SimpleNamespace(Model=Model, get_session=sessions),
        }
        with patch.dict(sys.modules, modules):
            # 其他插件测试可能已经载入生产模型，强制在独立的测试会话上重载。
            for module in tuple(sys.modules):
                if module == "litebot_utils" or module.startswith("litebot_utils."):
                    del sys.modules[module]
            from litebot_utils import models as db
            from litebot_utils.blacklist.black import bl_manager

            async with engine.begin() as conn:
                await conn.run_sync(Model.metadata.create_all)

            queries = []
            event.listen(
                engine.sync_engine,
                "before_cursor_execute",
                lambda *args: queries.append(args[2]),
            )
            assert await db.get_group_config(1) is None
            config, created = await db.get_or_create_group_config(1)
            assert created
            async with sessions() as session:
                session.add(config)
                config.custom_badwords = ["a"]
                await db.commit_group_config(session, config)

            queries.clear()
            first, second = await asyncio.gather(
                db.get_group_config(1), db.get_group_config(1)
            )
            first.custom_badwords.append("b")
            assert second.custom_badwords == ["a"]
            assert (await db.get_group_config(1)).custom_badwords == ["a"]
            assert len(queries) == 1
            assert await db.get_group_config(2) is None
            async with sessions() as session:
                session.add(second)
                second.switch = False
                await db.commit_group_config(session, second)
            assert not (await db.get_group_config(1)).switch

            assert not await db.SubAdmin.exists(1, 9)
            assert await db.SubAdmin.add(1, 9)
            assert not await db.SubAdmin.add(1, 9)
            assert await db.SubAdmin.add(2, 9)
            assert await db.SubAdmin.add(2, 10)
            assert await db.SubAdmin.clear(2) == 2
            assert await db.SubAdmin.clear(2) == 0
            assert not await db.SubAdmin.exists(2, 9)
            queries.clear()
            assert await db.SubAdmin.exists(1, 9)
            (await db.SubAdmin.get_list(1)).clear()
            assert await db.SubAdmin.exists(1, 9)
            assert len(queries) == 1
            assert await db.SubAdmin.remove(1, 9)
            assert not await db.SubAdmin.exists(1, 9)

            assert not await bl_manager.is_group_black("1")
            await bl_manager.group_append("1")
            assert await bl_manager.is_group_black("1")
            (await bl_manager.get_group_blacklist()).clear()
            assert "1" in await bl_manager.get_group_blacklist()
            await bl_manager.group_remove("1")
            assert not await bl_manager.get_group_blacklist()
            await bl_manager.private_append("2")
            assert await bl_manager.is_private_black("2")
            assert "2" in await bl_manager.get_private_blacklist()
            await bl_manager.private_remove("2")
            assert not await bl_manager.is_private_black("2")
            assert not await bl_manager.get_private_blacklist()

            from litebot_utils.cache import cache_stats, clear_cache

            assert cache_stats()["group_config"]["hits"] > 0
            clear_cache("group_config")
            assert cache_stats()["group_config"]["currsize"] == 0
            assert not await bl_manager.is_group_black("1")
