"""Run separately with python -m tests.smoke; never open a real OneBot connection."""

import asyncio
import base64
import os
import re
from io import BytesIO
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

    async def send(text, uid=12345, group=False, reply=None, segments=False):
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
        if reply:
            from nonebot.adapters.onebot.v11.event import Reply

            event.reply = Reply.model_validate(
                {
                    "time": 1,
                    "message_type": "private",
                    "message_id": 1,
                    "real_id": 1,
                    "sender": {"user_id": uid},
                    "message": reply,
                }
            )
        with patch.object(Bot, "send", new_callable=AsyncMock) as mock:
            await handle_event(bot, event)
            if not mock.await_args:
                return ""
            args, kwargs = mock.await_args
            output = kwargs["message"] if "message" in kwargs else args[-1]
            if segments:
                mock.assert_awaited_once()
                assert isinstance(output, MessageSegment | Message)
                return Message(output)
            return str(output)

    from itertools import product
    from types import SimpleNamespace

    from nonebot.adapters.onebot.v11 import Message, MessageSegment
    from PIL import Image

    from src.plugins.group.mute import mute_denial

    roles = ("member", "admin", "owner")
    event = SimpleNamespace(user_id=700, self_id=8888, group_id=789)
    for actor, robot, target in product(range(3), repeat=3):
        fake = SimpleNamespace(
            get_group_member_info=AsyncMock(
                side_effect=[{"role": roles[index]} for index in (actor, robot, target)]
            )
        )
        denial = await mute_denial(fake, event, 701)
        assert (denial is None) == (actor > target and robot > target), (
            actor,
            robot,
            target,
        )
        assert all(
            call.kwargs["no_cache"]
            for call in fake.get_group_member_info.await_args_list
        )

    async def members(api, **kwargs):
        if api == "get_group_member_info":
            return {
                "role": {700: "admin", 8888: "admin", 701: "member", 702: "owner"}[
                    kwargs["user_id"]
                ]
            }
        assert api == "set_group_ban"

    with patch.object(Bot, "call_api", side_effect=members) as api:
        await send("/mute [CQ:at,qq=701] 2", uid=700, group=True)
        bans = [c for c in api.await_args_list if c.args[0] == "set_group_ban"]
        assert len(bans) == 1
        assert bans[0].kwargs["duration"] == 120
        api.reset_mock()
        assert "低于" in await send("/禁言 [CQ:at,qq=702]", uid=700, group=True)
        assert "自己" in await send("/mute [CQ:at,qq=700]", uid=700, group=True)
        assert "全体" in await send("/mute [CQ:at,qq=all]", uid=700, group=True)
        assert "无法确认" in await send("/mute [CQ:at,qq=999]", uid=700, group=True)
        assert all(c.args[0] != "set_group_ban" for c in api.await_args_list)

    from tests.input_boundaries import verify

    await verify(send)
    out = BytesIO()
    Image.new("RGB", (20, 20), "red").save(out, "PNG")
    source = "base64://" + base64.b64encode(out.getvalue()).decode()
    image = Message(MessageSegment.image(source))
    assert "Khoor" in await send("/caesar 3 Hello", uid=900)
    assert "SOS" in await send("/morse decode ... --- ...", uid=900)
    assert "PNG" in await send("/steg info", uid=901, reply=image)
    assert "60" in await send("/misc upload", uid=902)
    answer = await send(str(image), uid=902)
    match = re.search(r"/fileinfo ([0-9A-F]{8})", answer)
    assert match, answer
    key = match[1]
    assert "本会话没有" in await send(f"/fileinfo {key}", uid=903)
    assert "签名：PNG" in await send(f"/fileinfo {key}", uid=902)
    assert "已清理" in await send("/misc clear", uid=902)
    assert "本会话没有" in await send(f"/fileinfo {key}", uid=902)
    assert "SGVsbG8=" in await send("/base64 encode Hello")
    assert not await send("/safe on", 456)
    assert not await safe_mode()
    assert "开启" in await send("/safe on")
    assert await safe_mode()
    assert "暂停" in await send("/steg info", uid=907, reply=image)
    assert "暂停" in await send("/misc upload", uid=907)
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
