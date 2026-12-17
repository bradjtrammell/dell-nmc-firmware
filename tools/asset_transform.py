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
DIRECT_TRANSFORM = "dictionary-v2"
# One-byte tokens use unused control/high bytes. 0xff escapes literal bytes;
# 0x01 introduces a second bank of 256 entries. UTF-8 is restored before decoding.
DIRECT_CODES = bytes([i for i in range(3, 32) if i not in (9, 10, 13)] + list(range(128, 255)))
DIRECT_LIMIT = len(DIRECT_CODES) + 256
DIRECT_SPECIAL = re.compile(rb"[\x01\x03-\x08\x0b\x0c\x0e-\x1f\x80-\xff]")
DIRECT_PATTERN = r"[A-Za-z_][A-Za-z0-9_]{2,}|#[a-fA-F0-9]{3,8}|</?[a-z]+(?: [a-z-]+)?"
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


def pack_direct(data: bytes, dictionary: list[str]) -> bytes:
    if not dictionary or len(dictionary) > DIRECT_LIMIT or len(set(dictionary)) != len(dictionary):
        raise ValueError("Invalid direct dictionary size")
    entries = [word.encode("ascii") for word in dictionary]
    if any(not w or any(c < 32 or c > 126 for c in w) for w in entries):
        raise ValueError("Invalid direct dictionary entry")
    indexed = {word: bytes([DIRECT_CODES[i]]) if i < len(DIRECT_CODES)
               else bytes([1, i-len(DIRECT_CODES)]) for i, word in enumerate(entries)}
    pattern = re.compile(b"|".join(re.escape(w) for w in sorted(entries, key=len, reverse=True)))
    escaped = DIRECT_SPECIAL.sub(lambda m: b"\xff" + m[0], data)
    return b"\x02".join(entries) + b"\x02\x02" + pattern.sub(lambda m: indexed[m[0]], escaped)


def unpack_direct(data: bytes) -> bytes:
    header, found, body = data.partition(b"\x02\x02")
    entries = header.split(b"\x02")
    if not found or len(entries) > DIRECT_LIMIT or any(not w or any(c < 32 or c > 126 for c in w) for w in entries):
        raise ValueError("Invalid direct dictionary header")
    lookup = {c:i for i,c in enumerate(DIRECT_CODES)}
    out = bytearray()
    i = 0
    while i < len(body):
        c = body[i]
        i += 1
        if c in (1, 255):
            if i == len(body):
                raise ValueError("Truncated direct dictionary token")
            x = body[i]
            i += 1
            if c == 255:
                if not DIRECT_SPECIAL.fullmatch(bytes([x])):
                    raise ValueError("Invalid direct dictionary escape")
                out.append(x)
                continue
            index = len(DIRECT_CODES) + x
        elif c in lookup:
            index = lookup[c]
        else:
            out.append(c)
            continue
        if index >= len(entries):
            raise ValueError("Invalid direct dictionary token")
        out.extend(entries[index])
    return bytes(out)


def unpack(data: bytes, transform: str = "none") -> bytes:
    if transform == "none":
        return data
    if transform == DIRECT_TRANSFORM:
        return unpack_direct(data)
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
    counts = Counter(re.findall(DIRECT_PATTERN, text))
    for power in (0, 0.5, 1):
        words = sorted((w for w,n in counts.items() if n >= 4 and w.isascii()),
                       key=lambda w: (-((len(w)-1)**power)*(counts[w]-1), w))
        for count in (153, 250, 300, DIRECT_LIMIT):
            dictionary = words[:count]
            if not dictionary:
                continue
            encoded = pack_direct(data, dictionary)
            if unpack_direct(encoded) != data:
                raise ValueError("Direct dictionary round trip failed")
            options.append((DIRECT_TRANSFORM, encoded))
    # Cheap measurement of this exact UI, not an estimated savings threshold.
    return sorted(options, key=lambda item: len(gzip.compress(item[1], compresslevel=9, mtime=0)))


def browser_restore(transform: str) -> list[str]:
    if transform == "none":
        return []
    if transform == DIRECT_TRANSFORM:
        # This branch consumes the decompressed byte array, not a lossy UTF-8
        # interpretation of the token stream. Both dictionary banks restore bytes.
        return [
            'var q=0;while(q+1<raw.length&&(raw[q]!==2||raw[q+1]!==2))q++;if(q+1>=raw.length)throw Error("Missing asset dictionary");',
            'var dict=new TextDecoder("utf-8",{fatal:true}).decode(raw.subarray(0,q)).split("\\u0002");if(dict.length>409||dict.some(x=>!/^[ -~]+$/.test(x)))throw Error("Invalid asset dictionary");',
            'var map={},n=0;for(var i=3;i<255;i++)if((i<32&&i!==9&&i!==10&&i!==13)||i>=128)map[i]=n++;',
            'var out=[];for(var i=q+2;i<raw.length;){var c=raw[i++],k=map[c];if(c===1||c===255){if(i>=raw.length)throw Error("Truncated asset token");var x=raw[i++];if(c===255){if(x!==1&&x!==255&&map[x]===undefined)throw Error("Invalid asset escape");out.push(x);continue}k=n+x}if(k===undefined){out.push(c);continue}if(k>=dict.length)throw Error("Invalid asset token");for(var ch of dict[k])out.push(ch.charCodeAt(0))}',
            'var code=new TextDecoder("utf-8",{fatal:true}).decode(new Uint8Array(out));',
        ]
    if transform != TRANSFORM:
        raise ValueError("Unknown asset transform")
    return [
        'var q=code.indexOf("\\u0002\\u0002");if(q<0)throw Error("Missing asset dictionary");',
        'var dict=code.slice(0,q).split("\\u0002");if(dict.length>128||dict.some(function(x){return !x||x.includes("\\u0001")}))throw Error("Invalid asset dictionary");',
        'code=code.slice(q+2).replace(/\\u0001([\\s\\S]?)/g,function(m,c){if(!c||c.charCodeAt(0)>=dict.length)throw Error("Invalid asset token");return dict[c.charCodeAt(0)]});',
    ]
