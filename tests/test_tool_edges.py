import unittest
from unittest.mock import patch

from litebot_utils.settings import Security, Settings
from litebot_utils.tool_runner import execute


class LocalToolEdges(unittest.TestCase):
    def test_reply_and_explicit_text(self):
        assert execute("hash", "sha1", "abc") == execute("sha1", "abc")
        assert execute("hash", "md5 abc", "def") == execute("md5", "abc")
        assert execute("json format", "", '{"a":1}') == '{\n  "a": 1\n}'
        assert "UTF-8 字节：5" in str(execute("text count", "", "中\na"))
        assert "True" in str(execute("ipinfo", "", "127.0.0.1"))

    def test_time_and_units(self):
        assert "1小时 30分" in str(execute("duration", "1h30m"))
        assert "1分 20秒" in str(execute("downloadtime", "1GB 100Mbps"))
        dates = "2026-01-01T00:00:00Z 2026-01-01T09:00:00+08:00"
        assert "1小时" in str(execute("timediff", dates))
        assert execute("time", "1700000000000") == execute("time", "1700000000")

    def test_runtime_settings(self):
        limits = Settings(security=Security(max_input_length=32, max_output_length=128))
        with patch("litebot_utils.tool_runner.settings", return_value=limits):
            assert "输入过长" in str(execute("base64", "encode", "x" * 26))
            assert "输出过长" in str(execute("unicode", "encode", "中" * 25))
            assert "输入过长" in str(execute("json check", "", "x" * 129))

    def test_invalid_inputs(self):
        for name, value in (
            ("url decode", "%GG"),
            ("unicode", r"decode \uD800"),
            ("color", "256 0 0"),
            ("temperature", "-1K"),
            ("cidr", "127.0.0.1/33"),
            ("base", "2 37 10"),
        ):
            assert "错误" in str(execute(name, value)), name
