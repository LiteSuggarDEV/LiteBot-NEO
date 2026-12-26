# 使用标准库 unittest，不新增 pytest 依赖。
# ruff: noqa: PT027
import asyncio
import base64
import json
from time import time
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock, patch

from litebot_utils.network import dns, http, policy
from litebot_utils.network import minecraft as mc
from litebot_utils.network.policy import NetworkError


class Answer(list):
    def __init__(self, *values, ttl=60):
        super().__init__(SimpleNamespace(to_text=lambda v=v: v) for v in values)
        self.expiration = time() + ttl


class NetworkTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.config = SimpleNamespace(
            enabled=True,
            timeout=3,
            connect_timeout=1,
            max_concurrency=5,
            max_response_size=32,
        )
        self.enterContext(
            patch.object(
                policy, "settings", return_value=SimpleNamespace(network=self.config)
            )
        )
        self.enterContext(patch.object(dns, "_cache", dns.DNSCache(2)))
        self.resolve = self.enterContext(patch.object(dns.dns.asyncresolver, "resolve"))

    def test_policy(self):
        for addr in [
            "127.0.0.1",
            "10.0.0.1",
            "169.254.169.254",
            "100.64.0.1",
            "192.168.0.1",
            "::1",
            "ff02::1",
            "::ffff:127.0.0.1",
            "64:ff9b::1",
            "2002::1",
            "fe80::1%eth0",
            "224.0.0.1",
        ]:
            self.assertRaises(NetworkError, policy.public_ip, addr)
        for domain in [
            "localhost",
            "a.local",
            "a.internal",
            "a.com/",
            "a.com&b=c",
            "a.com:80",
            "a..com",
            "0x7f.0.0.1",
        ]:
            self.assertRaises(ValueError, policy.domain_name, domain)
        assert policy.domain_name("例子.COM.") == "xn--fsqu00a.com"
        assert mc.parse_address("[2606:4700:4700::1111]:19132") == (
            "2606:4700:4700::1111",
            19132,
        )
        for host in [
            "example.org:0",
            "example.org:65536",
            "user@host.com",
            "a.com:xyz",
        ]:
            self.assertRaises(ValueError, mc.parse_address, host)

    async def test_dns_coalescing_ttl_and_eviction(self):
        async def resolve(*args, **kwargs):
            await asyncio.sleep(0)
            return Answer("1.1.1.1")

        self.resolve.side_effect = resolve
        await asyncio.gather(
            dns.lookup("Example.COM", "a"), dns.lookup("example.com.", "A")
        )
        assert self.resolve.await_count == 1
        assert dns._cache.info()["hits"] == 1
        with patch.object(dns, "monotonic", return_value=10**12):
            await dns.lookup("example.com", "A")
        assert self.resolve.await_count == 2
        for kind in ("MX", "SRV"):
            await dns.lookup("example.com", kind)
        assert len(dns._cache.data) == 2
        assert ("example.com", "A") not in dns._cache.data

    async def test_negative_answers(self):
        self.resolve.side_effect = [
            dns.dns.resolver.NXDOMAIN(),
            Answer(ttl=0),
            Answer("1.1.1.1"),
        ]
        assert (await dns.lookup("example.com", "A")).error == "域名不存在"
        assert (await dns.lookup("example.com", "A")).error == "无此记录"
        assert (await dns.lookup("example.com", "A")).records == ("1.1.1.1",)

    async def test_mixed_records_fail_closed(self):
        self.resolve.side_effect = [Answer("1.1.1.1"), Answer("::1")]
        with self.assertRaises(NetworkError):
            await http.PublicResolver().resolve("api.mojang.com", 443)
        with self.assertRaises(NetworkError):
            await http.PublicResolver().resolve("untrusted.com", 443)

    async def test_srv_validation(self):
        self.resolve.side_effect = [
            Answer("0 1 25565 target.example.com."),
            Answer("10.1.2.3"),
            Answer(),
        ]
        with self.assertRaises(NetworkError):
            await mc.server_target("example.com", bedrock=False)
        assert self.resolve.await_args_list[1].args[0] == "target.example.com."

    async def test_pinned_mc_connections(self):
        self.resolve.side_effect = [Answer("1.1.1.1"), Answer()]
        with patch.object(mc, "BedrockServer") as server:
            server.return_value.async_status = AsyncMock()
            await mc.bedrock_status("example.com")
            server.assert_called_once_with("1.1.1.1", 19132, timeout=1)
        with (
            patch.object(mc, "_BoundedConnection") as conn,
            patch.object(mc, "AsyncServerPinger") as pinger,
        ):
            pinger.return_value.read_status = AsyncMock()
            await mc.java_status("example.com:25565")
            assert conn.call_args.args[0].host == "1.1.1.1"
            assert pinger.call_args.kwargs["address"].host == "example.com"

    async def test_java_size_limit(self):
        conn = mc._BoundedConnection(mc.Address("1.1.1.1", 25565))
        conn.remaining = 1
        with self.assertRaises(NetworkError):
            await conn.read(2)

    async def test_skin_disallows_external_urls(self):
        def profile(url):
            raw = json.dumps({"textures": {"SKIN": {"url": url}}}).encode()
            return {
                "properties": [
                    {"name": "textures", "value": base64.b64encode(raw).decode()}
                ]
            }

        with patch.object(mc, "get_json") as get, patch.object(mc, "get_png") as png:
            get.return_value = profile("https://example.com/texture/" + "a" * 64)
            with self.assertRaises(NetworkError):
                await mc.player_image("b" * 32, "skin")
            png.assert_not_awaited()
            get.return_value = profile(
                "http://textures.minecraft.net/texture/" + "a" * 64
            )
            await mc.player_image("b" * 32, "skin")
            png.assert_awaited_once_with("skin", "/texture/" + "a" * 64)

    async def test_http_size_and_redirects(self):
        async def chunks(size):
            yield b"a" * 25
            yield b"b" * 10

        with patch.object(http, "_client") as client:
            response = MagicMock(status=200, content_length=None, headers={})
            response.content.iter_chunked = chunks
            request = client.return_value.get
            request.return_value.__aenter__.return_value = response
            with self.assertRaises(NetworkError):
                await http.get_json("whois", "/api/whois", {"domain": "example.com"})
            assert request.call_args.kwargs["allow_redirects"] is False
            assert request.call_args.args[0] == "https://v2.xxapi.cn/api/whois"
            response.status = 302
            with self.assertRaises(NetworkError):
                await http.get_json("whois", "/api/whois")

    async def test_disabled(self):
        self.config.enabled = False
        with self.assertRaises(NetworkError):
            await dns.lookup("example.com", "A")
        with self.assertRaises(NetworkError):
            await mc.bedrock_status("1.1.1.1")
        with self.assertRaises(NetworkError):
            await mc.get_uuid("Steve")
        self.resolve.assert_not_called()

    async def test_retry_only_transient_status(self):
        with patch.object(http, "_client") as client:
            response = MagicMock(status=503)
            request = client.return_value.get
            request.return_value.__aenter__.return_value = response
            with self.assertRaises(policy.NetworkError):
                await http.get_json("whois", "/api/whois")
            assert request.call_count == 3
            response.status = 403
            with self.assertRaises(policy.NetworkError):
                await http.get_json("whois", "/api/whois")
            assert request.call_count == 4

    async def test_http_lifecycle(self):
        client = http._client()
        try:
            assert http._client() is client
            assert not client.trust_env
            assert client.connector.limit_per_host == 5
        finally:
            await http.close_http()
        assert client.closed

    async def test_reject_invalid_service_and_player(self):
        with patch.object(http, "_client") as client:
            with self.assertRaises(NetworkError):
                await http.get_json("other", "/profile")
            with self.assertRaises(ValueError):
                await mc.get_uuid("x/other")
            client.assert_not_called()

    async def test_timeout(self):
        self.config.timeout = 0.01

        async def stalled(*args, **kwargs):
            await asyncio.Event().wait()

        self.resolve.side_effect = stalled
        with self.assertRaises(TimeoutError):
            await dns.lookup("example.com", "A")
        assert not dns._cache.data
