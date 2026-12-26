"""进程内缓存目录。只注册同步统计和清理回调，不读取缓存内容。"""

import re
from collections.abc import Callable, Mapping
from inspect import iscoroutinefunction
from typing import Any, TypedDict


class CacheStats(TypedDict):
    hits: int
    misses: int
    currsize: int
    maxsize: int | None
    hit_rate: float


_registry: dict[str, tuple[Callable[[], Any], Callable[[], object]]] = {}


def register_cache(
    name: str,
    cached_func: Any = None,
    *,
    info: Callable[[], Any] | None = None,
    clear: Callable[[], object] | None = None,
) -> None:
    """注册 functools/async_lru 函数或自定义回调。同名重新注册用于插件重载。"""
    if name == "all" or not re.fullmatch(r"[a-z0-9_][a-z0-9_.-]{0,63}", name):
        raise ValueError("无效或保留的缓存名称")
    if cached_func is not None:
        if info is not None or clear is not None:
            raise TypeError("不能同时指定缓存函数和回调")
        info = getattr(cached_func, "cache_info", None)
        clear = getattr(cached_func, "cache_clear", None)
    if (
        not callable(info)
        or not callable(clear)
        or iscoroutinefunction(info)
        or iscoroutinefunction(clear)
    ):
        raise TypeError("需要同步的 info 和 clear 回调")
    _registry[name] = info, clear


def cache_stats() -> dict[str, CacheStats]:
    """返回独立快照，命中率为 0 到 1 之间的比例。"""
    result: dict[str, CacheStats] = {}
    for name, (info, _) in sorted(_registry.items()):
        raw = info()
        data = raw if isinstance(raw, Mapping) else raw._asdict()
        hits, misses = int(data["hits"]), int(data["misses"])
        result[name] = CacheStats(
            hits=hits,
            misses=misses,
            currsize=int(data["currsize"]),
            maxsize=data["maxsize"],
            hit_rate=hits / (hits + misses) if hits + misses else 0.0,
        )
    return result


def clear_cache(name: str = "all") -> None:
    """清理指定缓存，未知名称抛出 KeyError，不回退为全部清理。"""
    if name == "all":
        for _, clear in tuple(_registry.values()):
            clear()
    else:
        _registry[name][1]()
