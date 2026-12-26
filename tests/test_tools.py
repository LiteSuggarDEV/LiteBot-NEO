import unittest
from uuid import UUID

from litebot_utils.tool_runner import execute


class ToolTests(unittest.TestCase):
    def test_codecs(self):
        for command in ("base32", "base64", "base64url", "hex", "unicode", "punycode"):
            source = "例子.测试" if command == "punycode" else "Hi 你好"
            encoded = execute(command, "encode", source)
            assert isinstance(encoded, str)
            assert execute(command, "decode", encoded) == source, command
        for command in ("url", "html"):
            encoded = execute(command + " encode", "<测试> &")
            assert isinstance(encoded, str)
            assert execute(command + " decode", encoded) == "<测试> &"

    def test_reply_and_limits(self):
        assert execute("base64", "encode a", "b") == "YQ=="
        assert execute("base64", "encode", "b") == "Yg=="
        assert "输入过长" in str(execute("base64", "encode", "x" * 4097))
        assert "输出过长" in str(execute("hex", "encode", "a" * 3000))
        assert "错误" in str(execute("base64", "decode /w=="))
        assert execute("text unique", "", "b\na\nb") == "b\na"
        assert execute("text sort", "b\na") == "a\nb"

    def test_json(self):
        assert execute("json get", "a[0]", '{"a":[42]}') == "42"
        assert execute("json minify", '{ "a": 1 }') == '{"a":1}'
        assert execute("json check", '"' + "a" * 5000 + '"') == "JSON 有效"
        assert "32" in str(execute("json check", "[" * 33 + "]" * 33))
        assert "无效" in str(execute("json check", "NaN"))
        assert "行" in str(execute("json check", "{"))

    def test_scalar_tools(self):
        assert UUID(str(execute("uuid", ""))).version == 4
        for name, arg, expected in (
            ("base", "16 10 FF", "255"),
            ("size", "1GiB", "1073741824"),
            ("temperature", "32F", "0.00 °C"),
            ("bandwidth", "100Mbps", "12.5 MB/s"),
            ("time", "0", "1970-01-01"),
            ("cidr", "192.168.1.2/24", "192.168.1.0"),
            ("ipv6", "::1", "0001"),
            ("crc32", "123456789", "cbf43926"),
            ("sha512", "abc", "ddaf35a1"),
            ("sha256", "abc", "ba7816bf"),
        ):
            assert expected.lower() in str(execute(name, arg)).lower(), (
                name,
                execute(name, arg),
            )
        assert "错误" in str(execute("downloadtime", "1GB 0Mbps"))

    def test_images(self):
        for name, text in [("qr", "test"), ("color", "#3366ff")]:
            result = execute(name, text)
            assert isinstance(result, bytes)
            assert result.startswith(b"\x89PNG")
