# ruff: noqa: PT027  -- this suite uses stdlib unittest, not pytest
import io
import unittest
import wave
import zipfile
from unittest.mock import patch

from PIL import Image

from litebot_utils.prism_file import analyze


def _image(fmt: str) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (23, 17)).save(out, fmt)
    return out.getvalue()


def _wav() -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as stream:
        stream.setparams((1, 2, 8000, 0, "NONE", "NONE"))
        stream.writeframes(bytes(1600))
    return out.getvalue()


def _archive() -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.comment = b"hidden-comment"
        archive.writestr("token=notpublic.txt", b"hidden-body")
        archive.writestr("说明.txt", bytes(1000000))
        for i in range(11):
            archive.writestr(f"item-{i}.txt", b"")
    return out.getvalue()


class TestPrismFile(unittest.TestCase):
    def test_info_and_limits(self):
        result = analyze("fileinfo", b"abc", "")
        assert "3 字节" in result
        assert "900150983cd24fb0d6963f7d28e17f72" in result
        assert "SHA-1" in result
        assert "SHA-256" in result
        limit = 10 * 1024 * 1024
        assert "00000000" in analyze("hexview", bytes(limit), "")
        for data in (b"", bytes(limit + 1)):
            with self.assertRaises(ValueError):
                analyze("hexview", data, "")

    def test_hex(self):
        assert "41 42 00" in analyze("hexview", b"AB\0", "")
        assert "|BC|" in analyze("hexview", b"ABC", "1")
        assert "00000001  42 43" in analyze("hexview", b"ABCD", "0x1 0x2")
        assert len(analyze("hexview", bytes(300), "0 256").splitlines()) == 16

    def test_invalid_args(self):
        for command, args in [
            ("hexview", s) for s in ("-1", "3", "0 0", "0 257", "0 1 2", "0xZZ")
        ] + [
            ("fileinfo", "1"),
            ("strings", "0"),
            ("structure", "11"),
            ("strings", "1 2"),
            ("zipinfo", "x"),
            ("unknown", ""),
            ("jpginfo", "1"),
        ]:
            with self.assertRaises(ValueError):
                analyze(command, b"abc", args)

    def test_redaction(self):
        data = b"welcome\0password=unseen\0token:\nshortkey\0[CQ:at,qq=all]\0name@example.com\0https://example.org"
        result = analyze("strings", data, "")
        assert "welcome" in result
        assert "脱敏" in result
        assert all(
            text not in result for text in ["unseen", "shortkey", "[CQ:", "example"]
        )
        partial = analyze("hexview", data, f"{data.index(b'unseen')} 6")
        assert "75 6E" not in partial
        assert "|******|" in partial

    def test_pagination(self):
        data = b"test\0" * 12 + b"page-two"
        assert "page-two" not in analyze("strings", data, "")
        assert "page-two" in analyze("strings", data, "2")
        assert "0000C000" in analyze("structure", bytes(13 * 4096), "2")
        assert "本页无内容" in analyze("strings", data, "10")

    def test_image_headers(self):
        for fmt, command, marker in [
            ("PNG", "pnginfo", "IHDR"),
            ("JPEG", "jpginfo", "SOI"),
            ("GIF", "gifinfo", "图像帧"),
        ]:
            data = _image(fmt)
            assert "23×17" in analyze(command, data, "")
            assert marker in analyze("structure", data, "")
            with self.assertRaises(ValueError):
                analyze(command, data[:13], "")
            with self.assertRaises(ValueError):
                analyze(command, b"other", "")

    def test_wave(self):
        data = _wav()
        result = analyze("wavinfo", data, "")
        assert "8000 Hz" in result
        assert "0.100 秒" in result
        assert "fmt " in analyze("structure", data, "")
        with self.assertRaises(ValueError):
            analyze("wavinfo", data[:-1], "")

    def test_pdf(self):
        data = b"%PDF-1.7\n1 0 obj\n<</Type /Pages>>\n2 0 obj\n<</Type/Page /Author (Alice)>>\ntrailer\n<</Encrypt 4 0 R>>\n%%EOF"
        result = analyze("pdfinfo", data, "")
        assert "PDF 1.7" in result
        assert "页对象：1" in result
        assert "加密标记：是" in result
        assert "Alice" not in analyze("structure", data, "")
        with self.assertRaises(ValueError):
            analyze("pdfinfo", data[:-5], "")

    def test_zip_metadata_only(self):
        data = _archive()
        with patch.object(zipfile.ZipFile, "open", side_effect=AssertionError):
            result = analyze("zipinfo", data, "")
            assert "13 条目" in result
            assert "说明.txt" in result
            assert "1000000" in result
            assert "脱敏" in result
            assert "notpublic" not in result
            assert "hidden" not in result
            assert "item-10.txt" not in result
            assert "item-10.txt" in analyze("structure", data, "2")
            assert "item-10.txt" in analyze("zipinfo", data, "2")
        for malformed in (
            data[:-1],
            data.replace(b"PK\x01\x02", b"oops"),
            b"PK\x03\x04",
        ):
            with self.assertRaises(ValueError):
                analyze("zipinfo", malformed, "")
