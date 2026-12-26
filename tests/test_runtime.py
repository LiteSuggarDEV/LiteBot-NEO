import unittest
from pathlib import Path
from unittest.mock import patch

from litebot_utils import runtime, settings
from litebot_utils.log_policy import sanitize


class RuntimeTests(unittest.TestCase):
    def test_reload(self):
        previous = settings.settings()
        with (
            patch.object(Path, "exists", return_value=True),
            patch.object(Path, "read_text", return_value="[network]\ntimeout=-1"),
            self.assertRaises(ValueError),  # noqa: PT027 - unittest only
        ):
            settings.reload_settings()
        assert previous is settings.settings()
        with patch.dict("os.environ", {"LITEBOT_NETWORK__ENABLED": "false"}):
            assert not settings.read_settings().network.enabled

    def test_limits(self):
        limiter = runtime.Limiter()
        with patch("time.monotonic", return_value=10):
            for _ in range(3):
                assert not limiter.check(1, 2, "dns", "network", False, 0)
            assert limiter.check(1, 2, "dns", "network", False, 0) > 0
            assert not limiter.check(2, 2, "dns", "network", False, 0)
            assert not limiter.check(1, 2, "time", "text", False, 0)
        with patch("time.monotonic", return_value=25):
            assert not limiter.check(1, 2, "dns", "network", False, 0)

    def test_logs(self):
        for value in (
            "Authorization: Bearer private",
            "cookie=private",
            "access_token=private",
            "Password: private",
        ):
            record = {"name": "plugin", "exception": None, "message": value}
            sanitize(record)
            assert "private" not in record["message"]

    def test_breaker(self):
        with (
            patch.dict(runtime.errors, clear=True),
            patch.dict(runtime.days, clear=True),
            patch.dict(runtime.paused, clear=True),
            patch.dict(runtime.failures, clear=True),
        ):
            for _ in range(10):
                code = runtime.record_command(
                    "demo", runtime.time.monotonic(), ValueError("secret")
                )
            assert runtime.errors[code] == ("demo: ValueError", 10)
            assert runtime.paused["demo"] > runtime.time.monotonic()
