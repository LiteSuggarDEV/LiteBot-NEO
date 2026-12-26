from nonebot import get_driver
from nonebot.adapters.onebot.v11 import Bot, GroupMessageEvent, MessageEvent

from .rule import check_global_admin, is_sub_admin

LEVELS = {
    "everyone": 0,
    "sub_admin": 10,
    "group_admin": 20,
    "group_owner": 30,
    "global_admin": 50,
    "superuser": 100,
}


async def role(bot: Bot, event: MessageEvent) -> int:
    if str(event.user_id) in get_driver().config.superusers:
        return 100
    if await check_global_admin(event.user_id):
        return 50
    if isinstance(event, GroupMessageEvent):
        if event.sender.role == "owner":
            return 30
        if event.sender.role == "admin":
            return 20
        if await is_sub_admin(event.group_id, event.user_id):
            return 10
    return 0
