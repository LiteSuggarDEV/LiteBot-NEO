import re
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

LOCAL = ZoneInfo("Asia/Shanghai")


def parse_time(text: str) -> datetime:
    text = text.strip()
    if not text or text.lower() == "now":
        return datetime.now(LOCAL)
    if re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", text):
        stamp = float(text)
        if len(text.lstrip("-").split(".")[0]) == 13:
            stamp /= 1000
        return (datetime(1970, 1, 1, tzinfo=UTC) + timedelta(seconds=stamp)).astimezone(
            LOCAL
        )
    date = datetime.fromisoformat(text)
    return date.astimezone(LOCAL) if date.tzinfo else date.replace(tzinfo=LOCAL)


def duration(seconds: float) -> str:
    days, rem = divmod(round(abs(seconds), 3), 86400)
    hours, rem = divmod(rem, 3600)
    minutes, rem = divmod(rem, 60)
    sign = "-" if seconds < 0 else ""
    return f"{sign}{int(days)}天 {int(hours)}小时 {int(minutes)}分 {rem:g}秒"


def clock(action: str, text: str) -> str:
    if action == "time":
        dt = parse_time(text)
        return f"上海时间：{dt.isoformat(' ')}\nUnix 秒：{dt.timestamp():.3f}"
    if action == "timediff":
        if "|" in text:
            left, right = text.split("|")
        else:
            parts = text.split()
            if len(parts) == 4:
                left, right = " ".join(parts[:2]), " ".join(parts[2:])
            else:
                left, right = parts
        seconds = abs(parse_time(right).timestamp() - parse_time(left).timestamp())
    elif re.fullmatch(r"-?\d+(?:\.\d+)?", text):
        seconds = float(text)
    else:
        compact = text.lower().replace(" ", "")
        if not re.fullmatch(r"(?:\d+(?:\.\d+)?[dhms])+", compact):
            raise ValueError
        units = {"d": 86400, "h": 3600, "m": 60, "s": 1}
        seconds = sum(
            float(n) * units[u]
            for n, u in re.findall(r"(\d+(?:\.\d+)?)([dhms])", compact)
        )
    return f"{duration(seconds)}（{seconds:.3f} 秒）"
