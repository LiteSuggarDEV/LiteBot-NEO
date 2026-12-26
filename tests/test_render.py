# ruff: noqa: PT027  # unittest suite; no pytest dependency
import asyncio
import io
import sys
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock, patch

import nonebot
from PIL import Image

from litebot_utils import render


class RenderTests(IsolatedAsyncioTestCase):
    async def test_png_and_coalescing(self):
        with patch.object(
            render, "render_cache", render.RenderCache(maxsize=1)
        ) as cache:

            async def run(theme):
                return await render.render_card("LiteBot", ("hello",), theme=theme)

            first, second = await asyncio.gather(run("light"), run("light"))
            assert first == second
            assert cache.cache_info()["hits"] == 1
            assert cache.cache_info()["misses"] == 1
            with Image.open(io.BytesIO(first)) as img:
                assert img.format == "PNG"
                assert img.width == 900
                img.verify()
            assert first != await run("dark")
            assert cache.cache_info()["currsize"] == 1
            cache.cache_clear()
            assert cache.cache_info()["bytes"] == 0

    async def test_bounds(self):
        with self.assertRaises(ValueError):
            await render.render_card("oversized", ("x" * 33,))
        cache = render.RenderCache(max_bytes=1)
        await cache.get(("card", ("test",), "light"))
        assert cache.cache_info()["currsize"] == 0


class MenuTests(IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        try:
            nonebot.get_driver()
        except ValueError:
            nonebot.init()
        nonebot.require("src.plugins.menu")
        nonebot.require("src.plugins.LiteBot")

    def test_aliases_and_permissions(self):
        from src.plugins.menu.manager import MenuManager, enrich, menu_view
        from src.plugins.menu.models import MatcherData, PluginData

        manager = MenuManager()
        manager.load_menus()
        manager.load_menus()
        items = [item for p in manager.plugins for item in p.matchers]
        assert sum(i.command == "status" for i in items) == 1
        assert menu_view(items, "help", "info")[0] == "/status"
        public = MatcherData.model_validate(
            {
                "name": "编码",
                "desc": "转换文本",
                "usage": "base64 encode",
                "examples": ["/base64 encode abc"],
            }
        )
        assert public.model_dump()["rm_examples"] == ("/base64 encode abc",)
        private = MatcherData(rm_name="Secret", rm_desc="管理", rm_usage="admin")
        manager.plugins = [
            PluginData(
                [enrich(public, "datafunc", {"b64"}), enrich(private, "manager", set())]
            )
        ]
        access = SimpleNamespace(LEVELS={"everyone": 0, "global_admin": 50})
        with patch.dict(sys.modules, {"litebot_utils.access": access}):
            items = manager.visible(0, group=True)
            assert len(items) == 1
            assert not manager.visible(0, group=True, blocked=frozenset({"base64"}))
            assert not manager.visible(
                0, group=True, blocked=frozenset({"category:data"})
            )
            assert len(manager.visible(50, group=True)) == 2
        assert menu_view(items, "menu", "1") == menu_view(items, "menu", "data")
        assert menu_view(items, "menu", "数据处理")[0] == "数据处理"
        assert "abc" in menu_view(items, "help", "B64")[1][-1]
        assert "base64" in menu_view(items, "search", "转换")[1][0]
        assert "Secret" not in str(menu_view(items, "search", "secret"))

    def test_pages(self):
        from src.plugins.menu.utils import (
            MAX_PAGE_BYTES,
            paginate,
            parse_page,
            read_page,
        )

        root = MagicMock()
        root.is_symlink.return_value = False
        file = MagicMock(stem="guide")
        file.is_symlink.return_value = False
        root.glob.return_value = [file]
        file.open.return_value = io.BytesIO(b"<script>text</script>")
        assert read_page(root, "guide") == ("<script>text</script>",)
        assert read_page(root, "list") == ("guide",)
        for name in ("../guide", "./guide", "/guide"):
            with self.assertRaises(ValueError):
                read_page(root, name)
        file.open.return_value = io.BytesIO(b"a" * (MAX_PAGE_BYTES + 1))
        with self.assertRaises(ValueError):
            read_page(root, "guide")
        file.is_symlink.return_value = True
        with self.assertRaises(ValueError):
            read_page(root, "guide")
        assert parse_page("name here --page 2") == ("name here", 2)
        assert paginate(("a",) * 23 + ("b",), 2)[0] == "b"

    async def test_text_fallback(self):
        from src.plugins.menu import utils

        with patch.object(utils, "render_card", side_effect=render.RenderUnavailable):
            segment = await utils.card_message("标题", ("[CQ:at,qq=all]",))
            assert segment.type == "text"
            assert "[CQ:at" in segment.data["text"]

    async def test_status_separation(self):
        from nonebot.adapters.onebot.v11 import Message
        from nonebot.exception import FinishedException

        from src.plugins.LiteBot.status import _status_lines, status

        access = SimpleNamespace(
            LEVELS={"global_admin": 50}, role=AsyncMock(return_value=0)
        )
        runtime = SimpleNamespace(
            status_text=lambda detail: "detail" if detail else "public"
        )
        matcher = SimpleNamespace(finish=AsyncMock(side_effect=FinishedException))
        _status_lines.cache_clear()
        with patch.dict(
            sys.modules,
            {"litebot_utils.access": access, "litebot_utils.runtime": runtime},
        ):
            assert await _status_lines(True) == ("detail",)
            assert await _status_lines(False) == ("public",)
            with self.assertRaises(FinishedException):
                await status(matcher, None, None, Message("detail"))
            matcher.finish.assert_awaited_once_with("权限不足")
        _status_lines.cache_clear()
