from nonebot import on_command
from nonebot.adapters.onebot.v11 import Message, MessageSegment
from nonebot.matcher import Matcher
from nonebot.params import CommandArg

from litebot_utils.network.minecraft import get_uuid, player_image
from src.plugins.menu.models import MatcherData

mc_body = on_command(
    "mc_body",
    aliases={"MC_BODY"},
    priority=10,
    block=True,
    state=MatcherData(
        rm_network=True,
        rm_category="minecraft",
        rm_max_length=16,
        rm_image=True,
        rm_name="mc皮肤渲染图",
        rm_desc="获取一个正版玩家的皮肤渲染图",
        rm_usage="mc_body <player_name>",
    ).model_dump(),
)
mc_uuid = on_command(
    "mc_uuid",
    aliases={"MC_UUID", "mc_UUID", "MC_uuid"},
    priority=10,
    block=True,
    state=MatcherData(
        rm_network=True,
        rm_category="minecraft",
        rm_max_length=16,
        rm_name="mc-uuid获取",
        rm_desc="获取一个正版玩家的uuid",
        rm_usage="mc_uuid <player_name>",
    ).model_dump(),
)
mc_avatar = on_command(
    "mc_avatar",
    priority=10,
    block=True,
    state=MatcherData(
        rm_network=True,
        rm_category="minecraft",
        rm_max_length=16,
        rm_image=True,
        rm_name="mc皮肤头像渲染图",
        rm_desc="获取一个正版玩家的皮肤头像渲染图",
        rm_usage="mc_avatar <player_name>",
    ).model_dump(),
)
mc_skin = on_command(
    "mc_skin",
    priority=10,
    block=True,
    state=MatcherData(
        rm_network=True,
        rm_category="minecraft",
        rm_max_length=16,
        rm_image=True,
        rm_name="mc皮肤",
        rm_desc="获取一个正版玩家的皮肤",
        rm_usage="mc_skin <player_name>",
    ).model_dump(),
)


def _bind(command: type[Matcher], kind: str) -> None:
    @command.handle()
    async def handle(matcher: Matcher, args: Message = CommandArg()):
        name = args.extract_plain_text().strip()
        try:
            uuid = await get_uuid(name)
            if not uuid:
                result = MessageSegment.text("没有这个玩家！")
            elif kind == "uuid":
                result = MessageSegment.text(f"{name}的UUID是{uuid}")
            else:
                result = MessageSegment.image(await player_image(uuid, kind))
        except Exception:
            result = MessageSegment.text("查询失败，请检查玩家名或稍后再试。")
        await matcher.finish(result)


_bind(mc_avatar, "avatar")
_bind(mc_uuid, "uuid")
_bind(mc_body, "body")
_bind(mc_skin, "skin")
