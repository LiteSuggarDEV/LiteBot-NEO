"""Bounded, in-memory signature and header inspection. Never decode payloads."""

import hashlib
import re
import struct

_MAX_BYTES = 10 * 1024 * 1024
_SCAN = 1024 * 1024
_ROWS = 12
_PAGES = 10
_LIMIT = _ROWS * _PAGES
_PNG = b"\x89PNG\r\n\x1a\n"
_MAGIC = {
    _PNG: "PNG",
    b"\xff\xd8\xff": "JPEG",
    b"GIF87a": "GIF",
    b"GIF89a": "GIF",
    b"PK\x03\x04": "ZIP",
    b"PK\x05\x06": "ZIP",
    b"%PDF-": "PDF",
    b"\x7fELF": "ELF",
    b"MZ": "MZ/PE",
    b"\x1f\x8b": "GZIP",
    b"7z\xbc\xaf\x27\x1c": "7Z",
    b"Rar!\x1a\x07": "RAR",
    b"BM": "BMP",
    b"OggS": "OGG",
    b"fLaC": "FLAC",
    b"ID3": "MP3",
    b"SQLite format 3\0": "SQLite",
}


def _kind(data: bytes) -> str:
    if data.startswith(b"RIFF"):
        return {b"WAVE": "WAV", b"WEBP": "WebP", b"AVI ": "AVI"}.get(data[8:12], "RIFF")
    if data[4:8] == b"ftyp":
        return "ISO BMFF/MP4"
    return next(
        (name for magic, name in _MAGIC.items() if data.startswith(magic)), "未知"
    )


def _fileinfo(data: bytes, kind: str) -> str:
    return (
        f"签名：{kind}\n大小：{len(data)} 字节\n"
        f"MD5：{hashlib.md5(data, usedforsecurity=False).hexdigest()}\n"
        f"SHA-1：{hashlib.sha1(data, usedforsecurity=False).hexdigest()}\n"
        f"SHA-256：{hashlib.sha256(data).hexdigest()}"
    )


def _number(value: str) -> int:
    if re.fullmatch(r"[0-9]{1,8}", value):
        return int(value)
    if re.fullmatch(r"0[xX][0-9a-fA-F]{1,8}", value):
        return int(value, 16)
    raise ValueError


def _hex(data: bytes, args: str) -> str:
    try:
        parts = args.split()
        offset, length = map(_number, parts + ["0", "128"][len(parts) :])
        if offset >= len(data) or not 1 <= length <= 256:
            raise ValueError
    except ValueError:
        raise ValueError(
            "用法：hexview [文件内偏移] [长度 1-256]，可用 0x 前缀"
        ) from None
    end = min(len(data), offset + length)
    masked = _masked_offsets(data, offset, end)
    lines = []
    for pos in range(offset, end, 16):
        chunk = data[pos : min(pos + 16, end)]
        pairs = ["**" if i in masked else f"{c:02X}" for i, c in enumerate(chunk, pos)]
        text = "".join(
            "*" if i in masked else chr(c) if 32 <= c < 127 else "."
            for i, c in enumerate(chunk, pos)
        )
        lines.append(f"{pos:08X}  {' '.join(pairs):47}  |{text}|")
    return "\n".join(lines)


def _page(title: str, rows: list[str], page: int) -> str:
    start = (page - 1) * _ROWS
    body = "\n".join(rows[start : start + _ROWS]) or "本页无内容"
    return f"{title}\n第 {page} 页\n{body}"


# Suppress whole runs rather than clipping a match and exposing its suffix.
_SENSITIVE = re.compile(
    r"pass(?:word|wd)?|pwd|token|secret|auth|bearer|cookie|session|private.?key|"
    r"(?:api|access|client|signing).?key|密码|密钥|令牌|授权|credential|sk-|gh[pousr]_|AKIA|@|://|\d{7}|"
    r"\d{1,3}(?:\.\d{1,3}){3}|[a-z0-9_+/=-]{24}|\[CQ:",
    re.I,
)


def _safe(text: str) -> str:
    if _SENSITIVE.search(text):
        return "[已脱敏]"
    return text[:96] + ("…" if len(text) > 96 else "")


def _runs(data: bytes, start: int, end: int):
    hide_next = False
    for match in re.compile(rb"[ -~]+").finditer(data, start, end):
        long_run = match.end() - match.start() > 512
        text = "" if long_run else match.group().decode("ascii")
        hidden = long_run or hide_next or bool(_SENSITIVE.search(text))
        hide_next = bool(
            re.search(
                r"(?:password|passwd|pwd|token|secret|bearer|authorization|cookie|session|(?:api|access|private).?key)\W*$",
                text,
                re.I,
            )
        )
        yield match.start(), match.end(), text, hidden


def _masked_offsets(data: bytes, offset: int, end: int) -> set[int]:
    # Check beyond both edges so a partial view cannot reveal a matched value.
    masked = set()
    for left, right, _, hidden in _runs(
        data, max(0, offset - 1024), min(len(data), end + 512)
    ):
        if hidden:
            masked.update(range(max(offset, left), min(end, right)))
    return masked


def _strings(data: bytes, page: int) -> str:
    rows = []
    for left, right, text, hidden in _runs(data, 0, min(len(data), _SCAN + 512)):
        if left >= _SCAN:
            break
        if right - left < 4:
            continue
        value = "[已脱敏]" if hidden else _safe(text[: _SCAN - left])
        rows.append(f"{left:08X}  {value}")
        if len(rows) == _LIMIT:
            break
    return _page("ASCII 字符串（前 1 MiB，最多 120 条，启发式脱敏）", rows, page)


def _blocks(data: bytes) -> list[str]:
    rows = []
    for pos in range(0, min(len(data), 4096 * _LIMIT), 4096):
        block = data[pos : pos + 4096]
        rows.append(
            f"{pos:08X}  {len(block)} 字节，零字节 {block.count(0)}，不同字节 {len(set(block))}"
        )
    return rows


def _require(ok: bool) -> None:
    if not ok:
        raise ValueError


def _png(data: bytes) -> tuple[str, list[str]]:
    _require(data[8:16] == b"\0\0\0\rIHDR")
    w, h, depth, color, compression, filters, interlace = struct.unpack_from(
        ">IIBBBBB", data, 16
    )
    _require(w > 0 and h > 0 and compression == filters == 0 and interlace <= 1)
    rows = []
    pos = 8
    for _ in range(1024):
        size, tag = struct.unpack_from(">I4s", data, pos)
        _require(
            pos + size + 12 <= len(data) and bool(re.fullmatch(rb"[A-Za-z]{4}", tag))
        )
        rows.append(f"{pos:08X}  {tag.decode()}  {size} 字节")
        pos += 12 + size
        if tag == b"IEND":
            _require(size == 0)
            return (
                f"PNG {w}×{h}，位深 {depth}，颜色类型 {color}，交错 {interlace}，块数 {len(rows)}",
                rows,
            )
    raise ValueError


def _jpeg(data: bytes) -> tuple[str, list[str]]:
    pos = 2
    rows = ["00000000  SOI"]
    for _ in range(1024):
        prefix, marker = struct.unpack_from("BB", data, pos)
        _require(prefix == 255 and marker not in (0, 0xD9, 0xDA))
        if marker == 255:
            pos += 1
            continue
        size = struct.unpack_from(">H", data, pos + 2)[0]
        _require(size >= 2 and pos + 2 + size <= len(data))
        rows.append(f"{pos:08X}  FF{marker:02X}  {size} 字节")
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            depth, h, w, n = struct.unpack_from(">BHHB", data, pos + 4)
            _require(w > 0 and h > 0 and n > 0 and size == 8 + 3 * n)
            return (
                f"JPEG {w}×{h}，位深 {depth}，分量 {n}，SOF{marker - 192}（仅扫描至帧头）",
                rows,
            )
        pos += size + 2
    raise ValueError


def _gif(data: bytes) -> tuple[str, list[str]]:
    w, h, flags, _, _ = struct.unpack_from("<HHBBB", data, 6)
    _require(w > 0 and h > 0)
    pos = 13 + (6 << (flags & 7) if flags & 128 else 0)
    rows = []
    frames = 0
    budget = 8192
    for _ in range(1024):
        tag = data[pos]
        if tag == 0x3B:
            _require(frames > 0)
            return f"{data[:6].decode()} {w}×{h}，帧数 {frames}", rows
        if tag == 0x2C:
            frames += 1
            flags = data[pos + 9]
            rows.append(f"{pos:08X}  图像帧 {frames}")
            pos += 11 + (6 << (flags & 7) if flags & 128 else 0)
        else:
            _require(tag == 0x21)
            rows.append(f"{pos:08X}  扩展 0x{data[pos + 1]:02X}")
            pos += 2
        while data[pos]:
            budget -= 1
            _require(budget >= 0)
            pos += 1 + data[pos]
        pos += 1
    raise ValueError


def _wav(data: bytes) -> tuple[str, list[str]]:
    end = 8 + struct.unpack_from("<I", data, 4)[0]
    _require(end <= len(data))
    pos = 12
    rows = []
    fmt = None
    audio = None
    while pos < end:
        tag, size = struct.unpack_from("<4sI", data, pos)
        _require(len(rows) < 1024 and pos + 8 + size <= end)
        label = tag.decode() if re.fullmatch(rb"[a-zA-Z0-9 ]{4}", tag) else tag.hex()
        rows.append(f"{pos:08X}  {label}  {size} 字节")
        if tag == b"fmt ":
            _require(size >= 16)
            fmt = struct.unpack_from("<HHIIHH", data, pos + 8)
        elif tag == b"data":
            audio = size
        pos += 8 + size + (size & 1)
    if fmt is None or audio is None:
        raise ValueError
    codec, channels, rate, speed, _, bits = fmt
    _require(min(channels, rate, speed) > 0)
    return (
        f"WAV 编码 {codec}，{channels} 声道，{rate} Hz，{bits} bit，约 {audio / speed:.3f} 秒",
        rows,
    )


def _pdf(data: bytes) -> tuple[str, list[str]]:
    header = re.match(rb"%PDF-([0-9]\.[0-9])\b", data)
    if not header or b"%%EOF" not in data[-1024:]:
        raise ValueError
    sample = data[:_SCAN]
    pages = sum(1 for _ in re.finditer(rb"/Type\s*/Page\b", sample))
    encrypted = "是" if re.search(rb"/Encrypt\b", data) else "未发现"
    rows = []
    for match in re.finditer(
        rb"(?m)^[ \t]*(\d{1,10})\s+(\d{1,5})\s+obj\b|^(?:xref|trailer|startxref)\b",
        sample,
    ):
        label = "对象" if match[1] else match.group().decode("ascii")
        rows.append(f"{match.start():08X}  {label}")
        if len(rows) == _LIMIT:
            break
    return (
        f"PDF {header[1].decode()}，加密标记：{encrypted}，前 1 MiB 页对象：{pages}（估计）",
        rows,
    )


def _zip(data: bytes) -> tuple[str, list[str]]:
    # Only traverse the central directory; never open a member or allocate
    # according to its declared size. Reject multi-disk and ZIP64 sentinels.
    eocd = data.rfind(b"PK\x05\x06", max(0, len(data) - 65557))
    _require(eocd >= 0)
    disk, first, count, total, size, pos, comment = struct.unpack_from(
        "<4H2IH", data, eocd + 4
    )
    _require(
        disk == first == 0
        and count == total < 65535
        and pos + size == eocd
        and eocd + 22 + comment == len(data)
    )
    rows = []
    packed = unpacked = encrypted = 0
    for _ in range(total):
        signature, flags, method, compressed, raw, n, extra, note, volume, local = (
            struct.unpack_from("<4s4xHH8xII4H6xI", data, pos)
        )
        pos += 46
        _require(
            signature == b"PK\x01\x02"
            and volume == 0
            and n > 0
            and pos + n + extra + note <= eocd
        )
        _require(
            data[local : local + 4] == b"PK\x03\x04"
            and max(raw, compressed) < 0xFFFFFFFF
        )
        packed += compressed
        unpacked += raw
        encrypted += flags & 1
        if len(rows) < _LIMIT:
            name = "[已脱敏]"
            if n <= 512:
                text = data[pos : pos + n].decode("utf-8" if flags & 0x800 else "cp437")
                if text.isprintable():
                    name = _safe(text)
            status = " 加密" if flags & 1 else ""
            rows.append(
                f"{name}  {raw} 字节，压缩后 {compressed}，方法 {method}{status}"
            )
        pos += n + extra + note
    _require(pos == eocd)
    return (
        f"ZIP {total} 条目，原始 {unpacked} 字节，压缩后 {packed} 字节，加密 {encrypted}（仅目录元信息，最多显示 120 条）",
        rows,
    )


_PARSERS = {
    "PNG": _png,
    "JPEG": _jpeg,
    "GIF": _gif,
    "WAV": _wav,
    "PDF": _pdf,
    "ZIP": _zip,
}
_FORMATS = {
    "pnginfo": "PNG",
    "jpginfo": "JPEG",
    "gifinfo": "GIF",
    "wavinfo": "WAV",
    "pdfinfo": "PDF",
    "zipinfo": "ZIP",
}


def analyze(command: str, data: bytes, args: str) -> str:
    if not isinstance(data, bytes) or not data or len(data) > _MAX_BYTES:
        raise ValueError("需要非空且不超过 10 MiB 的文件")
    if not isinstance(command, str) or not isinstance(args, str):
        raise ValueError("命令及参数必须是字符串")
    args = args.strip()
    kind = _kind(data)
    if command == "hexview":
        return _hex(data, args)
    page = 1
    if command in ("strings", "structure", "zipinfo"):
        if args:
            if not re.fullmatch(r"[0-9]{1,2}", args) or not 1 <= int(args) <= _PAGES:
                raise ValueError(f"页码应为 1–{_PAGES} 的整数")
            page = int(args)
    elif args:
        raise ValueError("此命令不接受参数")
    if command == "fileinfo":
        return _fileinfo(data, kind)
    if command == "strings":
        return _strings(data, page)
    if command != "structure":
        expected = _FORMATS.get(command)
        if expected is None:
            raise ValueError("不支持的文件命令")
        if kind != expected:
            raise ValueError(f"需要 {expected} 文件")
    if kind not in _PARSERS:
        return _page(f"{kind} 文件结构（前 120 个 4 KiB 分块）", _blocks(data), page)
    try:
        title, rows = _PARSERS[kind](data)
    except (ValueError, struct.error, IndexError):
        raise ValueError(f"{kind} 文件损坏、截断或超出支持范围") from None
    return _page(title, rows, page) if command in ("structure", "zipinfo") else title
