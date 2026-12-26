# ruff: noqa: PT027
import asyncio
import unittest
from io import BytesIO
from unittest.mock import AsyncMock, MagicMock, patch

from PIL import Image

from litebot_utils.files import runner
from litebot_utils.files.receiver import receive
from litebot_utils.files.store import Store
from litebot_utils.network import http
from litebot_utils.network.policy import NetworkError


class SessionTests(unittest.IsolatedAsyncioTestCase):
    def test_isolation(self):
        db = Store()
        user = (1, 2, 3)
        key = db.save(user, b"test")
        assert db.get(user, key.lower()).data == b"test"
        for stranger in ((1, 0, 3), (1, 2, 4), (4, 2, 3)):
            with self.assertRaises(ValueError):
                db.get(stranger, key)
            assert key not in db.listing(stranger)
            db.clear(stranger)
        assert db.total == 4
        db.clear(user)
        assert not db.items
        assert not db.total

    def test_expiration_and_capacity(self):
        db = Store()
        owner = (1, 0, 1)
        with patch("time.monotonic", return_value=1):
            db.request(owner)
            assert db.claim(owner)
            assert not db.claim(owner)
            db.request(owner)
            for i in range(3):
                db.save((1, i, 1), b"data")
            with self.assertRaises(ValueError):
                db.save(owner, b"fourth")
        with patch("time.monotonic", return_value=62):
            assert not db.claim(owner)
        with patch("time.monotonic", return_value=302):
            db.expire()
            assert not db.total

    async def test_protocol_sources(self):
        assert await receive("base64://SGk=") == b"Hi"
        with patch.object(http, "_client") as client:
            for url in (
                "http://gchat.qpic.cn/a",
                "https://example.com/",
                "file:///tmp/a",
                "https://gchat.qpic.cn:444/a",
                "https://user@gchat.qpic.cn/a",
                "base64://!!",
            ):
                with self.assertRaises((NetworkError, ValueError)):
                    await receive(url)
            client.assert_not_called()
            reply = MagicMock(status=302, headers={}, content_length=None)
            get = client.return_value.get
            get.return_value.__aenter__.return_value = reply
            with self.assertRaises(NetworkError):
                await receive("https://gchat.qpic.cn/a")
            assert get.call_args.kwargs["allow_redirects"] is False

            async def chunks(size):
                yield b"12"
                yield b"34"

            reply.status = 200
            reply.content.iter_chunked = chunks
            with self.assertRaises(NetworkError):
                await http.attachment("https://gchat.qpic.cn/a", 3)

    async def test_worker(self):
        out = BytesIO()
        Image.new("RGB", (32, 32), "red").save(out, "PNG")
        data = out.getvalue()
        async with runner.slot():
            assert "PNG" in await runner.analyze("fileinfo", data, "")
            assert (await runner.analyze("steg", data, "rgb")).startswith(b"\x89PNG")
            assert (await runner.analyze("qrprep", data, "gray")).startswith(b"\x89PNG")
            assert (await runner.analyze("imgdiff", data, "", data)).startswith(
                b"\x89PNG"
            )
            with self.assertRaises(ValueError):
                await runner.analyze("steg", b"bad", "rgb")

    async def test_timeout_and_limit(self):
        async with runner.slot(), runner.slot():
            with self.assertRaises(ValueError):
                async with runner.slot():
                    self.fail("accepted excess work")
        proc = MagicMock(returncode=None, wait=AsyncMock())
        started = asyncio.Event()

        async def stalled(data):
            started.set()
            await asyncio.Event().wait()

        proc.communicate = stalled
        with patch.object(
            asyncio, "create_subprocess_exec", AsyncMock(return_value=proc)
        ):
            task = asyncio.create_task(runner.analyze("steg", b"x", "info"))
            await asyncio.wait_for(started.wait(), 1)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        proc.kill.assert_called_once()
        proc.wait.assert_awaited_once()
