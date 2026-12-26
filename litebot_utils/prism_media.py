"""Offline media analysis. No files, network requests or payload execution."""

import re
import struct
from io import BytesIO

import numpy as np
import zxingcpp
from PIL import Image, ImageDraw, ImageOps

from .files.image_guard import inspect_image

_MAX_BYTES = 16 * 1024 * 1024
_MAX_SECONDS = 60
_MAX_FRAMES = 3_000_000


def _png(image: Image.Image) -> bytes:
    output = BytesIO()
    image.info.clear()
    image.save(output, format="PNG")
    return output.getvalue()


def _gray(data: bytes) -> Image.Image:
    header = inspect_image(data, static=True)
    try:
        with Image.open(BytesIO(data), formats=(header.format,)) as image:
            if (
                image.size != header.size
                or image.format != header.format
                or getattr(image, "is_animated", False)
            ):
                raise ValueError("仅支持不超过 1200 万像素的静态图片")
            if image.has_transparency_data:
                rgba = image.convert("RGBA")
                gray = Image.new("L", image.size, 255)
                gray.paste(rgba.convert("L"), mask=rgba.getchannel("A"))
                return gray
            return image.convert("L")
    except (Image.DecompressionBombError, OSError, SyntaxError, struct.error) as exc:
        raise ValueError("需要有效的 PNG、JPEG 或 WebP 图片") from exc


def _barcode(image: Image.Image) -> str:
    image.thumbnail((2048, 2048))
    results = zxingcpp.read_barcodes(image)
    lines = []
    for code in results[:8]:
        # Never echo arbitrary payloads (URLs, Wi-Fi credentials, CQ codes, etc.).
        text = code.text
        preview = "***"
        if re.fullmatch(r"[a-zA-Z0-9]{10,64}", text):
            preview = f"{text[:2]}***{text[-2:]}"
        lines.append(f"{code.format}：{preview}（已脱敏，{len(code.bytes)} 字节）")
    return "\n".join(lines) or "未识别到条码或二维码"


def _wav(data: bytes) -> tuple[int, int, int, memoryview]:
    """Read bounded, uncompressed RIFF chunks without trusting declared sizes."""
    error = "需要有效的单声道或双声道 PCM WAV"
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise ValueError(error)
    end = struct.unpack_from("<I", data, 4)[0] + 8
    if end > len(data):
        raise ValueError(error)
    pos = 12
    fmt = None
    for _ in range(128):
        if pos + 8 > end:
            break
        kind, size = struct.unpack_from("<4sI", data, pos)
        pos += 8
        if pos + size > end:
            break
        if kind == b"fmt " and size >= 16:
            fmt = struct.unpack_from("<HHIIHH", data, pos)
        elif kind == b"data" and fmt:
            codec, channels, rate, byte_rate, align, bits = fmt
            if (
                codec != 1
                or channels not in (1, 2)
                or not 1 <= rate <= 192000
                or bits not in (8, 16, 24, 32)
                or align != channels * (bits // 8)
                or byte_rate != rate * align
                or not size
                or size % align
            ):
                break
            if size // align > min(rate * _MAX_SECONDS, _MAX_FRAMES):
                raise ValueError("WAV 最长 60 秒且不超过 300 万帧")
            return rate, channels, bits, memoryview(data)[pos : pos + size]
        pos += size + (size & 1)
    raise ValueError(error)


def _samples(raw: memoryview, bits: int) -> np.ndarray:
    if bits == 8:
        values = np.frombuffer(raw, dtype="u1").astype(np.float32) - 128
    elif bits == 24:
        octets = np.frombuffer(raw, dtype="u1").reshape(-1, 3)
        values = octets[:, 2].view("i1").astype(np.float32)
        for i in (1, 0):
            values *= 256
            values += octets[:, i]
    else:
        values = np.frombuffer(raw, dtype=f"<i{bits // 8}").astype(np.float32)
    values /= float(1 << (bits - 1))
    return values


def _audio(data: bytes, mode: str) -> str | bytes:
    rate, channels, bits, raw = _wav(data)
    frames = len(raw) // (bits // 8) // channels
    seconds = frames / rate
    if mode == "info":
        return (
            f"WAV PCM · {rate} Hz · {bits} bit · {channels} 声道\n"
            f"时长 {seconds:.3f} 秒 · {frames} 帧"
        )

    image = Image.new("RGB", (960, 360), "#101c2b")
    draw = ImageDraw.Draw(image)
    for y in range(60, 301, 60):
        draw.line((40, y, 920, y), fill="#39485c")
    samples = _samples(raw, bits).reshape(frames, channels)
    if mode == "waveform":
        bins = np.linspace(0, frames - 1, 881, dtype=int)
        # Keep extrema across both channels, including opposite-phase peaks.
        low = np.minimum.reduceat(samples, bins, axis=0).min(axis=1)
        high = np.maximum.reduceat(samples, bins, axis=0).max(axis=1)
        title = f"Waveform  /  {rate} Hz"
        endpoint = f"{seconds:.3f} s"
    else:
        # Average power over at most 16 windows distributed across the clip.
        size = min(frames, 8192)
        window = np.hanning(size) if size > 2 else np.ones(size)
        power = np.zeros(size // 2 + 1)
        count = min(16, (frames + size - 1) // size)
        for start in np.linspace(0, frames - size, count, dtype=int):
            block = samples[start : start + size] * window[:, None]
            power += (np.abs(np.fft.rfft(block, axis=0)) ** 2).mean(axis=1)
        peak = power.argmax() * rate / size
        db = 10 * np.log10(np.maximum(power / max(power.max(), 1e-20), 1e-8))
        bins = np.linspace(0, len(db) - 1, 881, dtype=int)
        high = 1 + np.maximum.reduceat(db, bins) / 40
        low = np.full_like(high, -1)
        title = f"Spectrum  /  -80 to 0 dB relative  /  Peak {peak:.1f} Hz"
        endpoint = f"{rate / 2:g} Hz"
    for x, (bottom, top) in enumerate(zip(low, high, strict=True), 40):
        draw.line((x, 180 - 120 * top, x, 180 - 120 * bottom), fill="#52dec5")
    draw.text((40, 16), title, font_size=22)
    draw.text((40, 312), "0", font_size=16)
    draw.text((920, 312), endpoint, font_size=16, anchor="ra")
    return _png(image)


def analyze(command: str, data: bytes, args: str) -> str | bytes:
    if not data or len(data) > _MAX_BYTES:
        raise ValueError("需要非空且不超过 16 MiB 的文件")
    mode = " ".join(args.lower().split())
    if command == "audio" and mode in ("", "info", "waveform", "spectrum"):
        return _audio(data, mode or "info")
    if command == "barcode" and not mode:
        return _barcode(_gray(data))
    if command == "qrprep" and mode in ("", "gray", "invert", "threshold 128"):
        image = _gray(data)
        if mode == "invert":
            image = ImageOps.invert(image)
        elif mode == "threshold 128":
            image = image.point([0] * 128 + [255] * 128)
        return _png(image)
    raise ValueError("不支持的媒体命令或参数")
