from dataclasses import dataclass, field

import nonebot
from nonebot import get_driver, logger
from nonebot.rule import CommandRule
from pydantic import ValidationError

from litebot_utils.cache import register_cache
from litebot_utils.render import render_cache

from .models import MatcherData, PluginData

register_cache("menu", render_cache)

CATEGORIES = {
    "data": "数据处理",
    "crypto": "古典密码与编码",
    "misc": "文件与音频分析",
    "steg": "图层与图像分析",
    "dev": "开发工具",
    "network": "网络信息",
    "calc": "数值计算",
    "image": "图片处理",
    "minecraft": "Minecraft",
    "group": "群组管理",
    "manager": "系统管理",
    "system": "机器人与帮助",
}
PLUGIN_CATEGORIES = {
    "datafunc": "data",
    "devtools": "dev",
    "nettools": "network",
    "web": "network",
    "calctools": "calc",
    "imagetools": "image",
    "nonebot_plugin_mclib": "minecraft",
    "menu": "system",
    "litebot": "system",
}


def enrich(item: MatcherData, plugin: str, aliases: set[str]) -> MatcherData:
    """Infer missing metadata for legacy plugins without modifying matcher state."""
    category = item.rm_category or PLUGIN_CATEGORIES.get(plugin, plugin)
    permission = item.rm_permission or {
        "manager": "global_admin",
        "group": "sub_admin",
    }.get(plugin, "everyone")
    names = set(item.rm_aliases) | aliases
    names.discard(item.command)
    return item.model_copy(
        update={
            "rm_category": category,
            "rm_permission": permission,
            "rm_aliases": tuple(sorted(names)),
        }
    )


def help_lines(item: MatcherData) -> tuple[str, ...]:
    lines = [item.rm_desc, f"用法：{item.rm_usage or item.command}"]
    if item.rm_aliases:
        lines.append("别名：" + "、".join(item.rm_aliases))
    if item.rm_related:
        lines.append(f"所属：{item.rm_related}")
    if item.rm_support_reply:
        lines.append("可引用消息使用")
    if item.rm_network:
        lines.append("需要网络连接")
    if item.rm_cooldown:
        lines.append(f"冷却：{item.rm_cooldown:g} 秒")
    if item.rm_max_length:
        lines.append(f"输入上限：{item.rm_max_length} 字符")
    lines.extend(f"示例：{example}" for example in item.rm_examples)
    return tuple(lines)


def menu_view(
    items: list[MatcherData], mode: str, query: str
) -> tuple[str, tuple[str, ...]]:
    """Only accept already-authorized entries; never expose counts of hidden items."""
    categories: dict[str, list[MatcherData]] = {}
    for item in sorted(items, key=lambda x: (x.command.casefold(), x.rm_name)):
        categories.setdefault(item.rm_category or "system", []).append(item)
    ordered = [k for k in CATEGORIES if k in categories] + sorted(
        categories.keys() - CATEGORIES.keys()
    )
    key = query.lstrip("/").casefold()
    if not key and mode != "search":
        rows = [
            f"{i:02}    {CATEGORIES.get(k, k)}    ·    {len(categories[k])}"
            for i, k in enumerate(ordered, 1)
        ]
        rows += [
            "",
            "/menu 1   分类详情",
            "/help 命令   使用说明",
            "/search 关键词   搜索工具",
        ]
        return "工具目录", tuple(rows)
    if mode == "menu":
        for i, category in enumerate(ordered, 1):
            label = CATEGORIES.get(category, category)
            if key in {str(i), f"{i:02}", category.casefold(), label.casefold()}:
                return label, tuple(
                    f"/{item.command}   {item.rm_desc}" for item in categories[category]
                )
    if mode == "search" and not key:
        return "搜索工具", ("用法：/search 关键词",)
    results = []
    for item in items:
        names = (item.command, item.rm_name, *item.rm_aliases)
        if mode != "search" and any(key == name.casefold() for name in names):
            return f"/{item.command}", help_lines(item)
        fields = (*names, item.rm_desc, item.rm_usage or "", item.rm_related or "")
        if mode == "search" and any(key in value.casefold() for value in fields):
            results.append(f"/{item.command}   {item.rm_desc}")
    return "搜索结果", tuple(sorted(results)) or ("未找到可用命令或分类",)


@dataclass
class MenuManager:
    plugins: list[PluginData] = field(default_factory=list)

    def load_menus(self) -> None:
        self.plugins.clear()
        for plugin in sorted(nonebot.get_loaded_plugins(), key=lambda p: p.module_name):
            name = plugin.module_name.rsplit(".", 1)[-1].lower()
            entries = []
            for matcher in plugin.matcher:
                state = matcher._default_state
                if not state or "rm_name" not in state:
                    continue
                try:
                    item = MatcherData.model_validate(state)
                except ValidationError:
                    logger.warning(f"忽略无效菜单项：{name}")
                    continue
                aliases = {
                    ".".join(cmd)
                    for check in matcher.rule.checkers
                    if isinstance(check.call, CommandRule)
                    for cmd in check.call.cmds
                }
                entries.append(enrich(item, name, aliases))
            if entries:
                self.plugins.append(PluginData(entries, plugin.metadata))

    def visible(
        self,
        level: int,
        *,
        group: bool,
        blocked: frozenset[str] = frozenset(),
        network: bool = True,
    ) -> list[MatcherData]:
        from litebot_utils.access import LEVELS

        return [
            item
            for plugin in self.plugins
            for item in plugin.matchers
            if not item.rm_hidden
            and (group or item.rm_category != "group")
            and (network or not item.rm_network)
            and (
                item.rm_category in {"group", "manager", "management"}
                or (
                    item.command.lower() not in blocked
                    and "category:" + (item.rm_category or "").lower() not in blocked
                )
            )
            and level >= LEVELS.get(item.rm_permission or "everyone", 101)
        ]


menu_manager = MenuManager()
menu_mamager = menu_manager  # Historical public spelling.


@get_driver().on_startup
async def load_menus():
    menu_manager.load_menus()
