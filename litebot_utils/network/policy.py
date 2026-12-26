import asyncio
import re
from contextlib import asynccontextmanager
from ipaddress import IPv4Address, IPv6Address, ip_address, ip_network

from litebot_utils.settings import settings


class NetworkError(Exception):
    """可预期的网络或策略错误，外部数据不作为提示返回。"""


def domain_name(value: str, *, service: bool = False) -> str:
    if not value or len(value) > 254 or any(c.isspace() for c in value):
        raise ValueError("域名格式错误")
    host = value.encode("idna").decode("ascii").lower().removesuffix(".")
    labels = host.split(".")
    if service and len(labels) >= 4 and labels[1] in {"_tcp", "_udp"}:
        if not re.fullmatch(r"_[a-z0-9-]{1,62}", labels[0]):
            raise ValueError("服务名格式错误")
        labels = labels[2:]
    if (
        len(host) > 253
        or len(labels) < 2
        or labels[-1]
        in {"localhost", "local", "internal", "lan", "home", "arpa", "onion"}
        or not re.fullmatch(r"[a-z]{2,63}|xn--[a-z0-9-]+", labels[-1])
        or any(
            not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
            for label in labels
        )
    ):
        raise ValueError("域名格式错误")
    return host


# 除 is_global 外，排除组播、过渡隧道、协议保留和平台服务地址。
_SPECIAL = tuple(
    ip_network(n)
    for n in (
        "192.0.0.0/24",
        "192.88.99.0/24",
        "168.63.129.16/32",
        "2001::/23",
        "2002::/16",
        "3fff::/20",
    )
)
_UNICAST = ip_network("2000::/3")


def public_ip(value: str) -> IPv4Address | IPv6Address:
    ip = ip_address(value)
    if (
        "%" in value
        or not ip.is_global
        or ip.is_multicast
        or ip.is_reserved
        or (isinstance(ip, IPv6Address) and ip not in _UNICAST)
        or any(ip in net for net in _SPECIAL)
    ):
        raise NetworkError("仅允许公网地址")
    return ip


_slots: dict[str, tuple[int, asyncio.Semaphore]] = {}


@asynccontextmanager
async def network_slot(kind: str):
    config = settings().network
    if not config.enabled:
        raise NetworkError("网络功能已关闭")
    # DNS 独立限流，避免持有 HTTP/MC 槽位时递归等待同一信号量。
    limit = max(1, config.max_concurrency)
    if kind not in _slots or _slots[kind][0] != limit:
        _slots[kind] = limit, asyncio.Semaphore(limit)
    async with asyncio.timeout(config.timeout), _slots[kind][1]:
        yield config
