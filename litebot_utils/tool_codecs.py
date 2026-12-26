import base64
import hashlib
import html
import re
import urllib.parse
import zlib


def _base_decode(text: str, name: str) -> str:
    raw = text.encode("ascii")
    if name == "base64url" and not re.fullmatch(rb"[\w-]+=*", raw):
        raise ValueError
    block = 8 if name == "base32" else 4
    if b"=" not in raw:
        raw += b"=" * (-len(raw) % block)
    if name == "base32":
        return base64.b32decode(raw, casefold=True).decode()
    alt = b"-_" if name == "base64url" else None
    return base64.b64decode(raw, altchars=alt, validate=True).decode()


def _unicode(text: str) -> str:
    # Only expand Unicode escapes, never interpret arbitrary Python escapes.
    if re.search(r"\\(?:u(?![0-9a-fA-F]{4})|U(?![0-9a-fA-F]{8}))", text):
        raise ValueError
    decoded = re.sub(
        r"\\(u[\da-fA-F]{4}|U[\da-fA-F]{8})", lambda m: chr(int(m[1][1:], 16)), text
    )
    return decoded.encode("utf-16", "surrogatepass").decode("utf-16")


def codec(name: str, mode: str, text: str) -> str:
    if mode == "encode":
        raw = text.encode()
        if name == "hex":
            return raw.hex()
        if name == "unicode":
            return "".join(
                f"\\u{ord(c):04x}" if ord(c) <= 65535 else f"\\U{ord(c):08x}"
                for c in text
            )
        if name == "url":
            return urllib.parse.quote(text, safe="")
        if name == "html":
            return html.escape(text)
        if name == "punycode":
            return text.encode("idna").decode("ascii")
        encode = {
            "base32": base64.b32encode,
            "base64": base64.b64encode,
            "base64url": base64.urlsafe_b64encode,
        }[name]
        return encode(raw).decode()
    if mode != "decode":
        raise ValueError
    if name == "hex":
        return bytes.fromhex(text).decode()
    if name == "unicode":
        return _unicode(text)
    if name == "url":
        if re.search(r"%(?![0-9a-fA-F]{2})", text):
            raise ValueError
        return urllib.parse.unquote(text, errors="strict")
    if name == "html":
        return html.unescape(text)
    if name == "punycode":
        return text.encode("ascii").lower().decode("idna")
    return _base_decode(text, name)


ALGORITHMS = ("md5", "sha1", "sha256", "sha512", "crc32")


def digest(name: str, text: str) -> str:
    raw = text.encode()
    if name == "crc32":
        return f"{zlib.crc32(raw):08x}"
    if name not in ALGORITHMS:
        raise ValueError
    return hashlib.new(name, raw, usedforsecurity=False).hexdigest()
