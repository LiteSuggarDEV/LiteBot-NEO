import asyncio

from async_lru import alru_cache
from nonebot import on_command
from nonebot.adapters.onebot.v11 import Bot, Message, MessageEvent
from nonebot.matcher import Matcher
from nonebot.params import CommandArg

from litebot_utils.cache import register_cache
from src.plugins.menu.models import MatcherData
from src.plugins.menu.utils import card_message


@alru_cache(maxsize=2, ttl=5)
async def _status_lines(detail: bool) -> tuple[str, ...]:
    from litebot_utils.runtime import status_text

    text = await asyncio.to_thread(status_text, detail)
    return tuple(text.splitlines())


register_cache("status", _status_lines)


@on_command(
    "status",
    aliases={"状态", "info"},
    block=True,
    state=MatcherData(
        rm_name="LiteBot状态查询",
        rm_usage="status",
        rm_desc="查询 LiteBot 的运行状态",
        rm_image=True,
    ).model_dump(),
).handle()
async def status(
    matcher: Matcher, bot: Bot, event: MessageEvent, args: Message = CommandArg()
):
    from litebot_utils.access import LEVELS, role

    arg = args.extract_plain_text().strip()
    if arg not in {"", "detail"}:
        await matcher.finish("用法：/status")
    detail = arg == "detail"
    if detail and await role(bot, event) < LEVELS["global_admin"]:
        await matcher.finish("权限不足")
    lines = await _status_lines(detail)
    await matcher.finish(
        await card_message(
            "系统监控" if detail else "运行状态",
            lines,
            plain=matcher.state.get("_plain_only", False),
        )
    )
