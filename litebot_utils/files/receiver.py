import base64
import binascii

from ..network.http import attachment
from ..settings import settings


async def receive(source: str) -> bytes:
    """Only call with a protocol-provided field. Never accept paths or chat arguments."""
    limit = settings().misc.max_file_size
    if source.startswith("base64://"):
        if len(source) > 9 + 4 * ((limit + 2) // 3):
            raise ValueError("附件过大")
        try:
            raw = base64.b64decode(source[9:], validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError("附件编码无效") from exc
        if not 0 < len(raw) <= limit:
            raise ValueError("附件为空或过大")
        return raw
    if not settings().network.enabled:
        raise ValueError("网络功能已关闭")
    return await attachment(source, limit)
