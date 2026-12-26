import asyncio

from nonebot import on_command
from nonebot.adapters.onebot.v11 import (
    Bot,
    GroupMessageEvent,
    Message,
    MessageEvent,
    MessageSegment,
)
from nonebot.matcher import Matcher
from nonebot.params import Command, CommandArg

from .manager import menu_manager, menu_view
from .models import MatcherData
from .utils import card_message, local_page, parse_page


@on_command(
    "page",
    aliases={"页面"},
    state=MatcherData(
        rm_name="page",
        rm_desc="查看本地静态页面",
        rm_usage="page <name|list> [--page N]",
        rm_image=True,
    ).model_dump(),
).handle()
async def handle_page(matcher: Matcher, args: Message = CommandArg()):
    try:
        name, page = parse_page(args.extract_plain_text().strip())
        name = name or "list"
        lines = await asyncio.to_thread(local_page, name)
    except (OSError, UnicodeError):
        await matcher.finish("页面读取失败，请检查本地文件与 UTF-8 编码")
    except ValueError as exc:
        await matcher.finish(MessageSegment.text(str(exc)))
    await matcher.finish(
        await card_message("可用页面" if name == "list" else name, lines, page)
    )


@on_command(
    "menu",
    aliases={"菜单"},
    state=MatcherData(
        rm_name="菜单",
        rm_desc="查看工具分类",
        rm_usage="menu [分类或编号] [--page N]",
        rm_image=True,
    ).model_dump(),
).handle()
@on_command(
    "help",
    aliases={"帮助"},
    state=MatcherData(
        rm_name="帮助", rm_desc="查看命令用法", rm_usage="help [命令]", rm_image=True
    ).model_dump(),
).handle()
@on_command(
    "search",
    aliases={"搜索"},
    state=MatcherData(
        rm_name="搜索",
        rm_desc="搜索可用工具",
        rm_usage="search <关键词> [--page N]",
        rm_image=True,
    ).model_dump(),
).handle()
async def show_menu(
    matcher: Matcher,
    bot: Bot,
    event: MessageEvent,
    command: tuple[str, ...] = Command(),
    args: Message = CommandArg(),
):
    from litebot_utils.access import role
    from litebot_utils.policy import disabled
    from litebot_utils.settings import settings

    try:
        arg, page = parse_page(args.extract_plain_text().strip())
    except ValueError as exc:
        await matcher.finish(MessageSegment.text(str(exc)))
    mode = {"菜单": "menu", "搜索": "search", "帮助": "help"}.get(
        command[0], command[0]
    )
    plain = matcher.state.get("_plain_only", False)
    items = menu_manager.visible(
        await role(bot, event),
        group=isinstance(event, GroupMessageEvent),
        blocked=await disabled(event.group_id)
        if isinstance(event, GroupMessageEvent)
        else frozenset(),
        network=settings().network.enabled and not plain,
    )
    if not settings().misc.enabled:
        items = [
            it
            for it in items
            if it.rm_category not in {"misc", "steg"} or it.command == "misc"
        ]
    if plain:
        items = [
            it
            for it in items
            if not it.rm_image or it.command in {"menu", "help", "search", "status"}
        ]
    title, lines = menu_view(items, mode, arg)
    await matcher.finish(await card_message(title, lines, page, plain=plain))
