from nonebot import on_command
from nonebot.adapters.onebot.v11 import Message
from nonebot.matcher import Matcher
from nonebot.params import CommandArg

from litebot_utils.cache import cache_stats, clear_cache
from litebot_utils.rule import is_global_admin
from src.plugins.menu.models import MatcherData

USAGE = "cache [stats|list|clear <名称|all>]"

cache_cmd = on_command(
    "cache",
    permission=is_global_admin,
    state=MatcherData(
        rm_name="缓存管理",
        rm_desc="查看或清理当前进程的缓存（全局管理员）",
        rm_usage=USAGE,
    ).model_dump(),
)


def cache_reply(text: str) -> str:
    match text.lower().split():
        case ["clear", name]:
            try:
                clear_cache(name)
            except KeyError:
                return "缓存不存在，请使用 /cache list 查看名称"
            return f"已清理本进程缓存：{name}"
        case ["list"]:
            return "本进程缓存：" + ("、".join(cache_stats()) or "无")
        case [] | ["stats"]:
            stats = cache_stats()
            size = sum(row["currsize"] for row in stats.values())
            hits = sum(row["hits"] for row in stats.values())
            misses = sum(row["misses"] for row in stats.values())
            rate = hits / (hits + misses) if hits + misses else 0.0
            lines = [
                f"本进程缓存：{size} 项，命中 {hits}，未命中 {misses}，命中率 {rate:.1%}"
            ]
            for name, row in stats.items():
                limit = row["maxsize"] if row["maxsize"] is not None else "∞"
                lines.append(
                    f"{name}  {row['currsize']}/{limit}  {row['hit_rate']:.1%}"
                )
            return "\n".join(lines)
        case _:
            return f"用法：/{USAGE}"


@cache_cmd.handle()
async def handle_cache(matcher: Matcher, args: Message = CommandArg()):
    await matcher.finish(cache_reply(args.extract_plain_text()))
