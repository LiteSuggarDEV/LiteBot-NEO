import asyncio

from nonebot import on_command
from nonebot.adapters.onebot.v11 import Message
from nonebot.matcher import Matcher
from nonebot.params import CommandArg

from litebot_utils.network.dns import RECORDS, lookup
from litebot_utils.network.policy import domain_name
from src.plugins.menu.models import MatcherData

from .utils import result_message


async def _record(domain: str, kind: str) -> str:
    try:
        result = await lookup(domain, kind)
    except Exception:
        return f"{kind}：查询失败或超时"
    if result.error:
        return f"{kind}：{result.error}"
    return f"{kind} (TTL {result.ttl}s)：" + ", ".join(result.records)


@on_command(
    "nslookup",
    aliases={"ns", "nsl", "dns"},
    state=MatcherData(
        rm_network=True,
        rm_category="network",
        rm_max_length=270,
        rm_aliases=("nslookup", "ns", "nsl"),
        rm_name="nslookup",
        rm_desc="域名记录查询",
        rm_usage="dns <域名> [A|AAAA|CNAME|MX|NS|TXT|SOA|SRV|ALL]",
    ).model_dump(),
).handle()
async def nslookup_runner(matcher: Matcher, args: Message = CommandArg()):
    parts = args.extract_plain_text().strip().split(maxsplit=1)
    kind = parts[1].upper() if len(parts) == 2 else "ALL"
    if not parts or kind not in (*RECORDS, "ALL"):
        await matcher.finish("用法：/dns <域名> [A|AAAA|CNAME|MX|NS|TXT|SOA|SRV|ALL]")
    try:
        host = domain_name(parts[0], service=kind == "SRV")
    except ValueError:
        await matcher.finish("域名格式错误")
    kinds = RECORDS if kind == "ALL" else (kind,)
    records = await asyncio.gather(*(_record(host, record) for record in kinds))
    await matcher.finish(result_message(f"域名：{host}\n" + "\n".join(records)))
