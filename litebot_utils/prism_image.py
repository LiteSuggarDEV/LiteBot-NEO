"""Bounded first-frame image observations. No payload reconstruction or file I/O."""

from io import BytesIO
from struct import error as StructError

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageOps

from .files.image_guard import MAX_BYTES as _MAX_BYTES
from .files.image_guard import Header, inspect_image

_CHANNELS = {"red": "R", "green": "G", "blue": "B", "alpha": "A"}


class _Output(BytesIO):
    def write(self, data, /) -> int:
        if self.tell() + memoryview(data).nbytes > _MAX_BYTES:
            raise ValueError("图片输出超过 10 MiB")
        return super().write(data)


def _png(image: Image.Image) -> bytes:
    image.info.clear()
    with _Output() as output:
        image.save(output, format="PNG")
        return output.getvalue()


def _read(data: bytes, header: Header, exif: bool = False) -> tuple[Image.Image, str]:
    try:
        with (
            BytesIO(data) as stream,
            Image.open(stream, formats=(header.format,)) as source,
        ):
            if source.format != header.format or source.size != header.size:
                raise ValueError("图片格式或尺寸与文件头不符")
            frames = getattr(source, "n_frames", 1)
            if frames != header.frames:
                raise ValueError("帧数与文件头不符")
            source.load()
            details = [
                f"格式: {source.format}",
                f"尺寸: {source.width} × {source.height}",
                f"模式: {source.mode}",
                f"帧数: {frames}（仅处理首帧）",
            ]
            if exif:
                # Numeric display properties only. Never serialize arbitrary tag values.
                tags = source.getexif()
                for key, name, valid in (
                    (274, "Orientation", range(1, 9)),
                    (296, "ResolutionUnit", range(1, 4)),
                    (262, "PhotometricInterpretation", range(0, 11)),
                ):
                    value = tags.get(key)
                    if type(value) is int and value in valid:
                        details.append(f"EXIF {name}: {value}")
                if len(details) == 4:
                    details.append("无可显示的安全 EXIF 字段")
            image = source.convert("RGBA")
            image.info.clear()
            return image, "\n".join(details)
    except (
        OSError,
        EOFError,
        SyntaxError,
        StructError,
        IndexError,
        KeyError,
        TypeError,
        OverflowError,
        Image.DecompressionBombError,
    ) as exc:
        raise ValueError("图片已损坏或格式不支持") from exc


def _histogram(image: Image.Image) -> Image.Image:
    chart = Image.new("RGB", (512, 300), "#151922")
    draw = ImageDraw.Draw(chart)
    for row, (band, color) in enumerate(
        zip("RGB", ("#ff625d", "#59db92", "#65abff"), strict=True)
    ):
        counts = image.getchannel(band).histogram()
        peak = max(counts)
        y = row * 100 + 97
        draw.line((0, y, 511, y), fill="#495062")
        for x, count in enumerate(counts):
            if count:
                draw.line(
                    (2 * x, y, 2 * x, y - max(1, count * 94 // peak)),
                    fill=color,
                    width=2,
                )
    return chart


def _palette(image: Image.Image) -> Image.Image:
    sample = (
        image.copy()
        if max(image.size) <= 512
        else image.resize(
            (min(image.width, 512), min(image.height, 512)), Image.Resampling.NEAREST
        )
    )
    reduced = sample.convert("RGB").quantize(colors=16)
    colors = sorted(reduced.convert("RGB").getcolors() or [], reverse=True)
    swatches = Image.new("RGB", (320, len(colors) * 28))
    draw = ImageDraw.Draw(swatches)
    for i, (count, color) in enumerate(colors):
        if not isinstance(color, tuple):
            raise ValueError("调色板格式无效")
        y = i * 28
        draw.rectangle((0, y, 159, y + 27), fill=color)
        draw.text(
            (170, y + 6),
            f"#{bytes(color).hex().upper()}  {count / (sample.width * sample.height):.1%}",
            fill="white",
            font_size=14,
        )
    return swatches


def _plane(channel: Image.Image, bit: int) -> Image.Image:
    return channel.point([255 if value & (1 << bit) else 0 for value in range(256)])


def _grid(image: Image.Image, band: str | None = None) -> Image.Image:
    # Bound the contact sheet independently of the input and build one tile at a time.
    image.thumbnail((768, 768), Image.Resampling.NEAREST)
    w, h = image.size
    cols, rows = (4, 2) if band else (3, 1)
    grid = Image.new("L", (cols * w, rows * (h + 20)))
    draw = ImageDraw.Draw(grid)
    channel = image.getchannel(band) if band else None
    for index in range(cols * rows):
        x, y = index % cols * w, index // cols * (h + 20)
        if channel is None:
            label = "RGB"[index]
            tile = image.getchannel(label)
        else:
            label = f"{band} {index}"
            tile = _plane(channel, index)
        draw.text((x + 2, y + 1), label, fill=255)
        grid.paste(tile, (x, y + 20))
    return grid


def _steg(image: Image.Image, words: list[str]) -> Image.Image:
    op, *params = words
    if op in ("plane", "planes"):
        if params and params[0] in _CHANNELS:
            band = _CHANNELS[params[0]]
            if op == "planes" and len(params) == 1:
                return _grid(image, band)
            if op == "plane" and len(params) == 2 and params[1] in tuple("01234567"):
                return _plane(image.getchannel(band), int(params[1]))
        raise ValueError("用法: planes red 或 plane blue 0（位编号 0–7）")
    if op == "threshold" and len(params) <= 1:
        value = params[0] if params else "128"
        if not value.isdecimal() or int(value) > 255:
            raise ValueError("阈值范围为 0–255")
        threshold = int(value)
        return image.convert("L").point(
            [255 if i >= threshold else 0 for i in range(256)]
        )
    if op in ("contrast", "brightness") and len(params) <= 1:
        factor = float(params[0]) if params else (2.0 if op == "contrast" else 1.5)
        if not 0 <= factor <= 10:
            raise ValueError("倍率范围为 0–10")
        enhancer = (
            ImageEnhance.Contrast if op == "contrast" else ImageEnhance.Brightness
        )
        return enhancer(image.convert("RGB")).enhance(factor)
    if params:
        raise ValueError("steg 参数错误")
    if op in _CHANNELS:
        return image.getchannel(_CHANNELS[op])
    if op == "rgb":
        return _grid(image)
    if op == "gray":
        return image.convert("L")
    if op == "invert":
        return ImageOps.invert(image.convert("RGB"))
    if op == "edge":
        return image.convert("L").filter(ImageFilter.FIND_EDGES)
    if op == "equalize":
        return ImageOps.equalize(image.convert("RGB"))
    if op == "palette":
        return _palette(image)
    raise ValueError("不支持的 steg 操作")


def analyze(
    command: str, data: bytes, args: str, other: bytes | None = None
) -> str | bytes:
    """Return a safe summary or a metadata-free PNG; reject invalid requests with ValueError."""
    command = command.strip().lower()
    if (
        command not in ("steg", "histogram", "exif", "cleanmeta", "imgdiff")
        or len(args) > 128
        or (command != "steg" and args.strip())
    ):
        raise ValueError("图片命令或参数错误")
    if command == "imgdiff" and not other:
        raise ValueError("imgdiff 需要两张图片")
    header = inspect_image(data)
    second_header = inspect_image(other) if command == "imgdiff" and other else None
    if second_header and second_header.size != header.size:
        raise ValueError("imgdiff 需要两张尺寸相同的图片")
    image, info = _read(data, header, command == "exif")
    with image:
        words = args.lower().split() or ["info"]
        if command == "exif" or (command == "steg" and words == ["info"]):
            return info
        if command == "cleanmeta":
            return _png(image)
        if command == "histogram":
            return _png(_histogram(image))
        if command == "imgdiff" and other and second_header:
            second, _ = _read(other, second_header)
            with second:
                if image.size != second.size:
                    raise ValueError("imgdiff 需要两张尺寸相同的图片")
                diff = ImageChops.difference(image, second)
            second.close()
            image.close()
            # Make alpha-only differences visible without masking RGB differences.
            alpha = diff.getchannel("A")
            rgb = diff.convert("RGB")
            diff.close()
            if alpha.getbbox():
                rgb = ImageChops.lighter(rgb, alpha.convert("RGB"))
            return _png(rgb)
        return _png(_steg(image, words))
