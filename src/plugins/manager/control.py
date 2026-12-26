import asyncio
import contextlib
import shutil
import time

from nonebot import get_driver, on_command
from nonebot.adapters.onebot.v11 import (
    GroupMessageEvent,
    Message,
    MessageEvent,
    MessageSegment,
)
from nonebot.matcher import Matcher
from nonebot.params import CommandArg
from nonebot_plugin_orm import get_session
from sqlalchemy import text

from litebot_utils import runtime
from litebot_utils.cache import cache_stats
from litebot_utils.config import ConfigManager
from litebot_utils.policy import change, disabled, prune_audit, recent, safe_mode
from litebot_utils.rule import is_global_admin
from litebot_utils.settings import read_settings, reload_settings, settings
from src.plugins.menu.models import MatcherData

from .rate import identity


def admin(name: str, usage: str, description: str):
    return on_command(
        name,
        permission=is_global_admin,
        state=MatcherData(
            rm_command=name,
            rm_name=description,
            rm_desc=description,
            rm_usage=f"{name} {usage}",
            rm_category="manager",
            rm_permission="global_admin",
        ).model_dump(),
    )


@admin("safe", "[on|off|status]", "管理安全模式").handle()
async def safety(event: MessageEvent, matcher: Matcher, args: Message = CommandArg()):
    value = args.extract_plain_text().strip().lower()
    if value in {"on", "off"}:
        await change(event.user_id, 0, "safe", value == "on")
        matcher.state["_audited"] = True
    elif value not in {"", "status"}:
        await matcher.finish("/safe on|off|status")
    label = "开启" if await safe_mode() else "关闭"
    await matcher.finish(
        f"安全模式：{label}"
        + ("（配置强制开启）" if settings().security.safe_mode else "")
    )


@admin("audit", "[数量|user ID|group ID]", "查看管理审计").handle()
async def audit_list(matcher: Matcher, args: Message = CommandArg()):
    match args.extract_plain_text().strip().split():
        case []:
            reply = await recent(10)
        case [n] if n.isascii() and n.isdecimal() and len(n) <= 2:
            reply = await recent(int(n))
        case [field, uid] if (
            field in {"group", "user"}
            and uid.isascii()
            and uid.isdecimal()
            and len(uid) <= 18
        ):
            reply = await recent(10, field, int(uid))
        case _:
            reply = "/audit [数量|user ID|group ID]"
    await matcher.finish(MessageSegment.text(reply))


@admin("config", "check|reload|status", "检查和重载配置").handle()
async def configuration(matcher: Matcher, args: Message = CommandArg()):
    action = args.extract_plain_text().strip()
    if action in {"check", "reload"}:
        try:
            await asyncio.to_thread(
                reload_settings if action == "reload" else read_settings
            )
        except (ValueError, OSError, TypeError, AttributeError):
            await matcher.finish("配置无效，保留上次有效配置")
        await matcher.finish("配置已重载" if action == "reload" else "配置有效")
    if action not in {"", "status"}:
        await matcher.finish("/config check|reload|status")
    await matcher.finish(
        f"网络：{settings().network.enabled} · 限流：{settings().rate_limit.enabled} · 安全模式：{await safe_mode()}"
    )


@admin("stats", "[today|7d|commands]", "命令调用统计").handle()
async def stats(matcher: Matcher, args: Message = CommandArg()):
    period = args.extract_plain_text().strip()
    if period not in {"", "today", "commands", "7d"}:
        await matcher.finish("/stats [today|7d|commands]")
    counts = runtime.totals(7 if period == "7d" else 1)
    await matcher.finish(
        MessageSegment.text(
            f"本进程 UTC 调用 {counts.total()} 次\n"
            + "\n".join(f"{n}: {c}" for n, c in counts.most_common(20))
        )
    )


@admin("errors", "[recent|错误编号]", "脱敏异常摘要").handle()
async def errors(matcher: Matcher, args: Message = CommandArg()):
    code = args.extract_plain_text().strip()
    rows = [
        f"{k} {name} ×{count}"
        for k, (name, count) in reversed(runtime.errors.items())
        if code in {"", "recent", k}
    ]
    await matcher.finish(MessageSegment.text("\n".join(rows[:10]) or "无匹配异常"))


@admin("health", "", "运行健康检查").handle()
async def health(matcher: Matcher):
    async with asyncio.timeout(5), get_session() as session:
        await session.execute(text("SELECT 1"))
    free = (await asyncio.to_thread(shutil.disk_usage, ".")).free
    await matcher.finish(
        f"数据库正常 · 缓存 {len(cache_stats())} 组 · 磁盘可用 {free / 2**30:.1f} GiB\n"
        + runtime.status_text(True)
    )


def available() -> dict[str, str]:
    from nonebot.matcher import matchers
    from nonebot.rule import CommandRule

    result = {}
    for group in matchers.values():
        for cls in group:
            if not (cls.module_name or "").startswith(
                (
                    "src.plugins.datafunc",
                    "src.plugins.crypto",
                    "src.plugins.misc",
                    "src.plugins.web",
                    "src.plugins.nonebot_plugin_mclib",
                )
            ):
                continue
            name, category, _ = identity(cls())
            if not name:
                continue
            result["category:" + category] = "category:" + category
            result[name] = name
            for rule in cls.rule.checkers:
                if isinstance(rule.call, CommandRule):
                    for parts in rule.call.cmds:
                        result[" ".join(parts).lower()] = name
    return result


async def tools(
    event: GroupMessageEvent, matcher: Matcher, args: Message = CommandArg()
):
    name = matcher.state["rm_command"]
    gid = event.group_id
    options = available()
    if name == "功能列表":
        off = await disabled(gid)
        await matcher.finish(
            MessageSegment.text(
                "可用项目："
                + "、".join(sorted(set(options.values())))
                + "\n已禁用："
                + ("、".join(sorted(off)) or "无")
            )
        )
    key = args.extract_plain_text().strip().lower().lstrip("/")
    if name.endswith("分类"):
        key = "category:" + key
    target = "*" if name == "重置功能" else options.get(key)
    if not target:
        await matcher.finish("未知工具或分类，请查看 /功能列表")
        return
    await change(event.user_id, gid, target, name.startswith("禁用"))
    matcher.state["_audited"] = True
    await matcher.finish(MessageSegment.text(f"已{name}：{target}"))


for command in ("功能列表", "禁用", "启用", "禁用分类", "启用分类", "重置功能"):
    on_command(
        command,
        state=MatcherData(
            rm_name=command,
            rm_command=command,
            rm_desc="本群工具开关",
            rm_usage=command,
            rm_permission="group_admin",
            rm_category="group",
        ).model_dump(),
    ).handle()(tools)


async def monitor():
    last_prune = float("-inf")
    while True:
        start = time.monotonic()
        await asyncio.sleep(2)
        runtime.loop_delay = max(0, (time.monotonic() - start - 2) * 1000)
        if start - last_prune > 86400:
            last_prune = start
            await prune_audit()


_task: asyncio.Task | None = None


@get_driver().on_startup
async def start():
    global _task
    ConfigManager.instance().start()
    _task = asyncio.create_task(monitor())


@get_driver().on_shutdown
async def stop():
    for task in (_task, ConfigManager.instance()._watch_task):
        if task:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
