import math
import re
from ipaddress import IPv6Address, ip_address, ip_network
from string import ascii_uppercase, digits

from .tool_clock import duration


def network(action: str, text: str) -> str:
    if action == "cidr":
        net = ip_network(text, strict=False)
        return (
            f"网络：{net}\n掩码：{net.netmask}\n地址数：{net.num_addresses}\n"
            f"范围：{net[0]} - {net[-1]}"
        )
    if action == "ipv6":
        v6 = IPv6Address(text)
        return f"压缩：{v6.compressed}\n完整：{v6.exploded}"
    ip = ip_address(text)
    return (
        f"IPv{ip.version}：{ip}\n整数：{int(ip)}\n私有：{ip.is_private}"
        f"\n全局：{ip.is_global}\n回环：{ip.is_loopback}\n多播：{ip.is_multicast}"
    )


def convert_base(text: str) -> str:
    src, dest, value = text.split()
    source, target = int(src), int(dest)
    if not (2 <= source <= 36 and 2 <= target <= 36 and len(value) <= 1024):
        raise ValueError
    number = int(value, source)
    result = []
    n = abs(number)
    while n:
        n, digit = divmod(n, target)
        result.append((digits + ascii_uppercase)[digit])
    return ("-" if number < 0 else "") + ("".join(reversed(result)) or "0")


def _bytes(text: str, speed: bool) -> float:
    pattern = r"(\d+(?:\.\d+)?)\s*([kKmMgGtTpP]?)(i?)([bB])"
    match = re.fullmatch(pattern + (r"(?:ps|/s)" if speed else ""), text)
    if not match:
        raise ValueError
    value, prefix, binary, kind = match.groups()
    scale = (1024 if binary else 1000) ** " KMGTP".index(prefix.upper())
    result = float(value) * scale / (8 if kind == "b" else 1)
    if not math.isfinite(result):
        raise ValueError
    return result


def convert(action: str, text: str) -> str:
    if action == "base":
        return convert_base(text)
    if action == "temperature":
        match = re.fullmatch(r"([+-]?\d+(?:\.\d+)?)\s*°?([CFK])", text.upper())
        if not match:
            raise ValueError
        number, unit = match.groups()
        n = float(number)
        c = {"C": n, "F": (n - 32) / 1.8, "K": n - 273.15}[unit]
        if c < -273.15 or not math.isfinite(c * 1.8):
            raise ValueError
        return f"{c:.2f} °C = {c * 1.8 + 32:.2f} °F = {c + 273.15:.2f} K"
    if action == "downloadtime":
        size, speed = text.split()
        return duration(_bytes(size, False) / _bytes(speed, True))
    if action == "bandwidth":
        b = _bytes(text, True)
        return f"{b / 125000:g} Mbps = {b / 1e6:g} MB/s = {b / 2**20:g} MiB/s"
    b = _bytes(text, False)
    return (
        f"{b:.12g} B = {b / 1000:g} KB = {b / 1e6:g} MB = {b / 1e9:g} GB\n"
        f"{b / 1024:g} KiB = {b / 2**20:g} MiB = {b / 2**30:g} GiB"
    )
