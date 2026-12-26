from pathlib import Path
from textwrap import wrap

from nonebot.adapters.onebot.v11 import MessageSegment
from nonebot_plugin_localstore import get_config_dir

from litebot_utils.render import MAX_ROWS, RenderUnavailable, render_card

MAX_PAGE_BYTES = 32 * 1024


def local_page(name: str) -> tuple[str, ...]:
    return read_page(get_config_dir("LiteBot") / "pages", name)


def read_page(directory: Path, name: str) -> tuple[str, ...]:
    """Only enumerate immediate regular files. No user input enters a filesystem path."""
    if directory.is_symlink():
        raise ValueError("页面目录不可用")
    directory.mkdir(parents=True, exist_ok=True)
    pages = {
        path.stem: path
        for path in directory.glob("*.md")
        if not path.is_symlink() and path.is_file()
    }
    if name == "list":
        return tuple(sorted(pages)) or ("暂无页面",)
    if name not in pages:
        raise ValueError("页面不存在")
    with pages[name].open("rb") as file:
        data = file.read(MAX_PAGE_BYTES + 1)
    if len(data) > MAX_PAGE_BYTES:
        raise ValueError("页面过大（上限 32 KiB）")
    return tuple(data.decode("utf-8-sig").splitlines()) or ("空页面",)


def paginate(lines: tuple[str, ...], page: int) -> tuple[str, ...]:
    rows = []
    for line in lines:
        rows.extend(wrap(line, width=32, break_on_hyphens=False) or [""])
    size = MAX_ROWS - 1
    count = max(1, (len(rows) + size - 1) // size)
    if not 1 <= page <= count:
        raise ValueError(f"页码超出范围，共 {count} 页")
    visible = rows[(page - 1) * size : page * size]
    if count > 1:
        visible.append(f"  {page}/{count}  ·  末尾加 --page N 翻页")
    return tuple(visible)


def parse_page(arg: str) -> tuple[str, int]:
    parts = arg.rsplit(maxsplit=2)
    if len(parts) >= 2 and parts[-2] == "--page":
        if not parts[-1].isdecimal() or len(parts[-1]) > 5:
            raise ValueError("请输入有效页码")
        return (parts[0] if len(parts) == 3 else ""), int(parts[-1])
    return arg, 1


async def card_message(
    title: str, lines: tuple[str, ...], page: int = 1, *, plain: bool = False
) -> MessageSegment:
    try:
        rows = paginate(lines, page)
    except ValueError as exc:
        return MessageSegment.text(str(exc))
    if plain:
        return MessageSegment.text("\n".join((title, *rows)))
    try:
        return MessageSegment.image(await render_card(title[:22], rows))
    except (RenderUnavailable, OSError):
        return MessageSegment.text("\n".join((title, *rows)))
