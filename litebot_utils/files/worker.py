"""One fixed analysis job per interpreter. Framing uses raw bytes, not pickle."""

import os
import sys
from pathlib import Path

MAX = 10 * 1024 * 1024


def main():
    if sys.platform == "linux":
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (768 * 1024**2, 768 * 1024**2))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    command, args, length = sys.argv[1:]
    size = int(length)
    if not 0 < size <= MAX:
        raise ValueError
    first = sys.stdin.buffer.read(size)
    other = sys.stdin.buffer.read(MAX + 1)
    if len(other) > MAX or len(first) != size:
        raise ValueError
    if command in {"audio", "barcode", "qrprep"}:
        from litebot_utils import prism_media

        result = prism_media.analyze(command, first, args)
    elif command in {"steg", "histogram", "exif", "cleanmeta", "imgdiff"}:
        from litebot_utils import prism_image

        result = prism_image.analyze(command, first, args, other or None)
    else:
        from litebot_utils import prism_file

        result = prism_file.analyze(command, first, args)
    if isinstance(result, str):
        return b"T" + result[:16384].encode("utf-8", "replace")
    if len(result) > MAX or not result.startswith(b"\x89PNG"):
        raise ValueError
    return b"P" + result


if __name__ == "__main__":
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    try:
        output = main()
    except (ValueError, OSError, LookupError, ArithmeticError):
        output = b"E"
    sys.stdout.buffer.write(output)
