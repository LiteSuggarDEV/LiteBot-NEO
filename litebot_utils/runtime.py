"""Bounded, process-local telemetry, without message content or user IDs."""

import math
import time
from collections import Counter, OrderedDict, deque
from datetime import UTC, datetime
from hashlib import blake2s

import psutil

from .cache import cache_stats
from .settings import settings
from .token_bucket import TokenBucket

started = time.monotonic()
process = psutil.Process()
process.cpu_percent()
days: OrderedDict[str, Counter[str]] = OrderedDict()
latency: deque[float] = deque(maxlen=2048)
errors: OrderedDict[str, tuple[str, int]] = OrderedDict()
failures: dict[str, deque[float]] = {}
paused: dict[str, float] = {}
loop_delay = 0.0


def record_command(name: str, start: float, error: Exception | None) -> str:
    day = datetime.now(UTC).date().isoformat()
    days.setdefault(day, Counter())[name] += 1
    if len(days) > 30:
        days.popitem(last=False)
    latency.append((time.monotonic() - start) * 1000)
    if error is None:
        failures.pop(name, None)
        return ""
    label = f"{name}: {type(error).__name__}"
    code = "E-" + blake2s(label.encode(), digest_size=4).hexdigest().upper()
    errors[code] = (label, errors.get(code, ("", 0))[1] + 1)
    errors.move_to_end(code)
    if len(errors) > 100:
        errors.popitem(last=False)
    now = time.monotonic()
    times = failures.setdefault(name, deque(maxlen=10))
    times.append(now)
    if len(times) == 10 and now - times[0] <= 60:
        paused[name] = now + 300
        times.clear()
    return code


def totals(period: int = 1) -> Counter[str]:
    today = datetime.now(UTC).date()
    result = Counter()
    for day, counts in days.items():
        if (today - datetime.fromisoformat(day).date()).days < period:
            result.update(counts)
    return result


def status_text(detail: bool = False) -> str:
    elapsed = int(time.monotonic() - started)
    average = sum(latency) / max(1, len(latency))
    lines = [
        "LiteBot NEO · v0.3.0",
        f"运行 {elapsed // 86400} 天 {elapsed // 3600 % 24} 小时 {elapsed // 60 % 60} 分钟",
        f"今日调用 (UTC) {totals().total()} · 平均 {average:.1f} ms",
    ]
    if detail:
        p95 = sorted(latency)[math.ceil(len(latency) * 0.95) - 1] if latency else 0
        caches = cache_stats().values()
        hits = sum(c["hits"] for c in caches)
        requests = hits + sum(c["misses"] for c in caches)
        lines.extend(
            [
                f"进程 CPU {process.cpu_percent():.1f}% · 内存 {process.memory_info().rss / 1048576:.1f} MiB",
                f"P95 {p95:.1f} ms · 事件循环 {loop_delay:.1f} ms",
                f"缓存 {sum(c['currsize'] for c in caches)} 条 · 命中 {hits / max(1, requests):.1%}",
                f"近期异常 {sum(count for _, count in errors.values())} 次",
            ]
        )
    return "\n".join(lines)


class Limiter:
    def __init__(self) -> None:
        self.buckets: OrderedDict[tuple, TokenBucket] = OrderedDict()

    def take(self, key: tuple, capacity: int, interval: float) -> int:
        bucket = self.buckets.get(key)
        if (
            not bucket
            or bucket.capacity != capacity
            or bucket.rate != capacity / interval
        ):
            bucket = self.buckets[key] = TokenBucket(capacity / interval, capacity)
        self.buckets.move_to_end(key)
        if len(self.buckets) > 16384:
            self.buckets.popitem(last=False)
        return 0 if bucket.consume() else math.ceil((1 - bucket.tokens) / bucket.rate)

    def check(
        self, uid: int, gid: int, name: str, kind: str, safe: bool, cooldown: float
    ) -> int:
        limits = settings().rate_limit
        if not limits.enabled and not safe:
            return 0
        interval = limits.interval * (2 if safe else 1)
        checks: list[tuple[tuple, int, float]] = [
            (("user", uid), limits.user_capacity, interval)
        ]
        if kind in {"network", "image"}:
            checks.append(((kind, uid), getattr(limits, kind + "_capacity"), interval))
        if cooldown > 0:
            checks.append(((name, uid, "cooldown"), 1, cooldown))
        if gid:
            checks.append((("group", gid), limits.group_capacity, interval))
        for key, capacity, period in checks:
            if delay := self.take(key, capacity, period):
                return delay
        return 0
