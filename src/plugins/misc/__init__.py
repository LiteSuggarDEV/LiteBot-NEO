"""Prism: local, time-limited attachment inspection."""

import asyncio
import contextlib
import re

from nonebot import get_driver, on_command, on_message, on_notice, require
from nonebot.adapters.onebot.v11 import (
    Bot,
    GroupUploadNoticeEvent,
    Message,
    MessageEvent,
    MessageSegment,
)
from nonebot.matcher import Matcher
from nonebot.params import CommandArg
from nonebot.plugin import PluginMetadata

require("nonebot_plugin_orm")
require("src.plugins.menu")
from litebot_utils.files.receiver import receive
from litebot_utils.files.runner import analyze, slot
from litebot_utils.files.store import Scope, store
from litebot_utils.models import get_group_config
from litebot_utils.policy import disabled, safe_mode
from litebot_utils.settings import settings
from src.plugins.menu.models import MatcherData

__plugin_meta__ = PluginMetadata(
    name="Prism",
    description="文件与图像静态分析",
    usage="/misc upload 或引用图片 /steg rgb",
)

_WARNING = "QQ 图片可能经过压缩；分析原始字节请用群文件。"
_ERROR = "附件读取失败：仅支持协议端提供的受信任 QQ HTTPS 附件或内嵌图片。"


def scope(event: MessageEvent | GroupUploadNoticeEvent) -> Scope:
    return event.self_id, getattr(event, "group_id", 0), event.user_id


def images(message: Message) -> list[str]:
    return [
        str(seg.data.get("url") or seg.data.get("file") or "")
        for seg in message
        if seg.type == "image"
    ]


async def allowed(owner: Scope) -> bool:
    if not settings().misc.enabled or await safe_mode():
        return False
    if owner[1]:
        blocked = await disabled(owner[1])
        config = await get_group_config(owner[1])
        if (config and not config.switch) or blocked.intersection(
            {"misc", "category:misc"}
        ):
            return False
    return True


def saved(owner: Scope, data: bytes, image: bool) -> str:
    key = store.save(owner, data, image)
    return (
        f"已暂存 {len(data)} B，{settings().misc.session_ttl} 秒有效。使用 /fileinfo {key}"
        + ("\n" + _WARNING if image else "")
    )


@on_message(priority=6, block=False).handle()
async def capture(event: MessageEvent, matcher: Matcher):
    owner = scope(event)
    if owner not in store.pending or event.get_plaintext().strip():
        return
    sources = images(event.message)
    if not sources or not store.claim(owner) or not await allowed(owner):
        return
    try:
        async with slot():
            result = saved(owner, await receive(sources[0]), True)
    except Exception:
        result = _ERROR
    await matcher.finish(MessageSegment.text(result))


@on_notice(priority=6, block=False).handle()
async def upload(event: GroupUploadNoticeEvent, bot: Bot, matcher: Matcher):
    owner = scope(event)
    if not store.claim(owner) or not await allowed(owner):
        return
    if not 0 < event.file.size <= settings().misc.max_file_size:
        await matcher.finish("文件为空或超过限制")
    try:
        async with slot():
            response = await bot.call_api(
                "get_group_file_url",
                group_id=event.group_id,
                file_id=event.file.id,
                busid=event.file.busid,
            )
            data = await receive(response["url"])
            if len(data) != event.file.size:
                raise ValueError
            result = saved(owner, data, False)
    except Exception:
        result = _ERROR
    await matcher.finish(MessageSegment.text(result))


async def process(
    event: MessageEvent, command: str, args: str, message: Message
) -> str | bytes:
    owner = scope(event)
    sources = images(message) or (images(event.reply.message) if event.reply else [])
    if command == "misc":
        if args == "clear":
            store.clear(owner)
            return "已清理本会话的个人文件和上传请求"
        if args == "list":
            return store.listing(owner)
        if args != "upload":
            return (
                "/misc upload 暂存图片或群文件 · /misc list · /misc clear\n" + _WARNING
            )
        if not await allowed(owner):
            return "当前策略暂停上传"
        if not sources:
            store.request(owner)
            return (
                "60 秒内发送单张图片或群文件。仅本会话本人可用；/misc clear 可取消。\n"
                + _WARNING
            )
        async with slot():
            return saved(owner, await receive(sources[0]), True)
    if not settings().misc.enabled or await safe_mode():
        return "文件处理已暂停"
    async with slot():
        if sources:
            if len(sources) != (2 if command == "imgdiff" else 1):
                return (
                    "请提供两张同尺寸图片"
                    if command == "imgdiff"
                    else "一次只分析一张图片"
                )
            data = await receive(sources[0])
            other = await receive(sources[1]) if len(sources) == 2 else b""
            compressed = True
        else:
            key, _, args = args.partition(" ")
            if not re.fullmatch("[0-9a-fA-F]{8}", key):
                return f"请引用图片发送 /{command}，或先 /misc upload 再输入 /{command} <编号> [参数]"
            item = store.get(owner, key)
            data, compressed, other = item.data, item.compressed, b""
            if command == "imgdiff":
                second = store.get(owner, args.strip())
                other, args = second.data, ""
                compressed = compressed or second.compressed
        result = await analyze(command, data, args.strip(), other)
        if compressed and isinstance(result, str):
            return (_WARNING + "\n" + result)[: settings().security.max_output_length]
        return result


async def run(event: MessageEvent, matcher: Matcher, args: Message = CommandArg()):
    command = matcher.state["rm_command"]
    try:
        result = await process(event, command, args.extract_plain_text().strip(), args)
    except TimeoutError:
        result = "处理超时，任务已停止"
    except ValueError as exc:
        result = (
            str(exc)
            if not isinstance(exc, UnicodeError)
            and str(exc).startswith(("文件", "附件", "本会话", "已达", "临时", "上传"))
            else _ERROR
        )
    except Exception:
        result = _ERROR
    if isinstance(result, bytes):
        await matcher.finish(MessageSegment.image(result, cache=False, proxy=False))
    await matcher.finish(MessageSegment.text(result))


for name, description, syntax in (
    ("misc", "暂存附件、查看编号或清空", "upload|list|clear"),
    ("fileinfo", "文件签名、大小及摘要", ""),
    ("hexview", "十六进制与 ASCII 对照", "[偏移] [长度≤256]"),
    ("strings", "查看可打印字符串", "[页码]"),
    ("structure", "文件结构", "[页码]"),
    ("pnginfo", "PNG 块信息", ""),
    ("jpginfo", "JPEG 信息", ""),
    ("gifinfo", "GIF 信息", ""),
    ("wavinfo", "WAV 数据块", ""),
    ("zipinfo", "ZIP 目录（不解压）", "[页码]"),
    ("pdfinfo", "PDF 基础信息", ""),
    (
        "steg",
        "通道与位平面可视化",
        "info|rgb|planes red|plane blue 0|gray|invert|palette",
    ),
    ("histogram", "RGB 直方图", ""),
    ("exif", "安全的图片元数据摘要", ""),
    ("cleanmeta", "移除元数据并输出 PNG 首帧", ""),
    ("imgdiff", "比较同尺寸图片", "<第二个编号>"),
    ("barcode", "本地识别二维码与条码（脱敏预览）", ""),
    ("qrprep", "二维码图像预处理", "gray|invert|threshold 128"),
    ("audio", "PCM WAV 分析", "info|waveform|spectrum"),
):
    category = (
        "steg"
        if name in {"steg", "histogram", "exif", "cleanmeta", "imgdiff"}
        else "misc"
    )
    meta = MatcherData(
        rm_name=name,
        rm_command=name,
        rm_desc=description,
        rm_category=category,
        rm_usage=f"{name} {'[编号]' if name != 'misc' else ''} {syntax}".strip(),
        rm_image=name != "misc",
        rm_support_reply=True,
        rm_max_length=160,
    )
    on_command(name, state=meta.model_dump(), force_whitespace=True).handle()(run)


async def sweep():
    while True:
        await asyncio.sleep(5)
        store.expire()


_task: asyncio.Task | None = None


@get_driver().on_startup
async def start():
    global _task
    _task = asyncio.create_task(sweep())


@get_driver().on_shutdown
async def stop():
    if _task:
        _task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await _task
    store.clear()
