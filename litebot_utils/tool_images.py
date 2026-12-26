import colorsys
import re
from io import BytesIO

import qrcode
from PIL import Image, ImageColor, ImageDraw
from qrcode.exceptions import DataOverflowError


def image_tool(name: str, text: str) -> bytes:
    output = BytesIO()
    if name == "qr":
        if len(text.encode()) > 2953:
            raise ValueError
        try:
            qrcode.make(text).save(output, "PNG")
        except DataOverflowError as exc:
            raise ValueError from exc
    else:
        if re.fullmatch(r"#?(?:[a-fA-F0-9]{3}|[a-fA-F0-9]{6})", text):
            rgb = ImageColor.getrgb("#" + text.lstrip("#"))
        else:
            channels = re.split(
                r"[,\s]+", text.lower().removeprefix("rgb(").removesuffix(")")
            )
            rgb = tuple(map(int, channels))
            if len(rgb) != 3 or not all(0 <= i <= 255 for i in rgb):
                raise ValueError
        img = Image.new("RGB", (420, 220), rgb)
        draw = ImageDraw.Draw(img)
        draw.rectangle((0, 140, 420, 220), fill="white")
        h, s, v = colorsys.rgb_to_hsv(*(i / 255 for i in rgb))
        label = "#" + bytes(rgb).hex().upper()
        draw.text((16, 149), f"{label}   RGB {rgb}", fill="black", font_size=20)
        draw.text(
            (16, 181),
            f"HSV {h * 360:.1f}   {s:.1%}   {v:.1%}",
            fill="black",
            font_size=18,
        )
        img.save(output, "PNG")
    return output.getvalue()
