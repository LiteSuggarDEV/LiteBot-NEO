import asyncio
import json
import socket
from ipaddress import ip_address
from typing import Any

import aiohttp
from aiohttp.abc import AbstractResolver

from .dns import public_addresses
from .policy import NetworkError, network_slot

_SERVICES = {
    "whois": "v2.xxapi.cn",
    "player": "api.mojang.com",
    "profile": "sessionserver.mojang.com",
    "skin": "textures.minecraft.net",
    "render": "crafatar.com",
}


# Only signed URLs supplied by the OneBot attachment adapter, never chat text.
_ATTACHMENT_HOSTS = frozenset(
    {
        "multimedia.nt.qq.com",
        "gchat.qpic.cn",
        "c2cpicdw.qpic.cn",
        "grouptalk.c2c.qq.com",
        "filetransfer.qq.com",
    }
)


class PublicResolver(AbstractResolver):
    async def resolve(self, host: str, port: int = 0, family: int = socket.AF_UNSPEC):
        if (
            host not in _SERVICES.values() and host not in _ATTACHMENT_HOSTS
        ) or port != 443:
            raise NetworkError("目标不允许")
        results = []
        for addr in await public_addresses(host):
            af = socket.AF_INET if ip_address(addr).version == 4 else socket.AF_INET6
            if family in (socket.AF_UNSPEC, af):
                results.append(
                    {
                        "hostname": host,
                        "host": addr,
                        "port": port,
                        "family": af,
                        "proto": socket.IPPROTO_TCP,
                        "flags": socket.AI_NUMERICHOST,
                    }
                )
        if not results:
            raise NetworkError("无可用地址")
        return results

    async def close(self):
        pass


_session: aiohttp.ClientSession | None = None


def _client() -> aiohttp.ClientSession:
    global _session
    if _session is None or _session.closed:
        connector = aiohttp.TCPConnector(
            resolver=PublicResolver(), use_dns_cache=False, limit_per_host=5
        )
        _session = aiohttp.ClientSession(
            connector=connector,
            cookie_jar=aiohttp.DummyCookieJar(),
            trust_env=False,
            auto_decompress=False,
            headers={"Accept-Encoding": "identity", "User-Agent": "LiteBot-NEO"},
        )
    return _session


async def close_http() -> None:
    global _session
    if _session is not None:
        await _session.close()
        _session = None


async def _get(
    service: str, path: str, params: dict[str, str] | None, *, image: bool
) -> bytes:
    if service not in _SERVICES or not path.startswith("/") or path.startswith("//"):
        raise NetworkError("接口不允许")
    url = f"https://{_SERVICES[service]}{path}"
    async with network_slot("outbound") as config:
        timeout = aiohttp.ClientTimeout(
            total=config.timeout, connect=config.connect_timeout
        )
        # Retry transient GET failures only, within the original network_slot deadline.
        for attempt in range(3):
            if attempt:
                await asyncio.sleep(0.1 * attempt)
            try:
                async with _client().get(
                    url, params=params, timeout=timeout, allow_redirects=False
                ) as response:
                    if response.status in {502, 503, 504} and attempt < 2:
                        continue
                    if response.status in (204, 404) and service == "player":
                        return b"{}"
                    if (
                        response.status != 200
                        or response.headers.get("Content-Encoding", "identity")
                        != "identity"
                    ):
                        raise NetworkError("上游响应异常")
                    limit = config.max_response_size
                    if (response.content_length or 0) > limit:
                        raise NetworkError("响应过大")
                    if image and response.content_type != "image/png":
                        raise NetworkError("图片格式错误")
                    data = bytearray()
                    async for chunk in response.content.iter_chunked(16384):
                        if len(data) + len(chunk) > limit:
                            raise NetworkError("响应过大")
                        data.extend(chunk)
                    return bytes(data)
            except (
                aiohttp.ServerDisconnectedError,
                aiohttp.ClientConnectionResetError,
            ):
                if attempt == 2:
                    raise
        raise NetworkError("上游不可用")


async def attachment(url: str, limit: int) -> bytes:
    from yarl import URL

    if not 1 <= len(url) <= 8192 or any(
        c.isspace() or ord(c) < 32 or c == chr(92) for c in url
    ):
        raise NetworkError("附件地址无效")
    target = URL(url, encoded=True)
    if (
        target.scheme != "https"
        or target.raw_host not in _ATTACHMENT_HOSTS
        or target.port != 443
        or target.user is not None
        or target.fragment
    ):
        raise NetworkError("附件来源不受支持")
    async with network_slot("outbound") as config:
        timeout = aiohttp.ClientTimeout(
            total=config.timeout, connect=config.connect_timeout
        )
        async with _client().get(
            target, timeout=timeout, allow_redirects=False
        ) as response:
            if (
                response.status != 200
                or (response.content_length or 0) > limit
                or response.headers.get("Content-Encoding", "identity") != "identity"
            ):
                raise NetworkError("附件下载失败")
            data = bytearray()
            async for chunk in response.content.iter_chunked(16384):
                if len(data) + len(chunk) > limit:
                    raise NetworkError("附件过大")
                data.extend(chunk)
            if not data:
                raise NetworkError("附件为空")
            return bytes(data)


async def get_json(
    service: str, path: str, params: dict[str, str] | None = None
) -> dict[str, Any]:
    raw = await _get(service, path, params, image=False)
    data = await asyncio.to_thread(json.loads, raw)
    if not isinstance(data, dict):
        raise NetworkError("响应格式错误")
    return data


async def get_png(
    service: str, path: str, params: dict[str, str] | None = None
) -> bytes:
    data = await _get(service, path, params, image=True)
    if not data.startswith(b"\x89PNG\r\n\x1a\n") or len(data) < 33:
        raise NetworkError("图片格式错误")
    if not all(0 < int.from_bytes(data[i : i + 4], "big") <= 2048 for i in (16, 20)):
        raise NetworkError("图片尺寸异常")
    return data
