import base64
import json
import re
from ipaddress import IPv6Address, ip_address

from mcstatus import BedrockServer
from mcstatus.address import Address
from mcstatus.pinger import AsyncServerPinger
from mcstatus.protocol.connection import TCPAsyncSocketConnection
from mcstatus.responses import BedrockStatusResponse, JavaStatusResponse

from .dns import lookup, public_addresses
from .http import get_json, get_png
from .policy import NetworkError, domain_name, network_slot, public_ip


async def get_uuid(player: str) -> str | None:
    if not re.fullmatch(r"[a-zA-Z0-9_]{1,16}", player):
        raise ValueError("玩家名格式错误")
    profile = await get_json("player", f"/users/profiles/minecraft/{player}")
    uuid = profile.get("id")
    if uuid is not None and not re.fullmatch(r"[0-9a-fA-F]{32}", uuid):
        raise NetworkError("玩家数据错误")
    return uuid


async def player_image(uuid: str, kind: str) -> bytes:
    if not re.fullmatch(r"[0-9a-fA-F]{32}", uuid):
        raise ValueError("UUID 格式错误")
    if kind == "avatar":
        return await get_png(
            "render", f"/avatars/{uuid}", {"size": "512", "overlay": ""}
        )
    if kind == "body":
        return await get_png("render", f"/renders/body/{uuid}", {"overlay": ""})
    if kind != "skin":
        raise ValueError("图片类型错误")
    profile = await get_json("profile", f"/session/minecraft/profile/{uuid}")
    for prop in profile.get("properties", []):
        if prop.get("name") != "textures":
            continue
        encoded = prop["value"]
        if len(encoded) > 16384:
            raise NetworkError("皮肤数据过大")
        texture = json.loads(base64.b64decode(encoded, validate=True))
        url = texture["textures"]["SKIN"]["url"]
        # 只提取纹理 ID，不跟随上游返回的 URL；旧的 HTTP 纹理地址也改用 HTTPS。
        match = re.fullmatch(
            r"https?://textures[.]minecraft[.]net/texture/([a-f0-9]{32,64})", url
        )
        if match:
            return await get_png("skin", f"/texture/{match[1]}")
    raise NetworkError("无可用皮肤")


def _port(value: str) -> int:
    if not re.fullmatch(r"[0-9]{1,5}", value) or not 1 <= int(value) <= 65535:
        raise ValueError("端口格式错误")
    return int(value)


def parse_address(value: str) -> tuple[str, int | None]:
    if not value or len(value) > 260 or "%" in value:
        raise ValueError("地址格式错误")
    if value.startswith("["):
        match = re.fullmatch(r"\[([^\]]+)\](?::([0-9]{1,5}))?", value)
        if not match:
            raise ValueError("IPv6 地址格式错误")
        host = str(IPv6Address(match[1]))
        port = _port(match[2]) if match[2] else None
    elif value.count(":") == 1:
        host, raw = value.split(":")
        port = _port(raw)
    else:
        host, port = value, None
    try:
        ip_address(host)
    except ValueError:
        return domain_name(host), port
    return str(public_ip(host)), port


async def server_target(value: str, *, bedrock: bool) -> tuple[str, int]:
    host, port = parse_address(value)
    if not bedrock and port is None:
        try:
            ip_address(host)
        except ValueError:
            srv = await lookup(f"_minecraft._tcp.{host}", "SRV")
            if srv.records:
                records = [r.split() for r in srv.records]
                _, _, raw, target = min(records, key=lambda fields: int(fields[0]))
                host, port = domain_name(target), _port(raw)
    addresses = await public_addresses(host)
    return addresses[0], port or (19132 if bedrock else 25565)


class _BoundedConnection(TCPAsyncSocketConnection):
    remaining: int

    async def read(self, length: int) -> bytearray:
        if not 0 <= length <= self.remaining:
            raise NetworkError("响应长度异常")
        self.remaining -= length
        return await super().read(length)


async def java_status(value: str) -> tuple[str, JavaStatusResponse]:
    async with network_slot("outbound") as config:
        ip, port = await server_target(value, bedrock=False)
        # TCP 只连接已校验的数字地址，原始域名仅用于 Java 虚拟主机握手。
        host, _ = parse_address(value)
        conn = _BoundedConnection(Address(ip, port), config.connect_timeout)
        conn.remaining = config.max_response_size
        async with conn:
            pinger = AsyncServerPinger(conn, address=Address(host, port))
            pinger.handshake()
            return ip, await pinger.read_status()


async def bedrock_status(value: str) -> BedrockStatusResponse:
    async with network_slot("outbound") as config:
        ip, port = await server_target(value, bedrock=True)
        server = BedrockServer(ip, port, timeout=config.connect_timeout)
        return await server.async_status(tries=1)
