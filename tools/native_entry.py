"""Canonical RomPager startup page: literal or synchronous parser-written script tags."""
from __future__ import annotations

import re

MAIN = '<main id=a>'
ENTRY_LIMIT = 672
PATH = re.compile(r'/(?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9_.-]+\.(?:htm|js)\Z')
HELP = re.compile(r'/Help/hlp([A-Za-z0-9_.-]+)\.htm\Z')
MANIFEST_PREFIX = MAIN + '<script>document.write("'
MANIFEST_SUFFIX = r'".split(",").map(function(p){return "<script src="+(p.charAt(0)==="/" ? p : "/Help/hlp"+p+".htm")+"><\/script>"}).join(""))</script>'


def validate_path(path: str) -> str:
    if not PATH.fullmatch(path) or any(part in ('.', '..') for part in path.split('/')):
        raise ValueError('Invalid native script path: '+path)
    return path


def script_tag(path: str) -> str:
    return '<script src='+validate_path(path).lstrip('/')+'></script>'


def compact_token(path: str) -> str:
    validate_path(path)
    match = HELP.fullmatch(path)
    return match[1] if match else path


def manifest_page(paths: list[str]) -> str:
    # The single inline document.write call emits all same-origin script tags
    # synchronously while the HTML parser is active. No async DOM loader, fetch,
    # Promise, onload chain, frame, base URL change, or cross-origin resource.
    return MANIFEST_PREFIX + ','.join(map(compact_token,paths)) + MANIFEST_SUFFIX


def parse_entry_paths(page: str) -> list[str]:
    """Independently decode only the two canonical generated entry formats."""
    page = page.rstrip()
    if page.startswith(MANIFEST_PREFIX) and page.endswith(MANIFEST_SUFFIX):
        raw = page[len(MANIFEST_PREFIX):-len(MANIFEST_SUFFIX)]
        paths = [validate_path(p if p.startswith('/') else '/Help/hlp'+p+'.htm')
                 for p in raw.split(',')]
        if manifest_page(paths) != page:
            raise ValueError('Noncanonical compact entry manifest')
    elif page.startswith(MAIN):
        body = page[len(MAIN):]
        paths = [validate_path('/'+p) for p in re.findall(r'<script src=([^<>\s]+)></script>',body)]
        if ''.join(map(script_tag, paths)) != body:
            raise ValueError('Noncanonical static script entry')
    else:
        raise ValueError('Missing native entry markup')
    if not paths or len(set(paths)) != len(paths):
        raise ValueError('Missing or duplicate native script paths')
    return paths
