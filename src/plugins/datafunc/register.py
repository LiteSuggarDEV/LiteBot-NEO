import asyncio

from nonebot import on_command
from nonebot.adapters.onebot.v11 import Message, MessageEvent, MessageSegment
from nonebot.matcher import Matcher
from nonebot.params import CommandArg

from litebot_utils.tool_runner import execute, needs_reply
from src.plugins.menu.models import MatcherData

_images = asyncio.Semaphore(3)


def category(command: str) -> str:
    if command in {"color", "qr"}:
        return "image"
    if command in {"ipinfo", "cidr", "ipv6", "punycode"}:
        return "network"
    if command in {"base", "size", "bandwidth", "downloadtime", "temperature"}:
        return "calc"
    if command.split()[0] in {"json", "text", "time", "duration", "timediff", "uuid"}:
        return "dev"
    return "data"


def register(command: str, desc: str, syntax: str, example: str, *aliases: str):
    usage = f"{command} {syntax}".strip()
    image = command in ("color", "qr")
    state = MatcherData(
        rm_name=command,
        rm_command=command,
        rm_category=category(command),
        rm_desc=desc,
        rm_usage=usage,
        rm_examples=(f"{command} {example}".strip(),),
        rm_aliases=aliases,
        rm_image=image,
        rm_support_reply=command != "uuid",
        rm_max_length=16384 if command.startswith("json ") else None,
    )
    matcher_type = on_command(
        command, aliases=set(aliases), state=state.model_dump(), force_whitespace=True
    )

    @matcher_type.handle()
    async def run(event: MessageEvent, matcher: Matcher, args: Message = CommandArg()):
        text = args.extract_plain_text()
        reply = ""
        if event.reply and needs_reply(command, text):
            reply = event.reply.message.extract_plain_text()
        if image:
            async with _images:
                result = await asyncio.to_thread(execute, command, text, reply, usage)
        else:
            result = execute(command, text, reply, usage)
        if isinstance(result, bytes):
            await matcher.finish(MessageSegment.image(result, cache=False, proxy=False))
        else:
            await matcher.finish(MessageSegment.text(result))

    return run
