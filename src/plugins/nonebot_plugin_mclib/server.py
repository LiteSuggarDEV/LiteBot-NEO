import re

from async_lru import alru_cache
from mcstatus.responses import BedrockStatusResponse, JavaStatusResponse
from nonebot import on_command
from nonebot.adapters.onebot.v11 import Message, MessageSegment
from nonebot.params import CommandArg

from litebot_utils.cache import register_cache
from litebot_utils.network import minecraft
from src.plugins.menu.models import MatcherData

java_status = on_command(
    "mc_java",
    aliases={"mcjava", "mc_java_status", "java服务器"},
    state=MatcherData(
        rm_network=True,
        rm_category="minecraft",
        rm_max_length=260,
        rm_name="我的世界java服务器查询",
        rm_desc="获取一个Java版服务器状态",
        rm_usage="mc_java <server_address>",
    ).model_dump(),
)
be_status = on_command(
    "mc_be",
    aliases={"mcbedrock", "mc_bedrock_status", "bedrock服务器"},
    state=MatcherData(
        rm_network=True,
        rm_category="minecraft",
        rm_max_length=260,
        rm_name="我的世界基岩版服务器查询",
        rm_desc="获取一个基岩版服务器状态",
        rm_usage="mc_be <server_address>",
    ).model_dump(),
)


def format_be_status_message(
    address: str, status_response: BedrockStatusResponse
) -> str:
    # 正则过滤motd的颜色字符和多余的空格
    motd = re.sub(
        r"\n\s*",
        "\n",
        re.sub(
            r"§[0-9a-fk-or]",
            "",
            status_response.motd.to_minecraft(),
            flags=re.IGNORECASE,
        ),
    )
    return (
        "成功获取到服务器信息！\n"
        + f"服务器地址：{address}\n"
        + f"服务器版本/信息：{status_response.version}\n"
        + f"延迟：{int(status_response.latency)}ms\n"
        + f"地图名称：{status_response.map_name}\n"
        + f"游戏模式：{status_response.gamemode}\n"
        + f"玩家数：{status_response.players.online}/{status_response.players.max}\n"
        + f"MOTD: {motd}\n"
    )


def format_status_message(
    address: str, ip: str, status_response: JavaStatusResponse
) -> str:
    # 正则过滤motd的颜色字符和多余的空格
    motd = re.sub(
        r"\n\s*",
        "\n",
        re.sub(
            r"§[0-9a-fk-or]",
            "",
            status_response.motd.to_minecraft(),
            flags=re.IGNORECASE,
        ),
    )
    return (
        "成功获取到服务器信息！\n"
        + f"服务器地址：{address}\n"
        + f"服务器IP：{ip}\n"
        + f"服务器延迟：{status_response.latency}ms\n"
        + f"服务器协议版本：{status_response.version.protocol}\n"
        + f"服务端版本/信息：{status_response.version.name}\n"
        + f"玩家数：{status_response.players.online}/{status_response.players.max}\n"
        + f"MOTD: {motd}"
    )


@alru_cache(maxsize=256, ttl=15)
async def summary(location: str, bedrock: bool) -> str:
    if bedrock:
        status = await minecraft.bedrock_status(location)
        return format_be_status_message(location, status)[:4096]
    ip, java = await minecraft.java_status(location)
    return format_status_message(location, ip, java)[:4096]


register_cache("minecraft", summary)


@java_status.handle()
async def _(args: Message = CommandArg()):
    location = args.extract_plain_text().strip()
    if not location:
        await java_status.finish("请输入地址！")
    try:
        text = await summary(location, False)
    except Exception:
        text = "获取失败，请检查公网服务器地址或稍后再试。"
    await java_status.finish(MessageSegment.text(text[:4096]))


@be_status.handle()
async def _(args: Message = CommandArg()):
    location = args.extract_plain_text().strip()
    if not location:
        await be_status.finish("请输入地址！")
    try:
        text = await summary(location, True)
    except Exception:
        text = "获取失败，请检查公网服务器地址或稍后再试。"
    await be_status.finish(MessageSegment.text(text[:4096]))
