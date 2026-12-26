from async_lru import alru_cache
from nonebot import on_command
from nonebot.adapters.onebot.v11 import Message
from nonebot.matcher import Matcher
from nonebot.params import CommandArg

from litebot_utils.cache import register_cache
from litebot_utils.network.http import get_json
from litebot_utils.network.policy import domain_name
from src.plugins.menu.models import MatcherData

from .utils import result_message


@alru_cache(maxsize=512, ttl=21600)
async def lookup(host: str) -> str:
    data = await get_json("whois", "/api/whois", {"domain": host})
    info = data.get("data") or {}
    servers = info.get("DNS Serve")
    if data.get("code") != 200 or not servers:
        text = "查询失败，未找到域名信息。"
    else:
        if isinstance(servers, list):
            servers = ", ".join(servers[:30])
        text = (
            f"域名：{info.get('Domain Name') or host}\n"
            f"注册人：{info.get('Registrant') or '未知'}\n"
            f"注册人邮箱：{info.get('Registrant Contact Email') or '未知'}\n"
            f"注册时间：{info.get('Registration Time') or '未知'}\n"
            f"注册商URL：{info.get('Registrar URL') or '未知'}\n"
            f"到期时间：{info.get('Expiration Time') or '未知'}\n"
            f"DNS服务器：{servers}\n"
            f"注册商：{info.get('Sponsoring Registrar') or '未知'}\n"
            f"域名状态：{info.get('domain_status') or '未知'}"
        )
    return text[:4096]


register_cache("whois", lookup)


@on_command(
    "whois",
    aliases={"WHOIS"},
    state=MatcherData(
        rm_network=True,
        rm_category="network",
        rm_max_length=254,
        rm_name="whois",
        rm_desc="域名WHOIS查询",
        rm_usage="whois <top_domain>",
    ).model_dump(),
).handle()
async def whois_runner(matcher: Matcher, args: Message = CommandArg()):
    try:
        host = domain_name(args.extract_plain_text().strip())
    except ValueError:
        await matcher.finish("请输入有效的注册域名")
    try:
        text = await lookup(host)
    except Exception:
        text = "查询失败，请稍后再试"
    await matcher.finish(result_message(text))
