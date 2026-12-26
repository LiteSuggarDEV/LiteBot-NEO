# ruff: noqa: PT027  -- this suite uses stdlib unittest, not pytest
import unittest
import wave
from io import BytesIO
from unittest.mock import patch

import qrcode
from PIL import Image

from litebot_utils.prism_media import analyze


def _wav(width=2, frames=8000, channels=1):
    stream = BytesIO()
    with wave.open(stream, "wb") as wav:
        wav.setparams((channels, width, 8000, 0, "NONE", ""))
        high = bytes([255] * (width - 1) + [127])
        wav.writeframes((high * channels + bytes(width * channels)) * (frames // 2))
    return stream.getvalue()


def _image(image, fmt="PNG"):
    stream = BytesIO()
    image.save(stream, fmt)
    return stream.getvalue()


def _png(result):
    assert isinstance(result, bytes)
    image = Image.open(BytesIO(result))
    assert image.format == "PNG"
    image.load()
    return image


class PrismMediaTests(unittest.TestCase):
    def test_audio_info(self):
        data = _wav(channels=2)
        info = analyze("audio", data, "info")
        assert isinstance(info, str)
        assert all(word in info for word in ("8000 Hz", "16 bit", "2 声道", "1.000 秒"))
        assert analyze("audio", data, "") == info

    def test_audio_plots(self):
        for width in (1, 2, 3, 4):
            data = _wav(width, 12000, 2)
            wave_plot = _png(analyze("audio", data, "waveform"))
            spectrum = _png(analyze("audio", data, "spectrum"))
            assert wave_plot.tobytes() != spectrum.tobytes()
            assert spectrum.getpixel((920, 100)) == (82, 222, 197)

    def test_audio_invalid(self):
        for data in (
            b"RIFF",
            _wav()[:-2],
            _wav(1, 480002),
            _wav(channels=3),
            _wav(frames=0),
        ):
            with self.assertRaises(ValueError):
                analyze("audio", data, "info")

    def test_preprocess(self):
        data = _image(Image.frombytes("L", (4, 1), bytes([0, 127, 128, 255])))
        for args, expected in (
            ("gray", [0, 127, 128, 255]),
            ("invert", [255, 128, 127, 0]),
            ("threshold 128", [0, 0, 255, 255]),
        ):
            result = _png(analyze("qrprep", data, args))
            assert result.mode == "L"
            assert result.tobytes() == bytes(expected)

    def test_transparency(self):
        data = _image(Image.new("RGBA", (1, 1), (0, 0, 0, 0)))
        assert _png(analyze("qrprep", data, "gray")).getpixel((0, 0)) == 255

    def test_barcode_is_offline_and_masked(self):
        for payload in (
            "https://example.org/?token=secret[CQ:at,qq=all]",
            "WIFI:T:WPA;S:test;P:secret;;",
            "1234567890123",
        ):
            data = _image(qrcode.make(payload))
            with patch("socket.getaddrinfo", side_effect=AssertionError):
                result = analyze("barcode", data, "")
            assert isinstance(result, str)
            assert "QR" in result
            assert "***" in result
            assert all(
                item not in result
                for item in (payload, "secret", "example.org", "[CQ:", "http")
            )

    def test_no_code(self):
        data = _image(Image.new("RGB", (100, 100)), "JPEG")
        assert "未识别" in str(analyze("barcode", data, ""))

    def test_image_limits(self):
        for data in (
            b"not an image",
            _image(Image.new("1", (4000, 3001))),
            _image(Image.new("L", (8, 8)), "GIF"),
            bytes(16 * 1024 * 1024 + 1),
        ):
            with self.assertRaises(ValueError):
                analyze("qrprep", data, "gray")

    def test_invalid_modes(self):
        for command, args in (
            ("audio", "play"),
            ("qrprep", "threshold 999"),
            ("barcode", "open"),
            ("url", ""),
        ):
            with self.assertRaises(ValueError):
                analyze(command, _wav(), args)
