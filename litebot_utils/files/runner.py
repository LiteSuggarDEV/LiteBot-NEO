import asyncio
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from ..settings import settings

_active = 0


@asynccontextmanager
async def slot():
    global _active
    config = settings().misc
    if not config.enabled or _active >= config.max_concurrency:
        raise ValueError("文件处理已暂停或繁忙，请稍后再试")
    _active += 1
    try:
        async with asyncio.timeout(config.task_timeout):
            yield
    finally:
        _active -= 1


async def analyze(
    command: str, data: bytes, args: str, other: bytes = b""
) -> str | bytes:
    limits = settings().misc
    if (
        not data
        or max(len(data), len(other)) > limits.max_file_size
        or len(args) > 128
        or chr(0) in args
    ):
        raise ValueError("文件或参数超限")
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper() in {"SYSTEMROOT", "WINDIR", "TMP", "TEMP", "LANG"}
    }
    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        "-I",
        "-B",
        str(Path(__file__).with_name("worker.py").resolve()),
        command,
        args,
        str(len(data)),
        env=env,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        result, _ = await proc.communicate(data + other)
    finally:
        if proc.returncode is None:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
            await proc.wait()
    if proc.returncode or result[:1] not in (b"T", b"P"):
        raise ValueError(f"文件格式、大小或参数不支持，请查看 /help {command}")
    if result.startswith(b"P"):
        return result[1:]
    text = result[1:].decode("utf-8", "replace")
    return text[: settings().security.max_output_length]
