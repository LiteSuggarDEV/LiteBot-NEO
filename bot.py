import asyncio
import sys
from pathlib import Path

import nonebot
from dotenv import load_dotenv
from nonebot.adapters.onebot.v11 import Adapter
from nonebot.log import logger_id

from litebot_utils.log_policy import sanitize

if not Path(".env").exists() and Path(".env.example").exists():
    load_dotenv(".env.example")
load_dotenv()
nonebot.logger.remove(logger_id)
nonebot.logger.configure(patcher=sanitize)
nonebot.logger.add(sys.stdout, level="INFO", diagnose=False, backtrace=False)
nonebot.logger.add(
    "logs/{time:YYYY-MM-DD}.log",
    level="WARNING",
    rotation="00:00",
    retention="14 days",
    encoding="utf-8",
    diagnose=False,
    backtrace=False,
)
nonebot.init(
    _env_file=(".env.example", ".env", ".env.prod")
    if not Path(".env").exists()
    else None
)
nonebot.logger.configure(patcher=sanitize)
nonebot.get_driver().register_adapter(Adapter)
nonebot.load_from_toml("pyproject.toml")
required = {
    "manager",
    "group",
    "datafunc",
    "crypto",
    "misc",
    "menu",
    "web",
    "LiteBot",
    "nonebot_plugin_mclib",
}
if missing := required - {p.name for p in nonebot.get_loaded_plugins()}:
    raise RuntimeError(f"Required plugins unavailable: {sorted(missing)}")


async def upgrade() -> None:
    import nonebot_plugin_orm as orm
    from alembic import command
    from alembic.config import Config
    from sqlalchemy.util import greenlet_spawn

    orm._init_orm()
    config = Config(attributes={"engines": orm._engines, "metadatas": orm._metadatas})
    config.set_main_option("script_location", "migrations")
    try:
        await greenlet_spawn(command.upgrade, config, "head")
    finally:
        for engine in orm._engines.values():
            await engine.dispose()


if __name__ == "__main__":
    if sys.argv[1:] == ["--upgrade"]:
        asyncio.run(upgrade())
    elif sys.argv[1:]:
        raise SystemExit("Usage: python bot.py [--upgrade]")
    else:
        nonebot.run()
