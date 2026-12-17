#!/usr/bin/env python3
"""Read-only verification of exported and fetched H910P UI resources.

Accept only exact bytes or whitespace at generated statement boundaries.
Do not execute live scripts or consider an HTTP redirect proof of installation.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys
import zlib

from asset_codec import decode as decode_assets
from asset_transform import unpack as restore_assets
from native_entry import parse_entry_paths

CHUNKS = re.compile(rb'window\.H910P_PACK\+="([^"]+)";')
VERSION = re.compile(rb"U\.uiVersion=['\"]([0-9a-z.\-]+)['\"]")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def plan(root: Path, binary: Path) -> list[str]:
    meta = json.loads((root / "build/VALIDATION.json").read_text())
    if digest(binary.read_bytes()) != meta["custom_sha256"]:
        raise ValueError("Selected BIN differs from build validation metadata")
    expected = root / "build/served-native-ui"
    paths = parse_entry_paths((expected / "default.htm").read_text("ascii"))
    resources = meta["repurposed_original_help_pages"]
    if paths != resources[1:] + resources[:1]:
        raise ValueError("Build entry manifest differs from validation metadata")
    for path in paths:
        if not (expected / path.lstrip("/")).is_file():
            raise ValueError("Missing verified export: " + path)
    return ["/default.htm", *paths]


def canonical(data: bytes, path: str) -> bytes:
    if path == "/default.htm":
        return data.rstrip(b" \t\r\n")
    # Every generated ROM script contains complete JS statements on lines, with
    # no literal CR/LF in strings. Only outside-line ASCII space is normalized.
    # In particular, control bytes and whitespace inside the quoted asset
    # payload remain exact and are checked separately.
    return b"\n".join(line.strip(b" \t") for line in data.replace(b"\r\n", b"\n").split(b"\n")).strip(b"\n")


def payload(root: Path, paths: list[str]) -> bytes:
    return b"".join(
        part for p in paths[1:] for part in CHUNKS.findall((root / p.lstrip("/")).read_bytes()))


def installed_version(root: Path, paths: list[str]) -> str:
    entry = root / "default.htm"
    actual_paths = ["/default.htm", *parse_entry_paths(entry.read_text("ascii"))]
    if actual_paths != paths:
        raise ValueError("Live entry points to a different resource manifest")
    boot = (root / actual_paths[-1].lstrip("/")).read_bytes()
    encoded = payload(root, actual_paths)
    expected = re.search(rb"var expected=(\d+);", boot)
    length = re.search(rb"var a=new Uint8Array\((\d+)\);", boot)
    if not expected or not length or len(encoded) != int(expected.group(1)):
        raise ValueError("Live asset length does not match bootstrap")
    size = int(length.group(1))
    if size > 1517029:
        raise ValueError("Invalid compressed length")
    kind = "base122" if b"122n" in boot else "base85"
    transform = "dictionary-v2" if b"var raw=new Uint8Array" in boot else (
        "dictionary-v1" if b"Missing asset dictionary" in boot else "none")
    raw = restore_assets(gzip.decompress(decode_assets(encoded.decode("ascii"), size, kind)), transform)
    version = VERSION.search(raw)
    if not version:
        raise ValueError("Embedded UI version not found")
    return version.group(1).decode("ascii")


def compare(root: Path, live: Path, binary: Path) -> bool:
    paths = plan(root, binary)
    expected = root / "build/served-native-ui"
    ok = True
    for path in paths:
        ref = (expected / path.lstrip("/")).read_bytes()
        file = live / path.lstrip("/")
        if not file.is_file():
            print(f"MISSING: {path}")
            ok = False
            continue
        data = file.read_bytes()
        if data == ref:
            print(f"EXACT: {path}")
        elif canonical(data, path) == canonical(ref, path):
            print(f"ROM PADDING ONLY: {path} (live {len(data)}, expected {len(ref)} bytes)")
        else:
            print(f"MISMATCH: {path} (live {len(data)}, expected {len(ref)} bytes)")
            print(f"  live SHA256 {digest(data)}")
            print(f"  expected    {digest(ref)}")
            ok = False
    try:
        wanted = payload(expected, paths)
        fetched = payload(live, paths)
        if not wanted or fetched != wanted:
            print(f"PACKED PAYLOAD MISMATCH: live {len(fetched)}, expected {len(wanted)} bytes")
            ok = False
        else:
            print(f"PACKED PAYLOAD EXACT: {len(wanted)} bytes")
        print("Expected UI version: " + installed_version(expected, paths))
        print("Live UI version: " + installed_version(live, paths))
    except (OSError, ValueError, UnicodeError, EOFError, zlib.error, gzip.BadGzipFile) as exc:
        print(f"Unable to recover live UI version: {exc}")
        ok = False
    return ok


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("plan", "compare"))
    p.add_argument("binary", type=Path)
    p.add_argument("live", nargs="?", type=Path)
    p.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    args = p.parse_args()
    try:
        if args.mode == "plan":
            print("\n".join(plan(args.root, args.binary)))
            return 0
        if args.live is None:
            p.error("compare requires the live capture directory")
        return 0 if compare(args.root, args.live, args.binary) else 1
    except (OSError, ValueError, KeyError) as exc:
        print(f"Verification error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
