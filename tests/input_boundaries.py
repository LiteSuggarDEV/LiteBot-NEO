"""Offline canaries for the real OneBot matcher pipeline. No live QQ account."""

import base64
import json
from contextlib import ExitStack
from unittest.mock import patch
from urllib.parse import quote

from nonebot.adapters.onebot.v11 import Bot, Message, MessageSegment

from litebot_utils.policy import disabled, safe_mode


async def verify(send):
    marker = "PRISM_42 ; & | ' \" <marker> [CQ:at,qq=10001]\n/safe on"
    encoded = base64.b64encode(marker.encode()).decode()
    before = await disabled(789)
    assert not await safe_mode()
    checks = 0
    with ExitStack() as stack:
        guards = [
            stack.enter_context(patch(target, side_effect=AssertionError(target)))
            for target in (
                "os.system",
                "subprocess.Popen",
                "asyncio.create_subprocess_shell",
                "asyncio.create_subprocess_exec",
                "socket.socket.connect",
                "socket.getaddrinfo",
                "aiohttp.ClientSession._request",
                "dns.asyncresolver.Resolver.resolve",
            )
        ]
        api = stack.enter_context(
            patch.object(
                Bot, "call_api", side_effect=AssertionError("unexpected OneBot API")
            )
        )
        for uid, (text, reply) in enumerate(
            (
                ("/base64 decode " + encoded, None),
                ("/urldecode " + quote(marker, safe=""), None),
                (
                    "/json get value "
                    + json.dumps({"value": marker}).replace("[", "\\u005b"),
                    None,
                ),
                ("/base64 decode", Message(MessageSegment.text(encoded))),
                ("/base85 decode " + base64.b85encode(marker.encode()).decode(), None),
            ),
            start=8100,
        ):
            response = await send(text, uid=uid, reply=reply, segments=True)
            assert len(response) == 1, (text.split()[0], response)
            assert response[0].type == "text"
            assert response[0].data["text"] == marker, response[0].data["text"]
            checks += 1
        for uid, command in enumerate(
            ("ping", "PING", "httping", "wping", "curl", "wget", "md", "markdown"),
            start=8200,
        ):
            assert not await send(f"/{command} PRISM_42", uid=uid), command
            checks += 1
        for uid, text in enumerate(
            ("/safe on", "/config reload", "/cache clear all", "/禁用 dns"), start=8300
        ):
            assert not await send(text, uid=uid, group=True), text
            checks += 1
        assert "过长" in await send("/bytes " + "a" * 5000, uid=8400)
        assert "过长" in await send(
            "/base64 encode", uid=8401, reply=Message(MessageSegment.text("x" * 5000))
        )
        assert "不存在" in await send("/page PRISM_42/not-a-page", uid=8402)
        assert "本会话没有临时文件" in await send("/misc list", uid=8403)
        checks += 4
        assert not await safe_mode()
        assert await disabled(789) == before
        for guard in (*guards, api):
            guard.assert_not_called()
    print(f"Input boundaries: {checks} cases OK; no guarded calls or policy changes")
