# ruff: noqa: PT027 -- stdlib unittest
import unittest
from io import BytesIO
from unittest.mock import patch

from PIL import Image

from litebot_utils import prism_image, prism_media
from litebot_utils.files import image_guard


def sample(fmt="PNG", size=(16, 12), **options):
    buf = BytesIO()
    Image.new("RGB", size, "red").save(buf, fmt, **options)
    return buf.getvalue()


class HeaderTests(unittest.TestCase):
    def test_supported(self):
        for fmt in ("PNG", "JPEG", "GIF", "BMP", "WEBP"):
            header = image_guard.inspect_image(sample(fmt))
            assert header.format == fmt
            assert header.size == (16, 12)
        assert image_guard.inspect_image(sample("WEBP", lossless=True)).size == (16, 12)

    def test_magic_and_truncation(self):
        files = [sample(fmt) for fmt in ("PNG", "JPEG", "BMP", "GIF", "WEBP")]
        with patch.object(Image, "open", side_effect=AssertionError) as decoder:
            for data in [
                b"",
                b"not an image",
                sample("TIFF"),
                *(f[:16] for f in files),
            ]:
                with self.assertRaises(ValueError):
                    prism_image.analyze("steg", data, "info")
                with self.assertRaises(ValueError):
                    prism_media.analyze("barcode", data, "")
            decoder.assert_not_called()

    def test_oversize_before_open(self):
        # Use small real images and lower the limit rather than allocating large fixtures.
        files = [sample(fmt) for fmt in ("PNG", "GIF", "JPEG", "BMP", "WEBP")]
        small = sample(size=(4, 4))
        with (
            patch.object(image_guard, "MAX_PIXELS", 100),
            patch.object(Image, "open", side_effect=AssertionError) as decoder,
        ):
            for data in files:
                with self.assertRaisesRegex(ValueError, "尺寸"):
                    prism_image.analyze("cleanmeta", data, "")
            for name in ("barcode", "qrprep"):
                with self.assertRaisesRegex(ValueError, "尺寸"):
                    prism_media.analyze(name, files[0], "")
            with self.assertRaisesRegex(ValueError, "尺寸"):
                prism_image.analyze("imgdiff", small, "", files[0])
            decoder.assert_not_called()

    def test_animation_budget(self):
        for fmt in ("GIF", "PNG", "WEBP"):
            data = sample(
                fmt, save_all=True, append_images=[Image.new("RGB", (16, 12), "blue")]
            )
            assert image_guard.inspect_image(data).frames == 2
            assert "16 × 12" in prism_image.analyze("steg", data, "info")
            with (
                patch.object(image_guard, "MAX_FRAME_PIXELS", 300),
                patch.object(Image, "open", side_effect=AssertionError),
            ):
                with self.assertRaisesRegex(ValueError, "累计"):
                    prism_image.analyze("steg", data, "info")
            with self.assertRaises(ValueError):
                prism_media.analyze("qrprep", data, "gray")

    def test_header_consistency(self):
        data = sample()
        with patch.object(Image, "open") as decoder:
            source = decoder.return_value.__enter__.return_value
            source.format = "PNG"
            source.size = (20, 12)
            with self.assertRaisesRegex(ValueError, "不符"):
                prism_image.analyze("steg", data, "info")
            source.load.assert_not_called()
