from nonebot.adapters.onebot.v11 import MessageSegment


def result_message(text: str) -> MessageSegment:
    return MessageSegment.text(text if len(text) <= 4096 else text[:4088] + "\n…已截断")
