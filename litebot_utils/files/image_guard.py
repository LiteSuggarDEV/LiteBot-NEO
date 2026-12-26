"""Bounded header inspection before Pillow or libwebp receives attachment bytes."""

import struct
from dataclasses import dataclass
from zlib import crc32

MAX_BYTES = 10 * 1024**2
MAX_PIXELS = 12_000_000
MAX_FRAMES = 30
MAX_FRAME_PIXELS = 36_000_000


@dataclass(frozen=True, slots=True)
class Header:
    format: str
    size: tuple[int, int]
    frames: int = 1


def _require(condition: bool) -> None:
    if not condition:
        raise ValueError("图片头损坏或格式不支持")


def _png(data: bytes) -> Header:
    _require(data[8:16] == b"\0\0\0\rIHDR")
    width, height = struct.unpack_from(">II", data, 16)
    _require(crc32(data[12:29]) == struct.unpack_from(">I", data, 29)[0])
    pos, frames, compressed_tags = 33, 1, 0
    animated = seen_data = default_image = False
    controls = 0
    for _ in range(4096):
        n, tag = struct.unpack_from(">I4s", data, pos)
        start = pos + 8
        pos += n + 12
        _require(pos <= len(data) and tag != b"IHDR")
        if tag in (b"iCCP", b"zTXt", b"iTXt"):
            # Pillow may inflate each of these even when reading just the header.
            compressed_tags += 1
            _require(compressed_tags <= 4)
        elif tag == b"acTL":
            _require(n == 8 and not animated and not seen_data)
            animated = True
            frames = struct.unpack_from(">I", data, start)[0]
        elif tag == b"fcTL":
            _require(animated and n == 26)
            controls += 1
            _require(controls <= frames)
            w, h, x, y = struct.unpack_from(">IIII", data, start + 4)
            _require(w > 0 and h > 0 and x + w <= width and y + h <= height)
        elif tag == b"IDAT":
            if not seen_data:
                default_image = animated and not controls
            seen_data = True
        elif tag == b"IEND":
            _require(seen_data and n == 0)
            _require(not animated or (controls > 0 and controls == frames))
            return Header("PNG", (width, height), frames + int(default_image))
    raise ValueError("PNG 块数超限")


def _jpeg(data: bytes) -> Header:
    pos = 2
    for _ in range(1024):
        prefix, marker = struct.unpack_from("BB", data, pos)
        _require(prefix == 255 and marker not in (0, 0xDA, 0xD9))
        if marker == 255:
            pos += 1
            continue
        size = struct.unpack_from(">H", data, pos + 2)[0]
        _require(size >= 2 and pos + size + 2 <= len(data))
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            depth, h, w, channels = struct.unpack_from(">BHHB", data, pos + 4)
            _require(depth == 8 and channels in (1, 3, 4) and size == 8 + 3 * channels)
            return Header("JPEG", (w, h))
        pos += size + 2
    raise ValueError("JPEG 段数超限")


def _gif(data: bytes) -> Header:
    width, height, flags = struct.unpack_from("<HHB", data, 6)
    pos = 13 + (6 << (flags & 7) if flags & 128 else 0)
    frames = 0
    budget = 65536
    # Skip LZW sub-blocks without materializing any frame or extension payload.
    for _ in range(65536):
        tag = data[pos]
        if tag == 0x3B:
            return Header("GIF", (width, height), frames)
        if tag == 0x2C:
            frames += 1
            if frames > MAX_FRAMES:
                raise ValueError("图片不能超过 30 帧")
            x, y, w, h, flags = struct.unpack_from("<HHHHB", data, pos + 1)
            _require(w > 0 and h > 0 and x + w <= width and y + h <= height)
            pos += 11 + (6 << (flags & 7) if flags & 128 else 0)
        else:
            _require(tag == 0x21)
            pos += 2
        while data[pos]:
            budget -= 1
            _require(budget >= 0)
            pos += 1 + data[pos]
        pos += 1
    raise ValueError("GIF 块数超限")


def _u24(data: bytes, pos: int) -> int:
    return int.from_bytes(data[pos : pos + 3], "little")


def _webp(data: bytes) -> Header:
    _require(struct.unpack_from("<I", data, 4)[0] + 8 == len(data))
    tag, n = struct.unpack_from("<4sI", data, 12)
    _require(20 + n <= len(data))
    if tag == b"VP8 ":
        _require(n >= 10 and data[23:26] == b"\x9d\x01\x2a")
        w, h = struct.unpack_from("<HH", data, 26)
        return Header("WEBP", (w & 0x3FFF, h & 0x3FFF))
    if tag == b"VP8L":
        _require(n >= 5 and data[20] == 0x2F)
        bits = struct.unpack_from("<I", data, 21)[0]
        return Header("WEBP", ((bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1))
    _require(tag == b"VP8X" and n == 10)
    width, height = _u24(data, 24) + 1, _u24(data, 27) + 1
    animated = bool(data[20] & 2)
    pos, frames = 30, 0
    for _ in range(1024):
        if pos == len(data):
            _require(animated == bool(frames))
            return Header("WEBP", (width, height), frames or 1)
        tag, n = struct.unpack_from("<4sI", data, pos)
        start = pos + 8
        pos = start + n + (n & 1)
        _require(pos <= len(data) and tag != b"VP8X")
        if tag == b"ANMF":
            _require(animated and n >= 16)
            x, y = 2 * _u24(data, start), 2 * _u24(data, start + 3)
            w, h = _u24(data, start + 6) + 1, _u24(data, start + 9) + 1
            _require(x + w <= width and y + h <= height)
            frames += 1
    raise ValueError("WebP 块数超限")


def inspect_image(data: bytes, *, static: bool = False) -> Header:
    if not 0 < len(data) <= MAX_BYTES:
        raise ValueError("图片为空或超过 10 MiB")
    try:
        if data.startswith(b"\x89PNG\r\n\x1a\n"):
            result = _png(data)
        elif data.startswith(b"\xff\xd8\xff"):
            result = _jpeg(data)
        elif data.startswith(b"RIFF") and data[8:12] == b"WEBP":
            result = _webp(data)
        elif not static and data.startswith((b"GIF87a", b"GIF89a")):
            result = _gif(data)
        elif not static and data.startswith(b"BM"):
            dib = struct.unpack_from("<I", data, 14)[0]
            _require(dib in (12, 40, 52, 56, 64, 108, 124) and 14 + dib <= len(data))
            w, h = struct.unpack_from("<HH" if dib == 12 else "<ii", data, 18)
            result = Header("BMP", (w, abs(h)))
        else:
            raise ValueError("不支持的图片魔数")
    except (IndexError, struct.error) as exc:
        raise ValueError("图片头截断") from exc
    width, height = result.size
    pixels = width * height
    if (
        min(result.size) < 1
        or max(result.size) > (16384 if static else 32768)
        or pixels > MAX_PIXELS
    ):
        raise ValueError("图片尺寸超限，最多 1200 万像素")
    if (
        not 1 <= result.frames <= MAX_FRAMES
        or pixels * result.frames > MAX_FRAME_PIXELS
    ):
        raise ValueError("图片超过 30 帧或累计像素超限")
    if static and result.frames != 1:
        raise ValueError("仅支持静态图像")
    return result
