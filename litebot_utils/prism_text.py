"""Local text tools. Classical ciphers are forward-only teaching examples."""

import base64
import math
import re
from itertools import cycle
from string import ascii_letters, ascii_uppercase, digits

SQUARE = ascii_uppercase.replace("J", "")
ALPHABETS = {
    "base58": "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz",
    "base62": digits + ascii_uppercase + ascii_letters[:26],
}
MORSE = dict(
    zip(
        ascii_uppercase + digits + ".,?!-/",
        (
            ".- -... -.-. -.. . ..-. --. .... .. .--- -.- .-.. -- -. --- .--. --.- .-. ... - ..- ...- .-- -..- -.-- --.. "
            "----- .---- ..--- ...-- ....- ..... -.... --... ---.. ----. .-.-.- --..-- ..--.. -.-.-- -....- -..-."
        ).split(),
        strict=True,
    )
)
CHARSETS = (
    "utf-8",
    "utf-16le",
    "utf-16be",
    "utf-32le",
    "utf-32be",
    "ascii",
    "latin-1",
    "gbk",
    "gb18030",
    "big5",
    "shift_jis",
)


def _letters(text: str) -> str:
    letters = "".join(c.upper() for c in text if c in ascii_letters)
    if not letters:
        raise ValueError
    return letters


def _playfair(key: str, text: str) -> str:
    board = "".join(dict.fromkeys(key.upper().replace("J", "I") + SQUARE))
    data = _letters(text).replace("J", "I")
    result = []
    i = 0
    while i < len(data):
        first = data[i]
        i += 1
        if i == len(data) or first == data[i]:
            second = "Q" if first == "X" else "X"
        else:
            second = data[i]
            i += 1
        r, c = divmod(board.index(first), 5)
        s, d = divmod(board.index(second), 5)
        if r == s:
            c, d = (c + 1) % 5, (d + 1) % 5
        elif c == d:
            r, s = (r + 1) % 5, (s + 1) % 5
        else:
            c, d = d, c
        result.extend((board[5 * r + c], board[5 * s + d]))
    return "".join(result)


def _integer(value: str) -> int:
    if not re.fullmatch(r"[+-]?[0-9]{1,9}", value):
        raise ValueError
    return int(value)


def _encrypt(name: str, params: list[str], text: str) -> str:
    if name == "railfence":
        count = _integer(params[0])
        if not 2 <= count <= 128:
            raise ValueError
        rows = [[] for _ in range(count)]
        period = 2 * (count - 1)
        for i, char in enumerate(text):
            pos = i % period
            rows[min(pos, period - pos)].append(char)
        return "".join("".join(row) for row in rows)
    if name == "bacon":
        return " ".join(
            f"{ascii_uppercase.index(c):05b}".replace("0", "A").replace("1", "B")
            for c in _letters(text)
        )
    if name == "polybius":
        return " ".join(
            str(11 + i // 5 * 10 + i % 5)
            for i in map(SQUARE.index, _letters(text).replace("J", "I"))
        )
    if name in ("vigenere", "playfair"):
        if not re.fullmatch("[A-Za-z]+", params[0]):
            raise ValueError
        if name == "playfair":
            return _playfair(params[0], text)
        multiplier = 1
        offsets = [ascii_uppercase.index(c) for c in params[0].upper()]
    elif name == "caesar":
        multiplier, offsets = 1, [_integer(params[0])]
    elif name == "affine":
        multiplier, offset = map(_integer, params)
        if math.gcd(multiplier, 26) != 1:
            raise ValueError
        offsets = [offset]
    elif name == "atbash":
        multiplier, offsets = -1, [25]
    else:
        raise ValueError
    shifts = cycle(offsets)
    output = []
    for char in text:
        if char in ascii_letters:
            start = ord("A" if char.isupper() else "a")
            char = chr(start + ((ord(char) - start) * multiplier + next(shifts)) % 26)
        output.append(char)
    return "".join(output)


def _radix(alphabet: str, encode: bool, text: str) -> str:
    # Leading zero bytes are separate from the integer representation.
    base = len(alphabet)
    if encode:
        raw = text.encode()
        zeros = len(raw) - len(raw.lstrip(b"\0"))
        value = int.from_bytes(raw, "big")
        chars = []
        while value:
            value, digit = divmod(value, base)
            chars.append(alphabet[digit])
        return alphabet[0] * zeros + "".join(reversed(chars))
    zeros = len(text) - len(text.lstrip(alphabet[0]))
    value = 0
    for char in text:
        value = value * base + alphabet.index(char)
    return "\0" * zeros + value.to_bytes((value.bit_length() + 7) // 8, "big").decode()


def _codec(name: str, encode: bool, text: str) -> str:
    if name in ALPHABETS:
        return _radix(ALPHABETS[name], encode, text)
    if name == "morse":
        if encode:
            if not text.isascii():
                raise ValueError
            return " / ".join(
                " ".join(MORSE[c] for c in word) for word in text.upper().split()
            )
        reverse = {code: char for char, code in MORSE.items()}
        return " ".join(
            "".join(reverse[c] for c in word.split()) for word in text.split("/")
        )
    if name == "base32hex":
        if encode:
            return base64.b32hexencode(text.encode()).decode()
        if "=" not in text:
            text += "=" * (-len(text) % 8)
        return base64.b32hexdecode(text, casefold=True).decode()
    encoder, decoder = (
        (base64.b85encode, base64.b85decode)
        if name == "base85"
        else (base64.a85encode, base64.a85decode)
    )
    if encode:
        return encoder(text.encode()).decode()
    if name == "base85" and len(text) % 5 == 1:
        raise ValueError
    if name == "ascii85":
        compact = "".join(text.split())
        if any(len(part) % 5 == 1 for part in compact.split("z")):
            raise ValueError
    return decoder(text).decode()


CODECS = (*ALPHABETS, "base85", "ascii85", "base32hex", "morse")
PARAM_COUNTS = {
    "caesar": 1,
    "vigenere": 1,
    "railfence": 1,
    "atbash": 0,
    "bacon": 0,
    "polybius": 0,
    "affine": 2,
    "playfair": 1,
    **dict.fromkeys(CODECS, 1),
    "charset": 2,
    "endian": 0,
    "bytes": 0,
}


def _convert(name: str, params: list[str], text: str) -> str:
    if name == "bytes":
        raw = text.encode()
        return f"UTF-8 ({len(raw)} bytes)\nHEX: {raw.hex(' ')}\nDEC: " + " ".join(
            map(str, raw)
        )
    if name == "endian":
        raw = bytes.fromhex(text)
        if not 1 <= len(raw) <= 16:
            raise ValueError
        return f"大端: {int.from_bytes(raw, 'big')}\n小端: {int.from_bytes(raw, 'little')}\n逆序: {raw[::-1].hex(' ')}"
    if name in CODECS or name == "charset":
        mode = params[0].lower()
        if mode not in ("encode", "decode"):
            raise ValueError
        if name == "charset":
            charset = params[1].lower()
            if charset not in CHARSETS:
                raise ValueError
            if mode == "encode":
                return text.encode(charset).hex(" ")
            return bytes.fromhex(text).decode(charset)
        return _codec(name, mode == "encode", text)
    return _encrypt(name, params, text)


def needs_reply(name: str, args: str) -> bool:
    count = PARAM_COUNTS[name]
    return len(args.split(maxsplit=count)) == count


def execute(
    name: str,
    args: str,
    reply: str = "",
    usage: str = "",
    *,
    max_input: int = 4096,
    max_output: int = 4096,
) -> str:
    # Repeated big-integer division for Base58/62 is quadratic in byte length.
    if len(args) > max_input:
        return f"输入过长，最多 {max_input} 字符"
    try:
        count = PARAM_COUNTS[name]
        parts = args.strip().split(maxsplit=count)
        if len(parts) == count and reply:
            if len(args) + len(reply) + bool(args) > max_input:
                return f"输入过长，最多 {max_input} 字符"
            parts.append(reply)
        if len(parts) != count + 1:
            raise ValueError
        data = parts[-1]
        if name in ALPHABETS and len(data.encode()) > 4096:
            return "输入过长，Base58/62 最多 4096 个 UTF-8 字节"
        result = _convert(name, parts[:-1], data)
        result.encode()
    except (ValueError, LookupError, OverflowError):
        return f"输入格式错误或超出范围，用法：{usage or name}"
    if len(result) > max_output:
        return f"输出过长，最多 {max_output} 字符，请缩短输入"
    return result or "（空文本）"
