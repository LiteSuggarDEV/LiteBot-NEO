"""Event-loop-local, bounded, expiring attachments; IDs are not credentials."""

import secrets
import time
from dataclasses import dataclass

from ..settings import settings

Scope = tuple[int, int, int]  # bot, group (0 for private), sender


@dataclass(frozen=True, slots=True)
class Item:
    scope: Scope
    data: bytes
    expires: float
    compressed: bool


class Store:
    def __init__(self):
        self.items: dict[str, Item] = {}
        self.pending: dict[Scope, float] = {}
        self.total = 0

    def expire(self):
        now = time.monotonic()
        for key, item in list(self.items.items()):
            if item.expires <= now:
                self.total -= len(self.items.pop(key).data)
        self.pending = {k: v for k, v in self.pending.items() if v > now}

    def request(self, scope: Scope):
        self.expire()
        if len(self.pending) >= 512 and scope not in self.pending:
            raise ValueError("上传队列已满")
        self.pending[scope] = time.monotonic() + 60

    def claim(self, scope: Scope) -> bool:
        return self.pending.pop(scope, 0) > time.monotonic()

    def save(self, scope: Scope, data: bytes, compressed: bool = False) -> str:
        self.expire()
        limits = settings().misc
        count = sum(
            i.scope[0] == scope[0] and i.scope[2] == scope[2]
            for i in self.items.values()
        )
        if count >= limits.max_files_per_user:
            raise ValueError("已达个人文件上限，请用 /misc clear 清理原会话")
        if not 0 < len(data) <= limits.max_file_size:
            raise ValueError("文件为空或超过大小限制")
        if len(self.items) >= 1024 or self.total + len(data) > limits.max_total_storage:
            raise ValueError("临时存储已满，请稍后重试")
        key = secrets.token_hex(4).upper()
        while key in self.items:
            key = secrets.token_hex(4).upper()
        self.items[key] = Item(
            scope, data, time.monotonic() + limits.session_ttl, compressed
        )
        self.total += len(data)
        return key

    def get(self, scope: Scope, key: str) -> Item:
        self.expire()
        item = self.items.get(key.upper())
        if not item or item.scope != scope:
            raise ValueError("本会话没有该文件或文件已过期")
        return item

    def listing(self, scope: Scope) -> str:
        self.expire()
        return (
            "\n".join(
                f"{k} · {len(i.data)} B · 剩余 {max(0, int(i.expires - time.monotonic()))} 秒"
                for k, i in self.items.items()
                if i.scope == scope
            )
            or "本会话没有临时文件"
        )

    def clear(self, scope: Scope | None = None):
        for key, item in list(self.items.items()):
            if scope is None or item.scope == scope:
                self.total -= len(self.items.pop(key).data)
        if scope is None:
            self.pending.clear()
        else:
            self.pending.pop(scope, None)


store = Store()
