import json
import math
import re


def _finite(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError
    return number


def _get(data, path: str):
    path = path.removeprefix("$.")
    if not re.fullmatch(r"(?:[^.\[\]]+|\[[0-9]+\])(?:\.[^.\[\]]+|\[[0-9]+\])*", path):
        raise ValueError
    for part in re.findall(r"[^.\[\]]+", path):
        if isinstance(data, list) and part.isdecimal():
            data = data[int(part)]
        elif isinstance(data, dict):
            data = data[part]
        else:
            raise ValueError
    return data


def json_tool(action: str, text: str) -> str:
    if action == "get":
        path, text = text.split(maxsplit=1)
    try:
        data = json.loads(text, parse_constant=_finite, parse_float=_finite)
    except json.JSONDecodeError as exc:
        return f"JSON 无效：第 {exc.lineno} 行第 {exc.colno} 列"
    except (ValueError, RecursionError):
        return "JSON 无效或数值、嵌套层数超过限制"
    # Bound indentation amplification for deeply nested arrays/objects.
    stack = [(data, 0)]
    while stack:
        item, level = stack.pop()
        if level >= 32 and isinstance(item, (dict, list)):
            return "JSON 嵌套超过 32 层"
        if isinstance(item, (dict, list)):
            values = item.values() if isinstance(item, dict) else item
            stack.extend((child, level + 1) for child in values)
    if action == "check":
        return "JSON 有效"
    if action == "get":
        try:
            data = _get(data, path)
        except (LookupError, ValueError):
            return "JSON 路径无效或不存在"
        if isinstance(data, str):
            return data
    if action == "format":
        return json.dumps(data, ensure_ascii=False, indent=2)
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def lines_tool(action: str, text: str) -> str:
    lines = text.splitlines()
    if action == "count":
        return (
            f"字符：{len(text)}，UTF-8 字节：{len(text.encode())}\n"
            f"行数：{len(lines)}，空白分词：{len(text.split())}"
        )
    if action == "unique":
        return "\n".join(dict.fromkeys(lines))
    return "\n".join(sorted(lines))
