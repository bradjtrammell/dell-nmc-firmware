"""Lossless pre-DEFLATE token dictionary for UTF-8 CSS/JavaScript assets.

Only the compressed payload changes. The browser reconstructs every original
character before applying either stylesheet or script. ROM script encoding,
original assets, and the native image size limit stay unchanged.
"""
from __future__ import annotations

from collections import Counter
import gzip
import re

MARK = "\x01"
SEP = "\x02"
LIMIT = 128
TRANSFORM = "dictionary-v1"
PATTERNS = (
    r"[A-Za-z_][A-Za-z0-9_]{3,}",
    r"[A-Za-z_][A-Za-z0-9_.:-]{3,}",
    r"[A-Za-z_][A-Za-z0-9_.:-]{3,}|<[^<>\r\n]{5,80}>",
)


def pack(text: str, dictionary: list[str]) -> bytes:
    if MARK in text or SEP in text:
        raise ValueError("Reserved dictionary control character in source")
    if not dictionary or len(dictionary) > LIMIT or len(set(dictionary)) != len(dictionary):
        raise ValueError("Invalid dictionary size or repeated entry")
    if any(not word or MARK in word or SEP in word for word in dictionary):
        raise ValueError("Invalid dictionary entry")
    indexes = {word: chr(i) for i, word in enumerate(dictionary)}
    pattern = re.compile("|".join(re.escape(word) for word in sorted(dictionary, key=len, reverse=True)))
    body = pattern.sub(lambda match: MARK + indexes[match.group()], text)
    return (SEP.join(dictionary) + SEP + SEP + body).encode("utf-8")


def unpack(data: bytes, transform: str = "none") -> bytes:
    if transform == "none":
        return data
    if transform != TRANSFORM:
        raise ValueError("Unknown asset transform")
    text = data.decode("utf-8")
    header, found, body = text.partition(SEP + SEP)
    entries = header.split(SEP)
    if not found or not entries or len(entries) > LIMIT or any(not entry or MARK in entry for entry in entries):
        raise ValueError("Invalid asset dictionary header")
    def restore(match: re.Match[str]) -> str:
        if not match.group(1) or ord(match.group(1)) >= len(entries):
            raise ValueError("Invalid asset dictionary token")
        return entries[ord(match.group(1))]
    return re.sub(MARK + r"([\s\S]?)", restore, body).encode("utf-8")


def candidates(data: bytes) -> list[tuple[str, bytes]]:
    text = data.decode("utf-8")
    if MARK in text or SEP in text:
        return [("none", data)]
    options = [("none", data)]
    for pattern in PATTERNS:
        counts = Counter(re.findall(pattern, text))
        words = sorted((word for word, n in counts.items() if n >= 4 and len(word) >= 5),
                       key=lambda word: (-(len(word)-2)*(counts[word]-1), word))
        for count in (32, 64, 96, 128):
            dictionary = words[:count]
            if not dictionary:
                continue
            encoded = pack(text, dictionary)
            if unpack(encoded, TRANSFORM) != data:
                raise ValueError("Asset dictionary round trip failed")
            options.append((TRANSFORM, encoded))
    # Cheap measurement of this exact UI, not an estimated savings threshold.
    return sorted(options, key=lambda item: len(gzip.compress(item[1], compresslevel=9, mtime=0)))


def browser_restore(transform: str) -> list[str]:
    if transform == "none":
        return []
    if transform != TRANSFORM:
        raise ValueError("Unknown asset transform")
    return [
        'var q=code.indexOf("\\u0002\\u0002");if(q<0)throw Error("Missing asset dictionary");',
        'var dict=code.slice(0,q).split("\\u0002");if(dict.length>128||dict.some(function(x){return !x||x.includes("\\u0001")}))throw Error("Invalid asset dictionary");',
        'code=code.slice(q+2).replace(/\\u0001([\\s\\S]?)/g,function(m,c){if(!c||c.charCodeAt(0)>=dict.length)throw Error("Invalid asset token");return dict[c.charCodeAt(0)]});',
    ]
