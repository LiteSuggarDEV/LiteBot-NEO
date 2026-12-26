from nonebot import on_command
from nonebot.adapters.onebot.v11 import Message, MessageEvent, MessageSegment
from nonebot.matcher import Matcher
from nonebot.params import CommandArg
from nonebot.plugin import PluginMetadata

from litebot_utils.prism_text import CHARSETS, execute, needs_reply
from litebot_utils.settings import settings
from src.plugins.menu.models import MatcherData

__plugin_meta__ = PluginMetadata(
    name="古典密码与编码",
    description="本地文本工具；古典密码仅作正向教学演示，不用于保护敏感数据。",
    usage="可用回复消息代替最后的文本参数。",
    type="application",
)


def _register(name: str, desc: str, syntax: str, example: str) -> None:
    usage = f"{name} {syntax}"
    state = MatcherData(
        rm_name=name,
        rm_command=name,
        rm_category="crypto",
        rm_desc=desc,
        rm_usage=usage,
        rm_examples=(f"{name} {example}",),
        rm_support_reply=True,
    )
    command = on_command(name, state=state.model_dump(), force_whitespace=True)

    @command.handle()
    async def run(event: MessageEvent, matcher: Matcher, args: Message = CommandArg()):
        limits = settings().security
        text = args.extract_plain_text()
        reply = ""
        if (
            event.reply
            and len(text) <= limits.max_input_length
            and needs_reply(name, text)
        ):
            reply = event.reply.message.extract_plain_text()
        result = execute(
            name,
            text,
            reply,
            usage,
            max_input=limits.max_input_length,
            max_output=limits.max_output_length,
        )
        await matcher.finish(MessageSegment.text(result))


_register("caesar", "凯撒加密", "<整数偏移> <文本>", "3 Hello")
_register("vigenere", "维吉尼亚加密", "<英文密钥> <文本>", "LEMON ATTACK AT DAWN")
_register("railfence", "栅栏加密（之字形）", "<栏数 2-128> <文本>", "3 WEAREDISCOVERED")
_register("atbash", "英文字母镜像加密", "<文本>", "Hello")
_register("bacon", "培根加密（26 字母版）", "<英文文本>", "ABC")
_register(
    "polybius", "波利比奥斯方阵（I/J 合并，行列从 1 开始）", "<英文文本>", "Hello"
)
_register("affine", "仿射加密", "<与 26 互素的 a> <整数 b> <文本>", "5 8 AFFINECIPHER")
_register(
    "playfair",
    "Playfair 加密（I/J 合并，X 或 Q 补位）",
    "<英文密钥> <英文文本>",
    "MONARCHY INSTRUMENTS",
)
for _name, _desc in (
    ("base58", "Base58（Bitcoin 字母表）"),
    ("base62", "Base62（0-9A-Za-z）"),
    ("base85", "Base85（Git 字母表）"),
    ("ascii85", "Ascii85（无边界符）"),
    ("base32hex", "Base32hex"),
):
    _register(_name, _desc + " UTF-8 编解码", "encode|decode <文本>", "encode 你好")
_register("morse", "摩斯码（空格分字，/ 分词）", "encode|decode <文本>", "encode SOS")
_register(
    "charset",
    "字符集与十六进制互转：" + ", ".join(CHARSETS),
    "encode|decode <字符集> <文本或十六进制>",
    "encode gbk 中文",
)
_register("endian", "查看无符号大小端数值和逆序字节", "<1-16 字节十六进制>", "01 02")
_register("bytes", "查看 UTF-8 字节、十六进制和十进制", "<文本>", "你好")
