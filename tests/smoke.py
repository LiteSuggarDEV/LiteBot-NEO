"""Run separately with python -m tests.smoke; never open a real OneBot connection."""

import asyncio
import os
from tempfile import NamedTemporaryFile
from unittest.mock import AsyncMock, patch

database = NamedTemporaryFile(suffix=".db", dir=".", delete=False)
database.close()
os.environ.update(
    SQLALCHEMY_DATABASE_URL="sqlite+aiosqlite:///"
    + database.name.replace(chr(92), "/"),
    SUPERUSERS='["12345"]',
    LOCALSTORE_USE_CWD="true",
)

import nonebot
from nonebot.adapters.onebot.v11 import (
    Adapter,
    Bot,
    GroupMessageEvent,
    PrivateMessageEvent,
)
from nonebot.message import handle_event

import bot as app


async def main():
    await app.upgrade()
    import nonebot_plugin_orm as orm
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    from litebot_utils.policy import disabled, recent, safe_mode
    from src.plugins.manager.control import available
    from src.plugins.menu.manager import menu_manager

    async with orm._engines[""].connect() as conn:
        drift = await conn.run_sync(
            lambda c: compare_metadata(
                MigrationContext.configure(c), orm._metadatas[""]
            )
        )
        assert not drift, drift
    menu_manager.load_menus()
    assert available()["nslookup"] == "dns"
    assert not {"md", "markdown", "ping", "httping", "wget", "curl"}.intersection(
        available()
    )
    bot = Bot(nonebot.get_adapter(Adapter), "8888")

    async def send(text, uid=12345, group=False):
        cls = GroupMessageEvent if group else PrivateMessageEvent
        event = cls.model_validate(
            {
                "time": 1,
                "self_id": 8888,
                "post_type": "message",
                "message_type": "group" if group else "private",
                "sub_type": "normal" if group else "friend",
                "group_id": 789,
                "user_id": uid,
                "message_id": 123,
                "message": text,
                "raw_message": text,
                "font": 0,
                "sender": {"user_id": uid, "role": "member"},
            }
        )
        with patch.object(Bot, "send", new_callable=AsyncMock) as mock:
            await handle_event(bot, event)
            if not mock.await_args:
                return ""
            args, kwargs = mock.await_args
            return str(kwargs["message"] if "message" in kwargs else args[-1])

    assert "SGVsbG8=" in await send("/base64 encode Hello")
    assert not await send("/safe on", 456)
    assert not await safe_mode()
    assert "开启" in await send("/safe on")
    assert await safe_mode()
    assert "暂停" in await send("/dns example.com")
    assert "LiteBot NEO" in await send("/status", uid=457)
    assert "Base64" in await send("/help base64", uid=457)
    assert "暂停" in await send("/color #fc0", uid=457)
    assert "42" in await send('/json get a {"a":42}', uid=457)
    assert "关闭" in await send("/safe off")
    assert "unset:safe" in await recent(10)
    assert "已禁用" in await send("/禁用 nslookup", group=True)
    assert "dns" in await disabled(789), await disabled(789)
    assert not await send("/dns example.com", group=True)
    assert "已启用" in await send("/启用 dns", group=True)
    assert "dns" not in await disabled(789)
    assert "权限不足" in await send("/status detail", uid=458)
    assert "已禁用分类" in await send("/禁用分类 data", group=True)
    assert not await send("/b64 encode Hello", uid=458, group=True)
    assert "已重置功能" in await send("/重置功能", group=True)
    assert "SGVsbG8=" in await send("/b64 encode Hello", uid=458, group=True)
    assert await send("/status detail")
    for engine in orm._engines.values():
        await engine.dispose()
    print("Smoke OK")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    finally:
        os.unlink(database.name)
