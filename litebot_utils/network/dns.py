import asyncio
from collections import OrderedDict
from dataclasses import dataclass
from ipaddress import ip_address
from time import monotonic, time

import dns.asyncresolver
import dns.exception
import dns.resolver

from litebot_utils.cache import register_cache

from .policy import NetworkError, domain_name, network_slot, public_ip

RECORDS = ("A", "AAAA", "CNAME", "MX", "NS", "TXT", "SOA", "SRV")


@dataclass(frozen=True)
class Result:
    records: tuple[str, ...]
    expires: float
    error: str = ""

    @property
    def ttl(self) -> int:
        return max(0, int(self.expires - monotonic()))


class DNSCache:
    def __init__(self, capacity: int = 2048):
        self.capacity = capacity
        self.data: OrderedDict[tuple[str, str], Result] = OrderedDict()
        self.hits = self.misses = 0
        self.locks = [asyncio.Lock() for _ in range(64)]

    def clear(self):
        self.data.clear()
        self.hits = self.misses = 0

    def info(self):
        return {
            "hits": self.hits,
            "misses": self.misses,
            "currsize": len(self.data),
            "maxsize": self.capacity,
        }

    async def query(self, host: str, kind: str) -> Result:
        key = host, kind
        async with (
            network_slot("dns") as config,
            self.locks[hash(key) % len(self.locks)],
        ):
            cached = self.data.get(key)
            if cached and cached.expires > monotonic():
                self.hits += 1
                self.data.move_to_end(key)
                return cached
            self.data.pop(key, None)
            self.misses += 1
            try:
                answer = await dns.asyncresolver.resolve(
                    host + ".",
                    kind,
                    search=False,
                    lifetime=min(5, config.timeout),
                    raise_on_no_answer=False,
                )
            except dns.resolver.NXDOMAIN:
                return Result((), 0, "域名不存在")
            except dns.exception.DNSException as exc:
                raise NetworkError("DNS 查询失败") from exc
            # expiration 已包含 CNAME 链最短 TTL，使用单调时钟避免系统校时的影响。
            ttl = max(0, min(86400, answer.expiration - time()))
            values = tuple(record.to_text() for record in answer)
            result = Result(values, monotonic() + ttl, "" if values else "无此记录")
            if ttl and sum(map(len, values)) < 8192:
                self.data[key] = result
                if len(self.data) > self.capacity:
                    self.data.popitem(last=False)
            return result


_cache = DNSCache()
register_cache("dns", info=_cache.info, clear=_cache.clear)


async def lookup(host: str, kind: str) -> Result:
    kind = kind.upper()
    if kind not in RECORDS:
        raise ValueError("不支持的记录类型")
    return await _cache.query(domain_name(host, service=kind == "SRV"), kind)


async def public_addresses(host: str) -> tuple[str, ...]:
    try:
        ip_address(host)
    except ValueError:
        a, aaaa = await asyncio.gather(lookup(host, "A"), lookup(host, "AAAA"))
        records = a.records + aaaa.records
        if not records:
            raise NetworkError("无可用地址")
    else:
        records = (host,)
    # 混合地址也整体拒绝。调用方只连接这里返回的数字 IP，不再解析原始域名。
    return tuple(str(public_ip(record)) for record in records)
