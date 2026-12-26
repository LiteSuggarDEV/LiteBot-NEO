from uuid import uuid4

from .settings import settings
from .tool_clock import clock
from .tool_codecs import ALGORITHMS, codec, digest
from .tool_convert import convert, network
from .tool_images import image_tool
from .tool_structured import json_tool, lines_tool

CODECS = ("base32", "base64", "base64url", "hex", "unicode", "punycode")


def _run(command: str, text: str) -> str | bytes:
    if command == "uuid":
        if text:
            raise ValueError
        return str(uuid4())
    if not text and command != "time":
        raise ValueError
    if command in CODECS:
        method, data = text.split(maxsplit=1)
        return codec(command, method.lower(), data)
    if command.startswith(("url ", "html ")):
        name, method = command.split()
        return codec(name, method, text)
    if command in ALGORITHMS:
        return digest(command, text)
    if command == "hash":
        fields = text.split(maxsplit=1)
        name = fields[0].lower().replace("-", "")
        if name in ALGORITHMS and len(fields) == 2:
            return digest(name, fields[1])
        return "\n".join(f"{item}: {digest(item, text)}" for item in ALGORITHMS)
    if command.startswith("json "):
        return json_tool(command.split()[1], text)
    if command.startswith("text "):
        return lines_tool(command.split()[1], text)
    if command in ("color", "qr"):
        return image_tool(command, text)
    if command in ("time", "timediff", "duration"):
        return clock(command, text)
    if command in ("ipinfo", "ipv6", "cidr"):
        return network(command, text)
    return convert(command, text)


def needs_reply(command: str, text: str) -> bool:
    if command == "uuid":
        return False
    if not text.strip():
        return True
    if len(text.split(maxsplit=1)) != 1:
        return False
    return command in (*CODECS, "json get") or (
        command == "hash" and text.strip().lower() in ALGORITHMS
    )


def execute(command: str, args: str, reply: str = "", usage: str = "") -> str | bytes:
    limits = settings().security
    maximum = limits.max_input_length
    if command.startswith("json "):
        maximum = min(16384, maximum * 4)
    if len(args) > maximum:
        return f"输入过长，最多 {maximum} 字符"
    text = args.strip()
    if reply and needs_reply(command, text):
        if len(reply) + len(text) + bool(text) > maximum:
            return f"输入过长，最多 {maximum} 字符"
        text = f"{text} {reply}" if text else reply
    try:
        output = _run(command, text)
        if isinstance(output, bytes):
            return output
        output.encode("utf-8")
        output = output or "（空文本）"
    except (ValueError, ArithmeticError, LookupError, RecursionError, OSError):
        output = f"输入格式错误或超出范围，用法：{usage or command}"
    if len(output) > limits.max_output_length:
        return f"输出过长，最多 {limits.max_output_length} 字符，请缩短输入"
    return output
