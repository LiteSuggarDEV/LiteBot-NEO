"""Local-only Pillow cards. All text is literal, never parsed as HTML or CQ codes."""

import asyncio
import io
import os
from collections import OrderedDict
from datetime import datetime
from functools import lru_cache
from typing import Literal

from PIL import Image, ImageDraw, ImageFont

Theme = Literal["auto", "dark", "light"]
MAX_ROWS = 24
WIDTH = 900
PALETTES = {
    "light": ("#edf2fa", "#ffffff", "#142944", "#455f80", "#006b68"),
    "dark": ("#101827", "#192639", "#eef4ff", "#afc3df", "#74e1ca"),
}


class RenderUnavailable(Exception):
    """Use a plain-text message if no suitable font or render slot exists."""


@lru_cache(maxsize=2)
def _font_path(cjk: bool) -> str | None:
    candidates = [
        os.getenv("LITEBOT_FONT"),
        "msyh.ttc",
        "simhei.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/System/Library/Fonts/PingFang.ttc",
    ]
    if not cjk:
        candidates.append("DejaVuSans.ttf")
    for path in candidates:
        if not path:
            continue
        try:
            font = ImageFont.truetype(path, 24)
            if cjk and bytes(font.getmask("中")) == bytes(font.getmask("文")):
                continue
            return path
        except OSError:
            continue
    if cjk:
        raise RenderUnavailable("CJK font not found")
    return None


def _draw(title: str, lines: tuple[str, ...], theme: str) -> bytes:
    bg, panel, fg, muted, accent = PALETTES[theme]
    path = _font_path(not (title + "".join(lines)).isascii())

    def font(size: int):
        if path:
            return ImageFont.truetype(path, size)
        return ImageFont.load_default(size=size)

    height = 190 + len(lines) * 42
    canvas = Image.new("RGB", (WIDTH, height), bg)
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((18, 18, WIDTH - 18, height - 18), 22, fill=panel)
    draw.rounded_rectangle((50, 44, 61, 65), 5, fill=accent)
    draw.text((76, 39), "LITEBOT   /   NEO", font=font(21), fill=accent)
    draw.text((48, 77), title, font=font(34), fill=fg)
    draw.line((50, 137, WIDTH - 50, 137), fill=bg, width=3)
    body = font(24)
    for i, line in enumerate(lines):
        color = muted if line.startswith("  ") else fg
        draw.text((50, 150 + i * 42), line, font=body, fill=color)
    with io.BytesIO() as output:
        canvas.save(output, format="PNG", compress_level=3)
        return output.getvalue()


CardKey = tuple[str, tuple[str, ...], str]


class RenderCache:
    """Bound PNG memory and pending work; coalesce concurrent identical requests."""

    def __init__(self, maxsize: int = 64, max_bytes: int = 16 << 20):
        self.maxsize = maxsize
        self.max_bytes = max_bytes
        self._items: OrderedDict[CardKey, bytes] = OrderedDict()
        self._pending: dict[CardKey, asyncio.Task[bytes]] = {}
        self._slots = asyncio.Semaphore(3)
        self._bytes = self._hits = self._misses = self._generation = 0

    def cache_info(self) -> dict[str, int]:
        return {
            "hits": self._hits,
            "misses": self._misses,
            "currsize": len(self._items),
            "maxsize": self.maxsize,
            "bytes": self._bytes,
        }

    def cache_clear(self) -> None:
        self._items.clear()
        self._generation += 1
        self._bytes = self._hits = self._misses = 0

    async def _produce(self, key: CardKey, generation: int) -> bytes:
        try:
            async with self._slots:
                image = await asyncio.to_thread(_draw, *key)
            if generation == self._generation and len(image) <= self.max_bytes:
                self._items[key] = image
                self._bytes += len(image)
                while len(self._items) > self.maxsize or self._bytes > self.max_bytes:
                    self._bytes -= len(self._items.popitem(last=False)[1])
            return image
        finally:
            self._pending.pop(key, None)

    async def get(self, key: CardKey) -> bytes:
        if key in self._items:
            self._hits += 1
            self._items.move_to_end(key)
            return self._items[key]
        task = self._pending.get(key)
        if task is None:
            if len(self._pending) >= 12:
                raise RenderUnavailable("render queue full")
            self._misses += 1
            task = asyncio.create_task(self._produce(key, self._generation))
            self._pending[key] = task
        else:
            self._hits += 1
        return await asyncio.shield(task)


render_cache = RenderCache()


async def render_card(
    title: str, lines: tuple[str, ...], *, theme: Theme = "auto"
) -> bytes:
    """Return one PNG; callers paginate to 24 rows of 32 characters each."""
    if (
        len(lines) > MAX_ROWS
        or len(title) > 22
        or any(len(line) > 32 for line in lines)
    ):
        raise ValueError("card dimensions exceeded")
    if theme == "auto":
        theme = "light" if 7 <= datetime.now().hour < 21 else "dark"
    return await render_cache.get((title, tuple(lines), theme))
