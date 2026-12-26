# 使用标准库 unittest，测试无需额外依赖 pytest。
# ruff: noqa: PT027
import runpy
import sys
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock, patch

from litebot_utils import cache


class CacheRegistryTest(TestCase):
    def setUp(self):
        self.enterContext(patch.object(cache, "_registry", {}))

    def test_custom_and_lru(self):
        cached = lru_cache(2)(str)
        cache.register_cache("dns", cached)
        cleared = []
        cache.register_cache(
            "menu",
            info=lambda: {"hits": 3, "misses": 1, "currsize": 1, "maxsize": 2},
            clear=lambda: cleared.append(True),
        )
        assert cache.cache_stats()["dns"]["hit_rate"] == 0
        cached(1)
        cached(1)
        stats = cache.cache_stats()
        assert stats["dns"]["hit_rate"] == 0.5
        assert stats["menu"]["hit_rate"] == 0.75
        cache.clear_cache("dns")
        assert cached.cache_info().currsize == 0
        assert not cleared
        cache.clear_cache()
        assert cleared == [True]

    def test_invalid_cache(self):
        with self.assertRaises(ValueError):
            cache.register_cache("all", lru_cache()(str))
        with self.assertRaises(TypeError):
            cache.register_cache("broken", object())
        with self.assertRaises(KeyError):
            cache.clear_cache("missing")

    def test_command(self):
        admin = object()
        command = MagicMock()
        modules = {
            "nonebot": SimpleNamespace(on_command=command),
            "nonebot.adapters.onebot.v11": MagicMock(),
            "nonebot.matcher": MagicMock(),
            "nonebot.params": MagicMock(),
            "litebot_utils.rule": SimpleNamespace(is_global_admin=admin),
            "src.plugins.menu.models": MagicMock(),
        }
        with patch.dict(sys.modules, modules):
            path = Path(__file__).parents[1] / "src/plugins/manager/cache.py"
            reply = runpy.run_path(str(path))["cache_reply"]
        assert command.call_args.kwargs["permission"] is admin
        cached = lru_cache(1)(str)
        cache.register_cache("dns", cached)
        cached("secret")
        cached("secret")
        assert reply("") == reply("stats")
        assert "50.0%" in reply("stats")
        assert "secret" not in reply("stats")
        assert "dns" in reply("list")
        assert "用法" in reply("clear")
        assert "不存在" in reply("clear unknown")
        assert cached.cache_info().currsize == 1
        reply("clear dns")
        assert cached.cache_info().currsize == 0
        cached("again")
        reply("clear all")
        assert cached.cache_info().currsize == 0
