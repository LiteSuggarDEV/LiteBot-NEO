import time

from nonebot.adapters.onebot.v11 import Bot, MessageEvent
from nonebot.exception import IgnoredException
from nonebot.matcher import Matcher
from nonebot.message import run_postprocessor, run_preprocessor
from nonebot.rule import CommandRule, FullmatchRule, ShellCommandRule

from litebot_utils import runtime
from litebot_utils.access import LEVELS, role
from litebot_utils.policy import audit, disabled, safe_mode
from litebot_utils.settings import settings

limiter = runtime.Limiter()


def identity(matcher: Matcher) -> tuple[str, str, str]:
    state = matcher.state
    module = matcher.module_name or ""
    plugin = (
        module.split(".")[2]
        if module.startswith("src.plugins.")
        else module.split(".")[0]
    )
    rules = [item.call for item in matcher.rule.checkers]
    commands = next(
        (r.cmds for r in rules if isinstance(r, CommandRule | ShellCommandRule)), ()
    )
    if not commands and not any(isinstance(r, FullmatchRule) for r in rules):
        return "", "", ""
    # NoneBot stores aliases in a set: never persist commands[0] as a policy key.
    names = sorted(" ".join(parts).lower() for parts in commands)
    usage = (state.get("rm_usage") or "").strip().lstrip("/").lower().split()
    default = (
        usage[0]
        if usage and usage[0] in names
        else names[0]
        if names
        else state.get("rm_name")
    )
    command = state.get("rm_command") or default
    category = state.get("rm_category") or {
        "web": "network",
        "nonebot_plugin_mclib": "minecraft",
        "datafunc": "data",
    }.get(plugin, plugin)
    network = state.get("rm_network") or plugin in {"web", "nonebot_plugin_mclib"}
    image = state.get("rm_image") or plugin in {"menu", "LiteBot"}
    return (
        (command or "").lower(),
        category.lower(),
        "network" if network else "image" if image else "text",
    )


@run_preprocessor
async def run(matcher: Matcher, event: MessageEvent, bot: Bot):
    name, category, kind = identity(matcher)
    if not name:
        return
    state = matcher.state
    uid, gid = event.user_id, getattr(event, "group_id", 0)
    permission = state.get("rm_permission")
    if (
        permission
        and permission != "everyone"
        and await role(bot, event) < LEVELS.get(permission, 101)
    ):
        raise IgnoredException("permission")
    control = category in {"manager", "group", "management"} or name in {
        "switch",
        "safe",
        "config",
        "功能列表",
        "重置功能",
        "启用",
        "启用分类",
    }
    safe = await safe_mode()
    if safe and name in {"menu", "help", "search", "status"}:
        kind = "text"
        state["_plain_only"] = True
    if delay := limiter.check(
        uid, gid, name, kind, safe, state.get("rm_cooldown") or 0
    ):
        if not limiter.take(("notice", gid or uid), 1, 10):
            await matcher.send(f"操作频繁，请在 {delay} 秒后重试")
        raise IgnoredException("rate limited")
    if not control:
        if gid:
            blocked = await disabled(gid)
            if name in blocked or "category:" + category in blocked:
                raise IgnoredException("disabled")
        if runtime.paused.get(name, 0) > time.monotonic():
            await matcher.send("该工具暂时不可用，请稍后重试")
            raise IgnoredException("circuit open")
    if (safe and kind != "text") or (
        kind == "network" and not settings().network.enabled
    ):
        await matcher.send("当前策略已暂停此工具")
        raise IgnoredException("safe mode")
    limit = state.get("rm_max_length") or settings().security.max_input_length
    if len(event.get_plaintext()) > limit + len(name) + 2:
        await matcher.send(f"输入过长，最多 {limit} 字符")
        raise IgnoredException("length")
    state["_telemetry"] = (name, time.monotonic(), control)


@run_postprocessor
async def after(matcher: Matcher, event: MessageEvent, exception: Exception | None):
    if not (entry := matcher.state.get("_telemetry")):
        return
    name, start, control = entry
    code = runtime.record_command(name, start, exception)
    if control and not matcher.state.get("_audited"):
        await audit(
            event.user_id, getattr(event, "group_id", 0), name, exception is None
        )
    if code:
        await matcher.send(f"处理失败，请稍后重试。错误编号：{code}")
