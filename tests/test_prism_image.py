# ruff: noqa: PT009, PT027 -- use stdlib unittest without a pytest dependency.
import unittest
from io import BytesIO
from unittest.mock import patch

from PIL import Image, PngImagePlugin

from litebot_utils.prism_image import analyze


def encode(image, fmt="PNG", **kwargs):
    output = BytesIO()
    image.save(output, fmt, **kwargs)
    return output.getvalue()


def animation(count):
    frames = [Image.new("RGB", (4, 4), (i, 0, 0)) for i in range(count)]
    return encode(frames[0], "GIF", save_all=True, append_images=frames[1:])


class TestPrismImage(unittest.TestCase):
    def setUp(self):
        self.image = Image.new("RGBA", (8, 6), (128, 63, 3, 77))
        self.data = encode(self.image)

    def result(self, op, command="steg", other=None):
        data = analyze(command, self.data, op, other)
        self.assertIsInstance(data, bytes)
        with Image.open(BytesIO(data)) as result:
            self.assertEqual(result.format, "PNG")
            return result.copy()

    def test_info_and_formats(self):
        for fmt in ("PNG", "JPEG", "BMP", "WEBP"):
            with self.subTest(fmt=fmt):
                data = encode(self.image.convert("RGB"), fmt)
                text = analyze("steg", data, "info")
                self.assertIn(fmt, text)
                self.assertIn("8 × 6", text)
                self.assertEqual(analyze("steg", data, ""), text)

    def test_channel_and_plane_pixels(self):
        for op, expected in {
            "red": 128,
            "green": 63,
            "blue": 3,
            "alpha": 77,
            "plane blue 0": 255,
            "plane blue 2": 0,
            "plane red 7": 255,
            "threshold 128": 0,
            "invert": (127, 192, 252),
        }.items():
            with self.subTest(op=op):
                self.assertEqual(self.result(op).getpixel((0, 0)), expected)
        grid = self.result("planes red")
        self.assertEqual(grid.getpixel((0, 20)), 0)
        self.assertEqual(grid.getpixel((31, 51)), 255)
        rgb = self.result("rgb")
        self.assertEqual([rgb.getpixel((x, 20)) for x in (0, 8, 16)], [128, 63, 3])

    def test_filters_and_charts(self):
        for op in (
            "gray",
            "contrast",
            "brightness",
            "edge",
            "equalize",
            "threshold",
            "contrast 1.5",
        ):
            with self.subTest(op=op):
                self.assertEqual(self.result(op).size, self.image.size)
        self.assertEqual(self.result("palette").getpixel((0, 0)), (128, 63, 3))
        self.assertEqual(self.result("", "histogram").size, (512, 300))

    def test_metadata_whitelist_and_removal(self):
        tags = Image.Exif()
        tags[274] = 6
        tags[315] = "private author"
        tags[272] = "private model"
        tags[270] = "private description"
        text = PngImagePlugin.PngInfo()
        text.add_text("Comment", "private note")
        self.data = encode(
            self.image, exif=tags, pnginfo=text, icc_profile=b"private profile"
        )
        summary = analyze("exif", self.data, "")
        self.assertIn("Orientation: 6", summary)
        self.assertNotIn("private", summary)
        cleaned = self.result("", "cleanmeta")
        self.assertEqual(cleaned.info, {})
        self.assertEqual(cleaned.tobytes(), self.image.tobytes())

    def test_diff(self):
        second = self.image.copy()
        second.putpixel((0, 0), (133, 62, 3, 77))
        second.putpixel((1, 0), (128, 63, 3, 0))
        diff = self.result("", "imgdiff", encode(second))
        self.assertEqual(diff.getpixel((0, 0)), (5, 1, 0))
        self.assertEqual(diff.getpixel((1, 0)), (77, 77, 77))
        self.assertEqual(diff.getpixel((2, 0)), (0, 0, 0))
        for other in (None, b"bad", encode(second.resize((7, 6))), animation(31)):
            with self.assertRaises(ValueError):
                analyze("imgdiff", self.data, "", other)

    def test_frame_limit_and_first_frame(self):
        self.data = animation(30)
        self.assertIn("30", analyze("steg", self.data, "info"))
        self.assertEqual(self.result("red").getpixel((0, 0)), 0)
        with self.assertRaisesRegex(ValueError, "30"):
            analyze("steg", animation(31), "info")

    def test_reject_unsafe_or_invalid_input(self):
        for data in (
            b"",
            b"broken",
            encode(self.image, "TIFF"),
            encode(Image.new("1", (4001, 3000))),
            b"a" * (10 * 1024 * 1024 + 1),
        ):
            with self.assertRaises(ValueError):
                analyze("steg", data, "info")
        for op in (
            "extract",
            "planes",
            "planes cyan",
            "plane green -1",
            "plane alpha 8",
            "threshold 256",
            "threshold -1",
            "brightness nan",
            "contrast inf",
            "info extra",
        ):
            with self.subTest(op=op), self.assertRaises(ValueError):
                analyze("steg", self.data, op)
        with self.assertRaises(ValueError):
            analyze("unknown", self.data, "")

    def test_bounded_output(self):
        with (
            patch("litebot_utils.prism_image._MAX_BYTES", len(self.data)),
            self.assertRaisesRegex(ValueError, "输出"),
        ):
            analyze("histogram", self.data, "")
