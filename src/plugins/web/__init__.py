from nonebot.plugin import PluginMetadata

from litebot_utils.network import lifecycle as _lifecycle  # noqa: F401

from . import nslookup, whois

__plugin_meta__ = PluginMetadata(
    name="Web功能插件插件",
    description="Web功能插件插件",
    usage="Web功能插件",
    type="application",
)

__all__ = [
    "nslookup",
    "whois",
]
