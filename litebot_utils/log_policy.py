import re

_SECRET = re.compile(
    r"(?i)(authorization|cookie|password|access[_-]?token|bot[_-]?token|secret)\b[\s'\"]*[:=].*"
)


def sanitize(record) -> None:
    # NoneBot logs the complete incoming event at SUCCESS, including reply text.
    name = record["name"] or ""
    if name.startswith("nonebot.message") and record["level"].name == "SUCCESS":
        record["message"] = "收到事件"
    elif record["exception"]:
        record["message"] = f"{record['function']}: {record['exception'].type.__name__}"
    else:
        record["message"] = _SECRET.sub(r"\1=[redacted]", record["message"])
    record["exception"] = None
