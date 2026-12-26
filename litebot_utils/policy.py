"""Persistent switches and audit metadata. No command arguments are logged."""

from datetime import UTC, datetime, timedelta

from async_lru import alru_cache
from nonebot_plugin_orm import Model, get_session
from sqlalchemy import BigInteger, Boolean, Integer, String, delete, select
from sqlalchemy.orm import Mapped, mapped_column

from .cache import register_cache
from .settings import settings


class Switch(Model):
    __tablename__ = "litebot_switch"
    scope: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), primary_key=True)


class Audit(Model):
    __tablename__ = "litebot_audit"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor: Mapped[int] = mapped_column(BigInteger)
    scope: Mapped[int] = mapped_column(BigInteger)
    action: Mapped[str] = mapped_column(String(100))
    success: Mapped[bool] = mapped_column(Boolean)
    timestamp: Mapped[int] = mapped_column(BigInteger, index=True)


@alru_cache(maxsize=1024, ttl=10)
async def disabled(scope: int) -> frozenset[str]:
    async with get_session() as session:
        return frozenset(
            await session.scalars(select(Switch.name).where(Switch.scope == scope))
        )


register_cache("switches", disabled)


async def safe_mode() -> bool:
    return settings().security.safe_mode or "safe" in await disabled(0)


def record(actor: int, scope: int, action: str, success: bool) -> Audit:
    return Audit(
        actor=actor,
        scope=scope,
        action=action[:100],
        success=success,
        timestamp=int(datetime.now(UTC).timestamp()),
    )


async def change(actor: int, scope: int, name: str, block: bool) -> None:
    async with get_session() as session:
        if name == "*" and scope and not block:
            await session.execute(delete(Switch).where(Switch.scope == scope))
        elif block:
            await session.merge(Switch(scope=scope, name=name))
        else:
            await session.execute(
                delete(Switch).where(Switch.scope == scope, Switch.name == name)
            )
        session.add(record(actor, scope, ("set:" if block else "unset:") + name, True))
        await session.commit()
        disabled.cache_invalidate(scope)


async def audit(actor: int, scope: int, action: str, success: bool) -> None:
    async with get_session() as session:
        session.add(record(actor, scope, action, success))
        await session.commit()


async def recent(limit: int, field: str = "", target: int = 0) -> str:
    stmt = select(Audit).order_by(Audit.id.desc()).limit(min(30, max(1, limit)))
    if field == "user":
        stmt = stmt.where(Audit.actor == target)
    elif field == "group":
        stmt = stmt.where(Audit.scope == target)
    async with get_session() as session:
        rows = await session.scalars(stmt)
        return (
            "\n".join(
                f"{datetime.fromtimestamp(r.timestamp, UTC):%m-%d %H:%M}Z {r.actor}@{r.scope} {r.action} {'✓' if r.success else '×'}"
                for r in rows
            )
            or "暂无管理记录"
        )


async def prune_audit() -> None:
    cutoff = int((datetime.now(UTC) - timedelta(days=30)).timestamp())
    async with get_session() as session:
        await session.execute(delete(Audit).where(Audit.timestamp < cutoff))
        await session.commit()
