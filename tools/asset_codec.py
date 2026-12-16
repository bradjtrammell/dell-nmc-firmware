"""Reversible ROM asset encodings; no NUL, quote, backslash, CR or LF in data."""
from __future__ import annotations

import base64

# 122 seven-bit ASCII source characters. All are legal inside an external
# JavaScript double-quoted string literal. Exclude C string NUL, line endings,
# double quote and backslash. Exclude DEL as well.
ALPHABET = ''.join(chr(i) for i in range(1, 127) if i not in (10, 13, 34, 92))
DIGITS = {ch: i for i, ch in enumerate(ALPHABET)}
BLOCK = 32
WIDTH = 37
assert len(ALPHABET) == 122
assert 122**WIDTH >= 256**BLOCK


def encode(data: bytes, encoding: str) -> str:
    if encoding == 'base85':
        return base64.b85encode(data, pad=True).decode('ascii')
    if encoding != 'base122':
        raise ValueError('Unsupported ROM asset encoding')
    result = []
    for offset in range(0, len(data), BLOCK):
        value = int.from_bytes(data[offset:offset+BLOCK].ljust(BLOCK, b'\0'), 'big')
        digits = [''] * WIDTH
        for i in range(WIDTH-1, -1, -1):
            value, remainder = divmod(value, 122)
            digits[i] = ALPHABET[remainder]
        if value:
            raise ValueError('ROM asset encoding overflow')
        result.extend(digits)
    return ''.join(result)


def decode(encoded: str, length: int, encoding: str) -> bytes:
    if length < 0:
        raise ValueError('Invalid ROM asset length')
    if encoding == 'base85':
        if len(encoded) != ((length+3)//4)*5:
            raise ValueError('Invalid base85 asset length')
        result = base64.b85decode(encoded)
    elif encoding == 'base122':
        if len(encoded) != ((length+BLOCK-1)//BLOCK)*WIDTH:
            raise ValueError('Invalid base122 asset length')
        result = bytearray()
        for offset in range(0, len(encoded), WIDTH):
            value = 0
            for char in encoded[offset:offset+WIDTH]:
                if char not in DIGITS:
                    raise ValueError('Invalid base122 asset data')
                value = value*122+DIGITS[char]
            if value >= 256**BLOCK:
                raise ValueError('Base122 asset overflow')
            result.extend(value.to_bytes(BLOCK, 'big'))
    else:
        raise ValueError('Unsupported ROM asset encoding')
    if any(result[length:]):
        raise ValueError('Nonzero asset padding')
    return bytes(result[:length])


def browser_decoder(encoding: str, length: int) -> list[str]:
    """Return complete ASCII JS statements for the existing gzip bootstrap."""
    if encoding == 'base85':
        return [
            'var alphabet="0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz!#$%&()*+-;<=>?@^_`{|}~";',
            'var lookup={};for(var i=0;i<alphabet.length;i++)lookup[alphabet.charCodeAt(i)]=i;',
            f'var a=new Uint8Array({length});',
            'for(var k=0,o=0;k<s.length;k+=5,o+=4){var n=0;for(var j=0;j<5;j++){var digit=lookup[s.charCodeAt(k+j)];if(digit===undefined)throw Error("Invalid asset data");n=n*85+digit;}if(n>4294967295)throw Error("Asset overflow");for(var j=3;j>=0;j--){if(o+j<a.length)a[o+j]=n%256;n=Math.floor(n/256)}}',
        ]
    if encoding != 'base122':
        raise ValueError('Unsupported ROM asset encoding')
    return [
        'var lookup={},d=0;for(var i=1;i<127;i++)if(i!==10&&i!==13&&i!==34&&i!==92)lookup[i]=d++;',
        f'var a=new Uint8Array({length});',
        'for(var k=0,o=0;k<s.length;k+=37,o+=32){var n=0n;for(var j=0;j<37;j++){var digit=lookup[s.charCodeAt(k+j)];if(digit===undefined)throw Error("Invalid asset data");n=n*122n+BigInt(digit)}if(n>>256n)throw Error("Asset overflow");for(var j=31;j>=0;j--){var b=Number(n&255n);if(o+j<a.length)a[o+j]=b;else if(b)throw Error("Invalid asset padding");n>>=8n}}',
    ]
