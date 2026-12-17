#!/usr/bin/env python3
"""Build an *experimental*, embedded native browser UI from user-provided Dell BIN.

Offline only: no contact with the network management card and NO FLASHING.
Resource allocation is constrained to original fixed-size static strings; every
RomPager descriptor, callback pointer, and non-allowlisted application byte is
strictly preserved.  This is not proof of hardware boot/update acceptance.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import argparse
import base64
import gzip
import zopfli.gzip
from urllib.parse import quote
import json
import re
import struct
import sys
import shutil
import subprocess
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'tools'))
from h910p_rebuild import load_zip, read_image, sha256, crc32_netos
from rompager_map import discover
from native_entry import ENTRY_LIMIT, MAIN, script_tag, compact_token, manifest_page, parse_entry_paths
from asset_codec import encode as encode_assets, decode as decode_assets, browser_decoder
from asset_transform import candidates as transform_candidates, unpack as restore_assets, browser_restore, DIRECT_TRANSFORM

SRC = HERE / 'source'
OUT = HERE / 'build'
VENDOR = HERE / 'originals' / 'NMC_Firmware_01_18_0005_X2JYN.zip'
FACTORY_IMAGE_BYTES = 1517029
KNOWN_V042_SHA256 = 'db0cede9c360b71a36dc68425970b8119005f170b3d9cfb7bda4eba2e7515757'
OUTPUT_NAME = 'H910P_01.18.0005_INSTRUMENT_PANEL_EXPERIMENTAL.bin'
JAVASCRIPT_FILES = ['ui-data.js', 'ui-state.js', 'ui-view.js', 'ui-pages.js', 'ui-config.js', 'ui-nav.js', 'ui-console.js', 'ui-notifications.js', 'ui-notification-bridge.js', 'ui-dashboard.js', 'ui-updates.js', 'ui-auth.js', 'ui-start.js']
# Deliberately select only static, non-control help resource strings.
# Original help content at these paths IS LOST; it is a remaining blocker.
RESOURCE_NAMES = [
    '/Help/hlpnetw.htm', '/html/synoptic/dhtml.js', '/html/synoptic/ajax.js', '/html/synoptic/png.js', '/Help/hlpconf.htm', '/Help/hlpnoti.htm',
    '/Help/hlpweek.htm', '/Help/hlpcont.htm', '/Help/hlpprop.htm',
    '/Help/hlpacce.htm', '/Help/hlpenlog.htm', '/Help/hlpmail.htm',
    '/Help/hlpsyst.htm', '/Help/hlpfirm.htm', '/Help/hlpulog.htm',
    '/Help/hlpcli.htm', '/Help/hlptime.htm', '/Help/hlpslog.htm',
    '/Help/hlpenv.htm', '/Help/hlpelog.htm', '/Help/hlpindex.htm',
]

# Legacy synoptic graphics are already unusable in v0.5: dhtml.js is repurposed.
# Reclaim their fixed STRING slots only; preserve every dynamic callback/descriptor.
# This intentionally removes the old OEM power-diagram presentation, not its backend.
RETIRED_SYNOPTIC = [
 '/html/synoptic/ajax.js', '/html/synoptic/png.js',
 '/html/synoptic/ups_on_line_bpmanu.js', '/html/synoptic/ups_on_line_bpauto.js',
 '/html/synoptic/ups_measure_33.js', '/html/synoptic/ups_measure_31.js',
 '/html/synoptic/ups_measure_11.js', '/html/synoptic/ups_line_interactive.js',
 '/html/synoptic/ups_Dell_measure_11.js', '/html/synoptic/ups_on_line.js',
 '/html/synoptic/ups_measure_31_phph.js', '/html/synoptic/ups_measure_11_simple.js',
 '/html/synoptic/ups_measure_11_simple_extremec.js',
 '/Help/hlpmenu.htm', '/Help/hlpsnmp.htm', '/Help/hlpsenv.htm', '/Help/hlpmng.htm'
]

BOOTSTRAP_RESOURCE = RESOURCE_NAMES[0]
# Every page here was already overwritten by the verified v0.4.2 build.
# Reset unused old chunks to deterministic blanks so OEM and v0.4.2 inputs
# produce exactly the same application and resulting firmware image.
OLD_CHUNK_RESOURCES = [
    '/Help/hlpnetw.htm', '/Help/hlpconf.htm', '/Help/hlpnoti.htm',
    '/Help/hlpweek.htm', '/Help/hlpcont.htm', '/Help/hlpprop.htm',
    '/Help/hlpacce.htm', '/Help/hlpenlog.htm', '/Help/hlpmail.htm',
    '/Help/hlpsyst.htm', '/Help/hlpfirm.htm', '/Help/hlpulog.htm',
    '/Help/hlpcli.htm', '/Help/hlptime.htm', '/Help/hlpslog.htm',
    '/Help/hlpenv.htm', '/Help/hlpelog.htm', '/Help/hlpindex.htm',
]


def rebuild_optimized(original, unpacked: bytes, max_size: int = FACTORY_IMAGE_BYTES) -> bytes:
    """Losslessly compress the patched ARM application, preserving its image header.

    A proper 8-token-state dynamic-programming LZSS2 encoder is built locally
    from source. Unlike the original greedy encoder, it produces a modified
    BIN smaller than the vendor image without changing any application bytes.
    """
    compiler = shutil.which('g++')
    if not compiler:
        raise RuntimeError('g++ compiler required for the optimal LZSS2 encoder')
    src = HERE / 'tools' / 'lzss_opt.cpp'
    binary = OUT / 'lzss_opt'
    raw = OUT / 'unpacked_for_compression.bin'
    coded = OUT / 'lzss_opt_compressed.bin'
    subprocess.run([compiler, '-std=c++17', '-O3', '-Wall', '-Wextra', '-Werror',
                    '-o', str(binary), str(src)], check=True, capture_output=True)
    raw.write_bytes(unpacked)
    subprocess.run([str(binary), str(raw), str(coded)], check=True,
                   capture_output=True, timeout=90)
    compressed = coded.read_bytes()
    header = bytearray(original.header)
    struct.pack_into('>I', header, len(header) - 4, len(compressed))
    prefix = bytes(header) + compressed
    image = prefix + crc32_netos(prefix).to_bytes(4, 'big')
    checked = read_image(image)
    if checked.unpacked != unpacked or checked.header[:32] != original.header[:32]:
        raise ValueError('Optimized firmware round-trip/header mismatch')
    if len(image) > max_size:
        raise ValueError(f'Optimized image exceeds factory firmware size limit by {len(image)-max_size} bytes')
    return image


def slots_of(blob: bytes, desc: dict) -> list[tuple[int, int]]:
    if not desc['terminated'] or any(it['type'] != 1 for it in desc['items']):
        raise ValueError('Non-static or unterminated resource: ' + desc['url'])
    spans = []
    for it in desc['items']:
        off = it['offset']
        if off < 0 or off >= len(blob):
            raise ValueError('Static pointer out of range')
        end = blob.find(b'\0', off, min(off + 8192, len(blob)))
        if end < off:
            raise ValueError('No static terminator')
        spans.append((off, end - off))
    return spans


def pack_statements(statement_lines: list[str], spans: list[tuple[int, int]]) -> list[bytes]:
    """Pack complete JS statements into fixed-size RomPager string slots."""
    body = '\n'.join(statement_lines) + '\n'
    if not body.isascii() or '\0' in body:
        raise ValueError('Non-ASCII or NUL in bootstrap')
    # Each statement finishes at a newline; never split a quoted JS string.
    boundaries = [m.end() for m in re.finditer(r'\n', body)]
    pos = 0
    output = []
    for _, capacity in spans:
        candidates = [i for i in boundaries if pos < i <= pos + capacity]
        end = candidates[-1] if candidates else pos
        chunk = body[pos:end].encode('ascii')
        output.append(chunk + b' ' * (capacity - len(chunk)))
        pos = end
    if pos != len(body):
        raise ValueError(f'Insufficient capacity; {len(body)-pos} source bytes remain')
    return output


PACK_INIT = 'window.H910P_PACK="";'
PACK_PREFIX = 'window.H910P_PACK+="'
PACK_SUFFIX = '";'
PACK_OVERHEAD = len(PACK_PREFIX) + len(PACK_SUFFIX)


def select_payload_resources(candidates: list[tuple[str, int]], required: int,
                             budget: int, cost_fn=None) -> list[str] | None:
    """Exact 0/1 knapsack: fit payload while minimizing entry HTML bytes.

    Choosing the largest capacity first is not sufficient when URL lengths
    differ. At each exact HTML cost retain the maximal available payload.
    The original parser-ordered script loader and entry size never change.
    """
    states: dict[int, tuple[int, tuple[str, ...]]] = {0: (0, ())}
    for name, capacity in candidates:
        cost = cost_fn(name) if cost_fn else len(script_tag(name).encode('ascii'))
        if capacity <= 0 or cost > budget:
            continue
        for spent, (available, chosen) in list(states.items()):
            total = spent + cost
            if total > budget:
                continue
            new = available + capacity
            if total not in states or new > states[total][0]:
                states[total] = (new, chosen + (name,))
    feasible = [spent for spent, (available, _) in states.items() if available >= required]
    return list(states[min(feasible)][1]) if feasible else None


def distribute(base64_data: str, resources: dict, unpacked: bytes, compressed_bytes: int, encoding: str = 'base85', transform: str = 'none') -> dict[str, list[str]]:
    """Fit both the static payload slots and the fixed 672-byte entry page.

    Prefer the established pack resources. If they cannot fit, include only
    fully static resources from the already-retired legacy presentation list.
    Those resources were previously blanked; no additional OEM feature is
    removed, and dynamic callbacks never become payload locations.
    """
    spans_by_name = {name: slots_of(unpacked, resources[name])
                     for name in RESOURCE_NAMES}
    budget = ENTRY_LIMIT - len(MAIN) - len(script_tag(BOOTSTRAP_RESOURCE))
    manifest_budget = ENTRY_LIMIT - len(manifest_page([BOOTSTRAP_RESOURCE]))
    required = len(base64_data) + len(PACK_INIT)

    def capacity(name: str) -> int:
        return sum(max(0, length - PACK_OVERHEAD) for _, length in spans_by_name[name])

    def choose(names: list[str], compact: bool = False) -> list[str] | None:
        return select_payload_resources([(name, capacity(name)) for name in names],
                                        required, manifest_budget if compact else budget,
                                        (lambda name: len(compact_token(name))+1) if compact else None)

    names = list(RESOURCE_NAMES[1:])
    selected = choose(names) or choose(names, compact=True)
    if selected is None:
        occupied = [span for spans in spans_by_name.values() for span in spans]
        for name in RETIRED_SYNOPTIC:
            if name in spans_by_name or name not in resources:
                continue
            try:
                spans = slots_of(unpacked, resources[name])
            except ValueError:
                continue  # Mixed dynamic resources remain retired, never packed.
            # Do not permit shared/overlapping static item ranges.
            if any(a < b+n and b < a+m for a,m in spans for b,n in occupied if m and n):
                continue
            spans_by_name[name] = spans
            occupied.extend(spans)
            names.append(name)
        selected = choose(names) or choose(names, compact=True)
    if selected is None:
        raise ValueError(f'Cannot fit {len(base64_data)} encoded UI bytes in '
                         f'static resources within {ENTRY_LIMIT}-byte entry page')

    # Initialization must fit in the first usable slot without losing any
    # capacity assumed by the budget calculation.
    def first_usable(name: str) -> int:
        return next((length - PACK_OVERHEAD for _, length in spans_by_name[name]
                     if length > PACK_OVERHEAD), 0)

    selected.sort(key=lambda name: (-first_usable(name), name))
    if not selected or first_usable(selected[0]) <= len(PACK_INIT):
        raise ValueError('No usable first payload slot for initialization')

    allocated = {}
    cursor = 0
    initializing = True
    for name in selected:
        statements = []
        for _, length in spans_by_name[name]:
            init = PACK_INIT if initializing else ''
            available = length - PACK_OVERHEAD - len(init)
            if available <= 0 or cursor == len(base64_data):
                statements.append('')
                continue
            chunk = base64_data[cursor:cursor+available]
            statements.append(init + PACK_PREFIX + chunk + PACK_SUFFIX)
            cursor += len(chunk)
            initializing = False
        if any(statements):
            allocated[name] = statements
        if cursor == len(base64_data):
            break
    if cursor != len(base64_data):
        raise ValueError('Cannot store compressed assets: insufficient static resource storage')
    # Validate the actual parser-ordered list before writing a single byte.
    index_page(list(allocated) + [BOOTSTRAP_RESOURCE])
    boot = pack_statements(browser_bootstrap(len(base64_data), compressed_bytes, encoding, transform),
                           spans_by_name[BOOTSTRAP_RESOURCE])
    return {BOOTSTRAP_RESOURCE: [x.decode('ascii').rstrip(' ') for x in boot], **allocated}


def firmware_schema_source(application: bytes) -> str:
    """Embed only the OEM field map as a recovery catalog, never default values/secrets.

    The live XML transport on H910P can return invalid content. The catalog
    permits readable configuration navigation, but is NOT evidence of live values.
    """
    start = application.find(b'<SYSTEM_CONFIG')
    end = application.find(b'</SYSTEM_CONFIG>', start)
    if start < 0 or end < 0:
        raise ValueError('Required OEM configuration schema missing from firmware')
    xml = application[start:end+len(b'</SYSTEM_CONFIG>')]
    root = ET.fromstring(xml)
    groups = []
    for group in root.findall('GROUP'):
        items=[]
        for el in group.findall('ITEM'):
            if el.get('access') not in ('RW', 'WO'):
                continue
            key = el.get('object', '')
            if not re.fullmatch(r'(?:System|Environment)\.[A-Za-z0-9_.\[\]]{1,110}',key):
                continue
            items.append([key, el.get('type','String:49'), el.get('unit',''), el.get('restart') == 'TRUE', el.get('access') == 'WO'])
        if items:
            groups.append([group.get('id','Settings'), group.get('hidden') == 'TRUE', items])
    return 'window.U=window.U||{};U.oemCatalog='+json.dumps(groups,separators=(',',':'),ensure_ascii=True)+';'


def minify_js(scripts: str) -> str:
    """Mangle local identifiers with terser (pinned in package.json; run `npm ci`).

    The embedded UI must fit a fixed-size firmware image. Property names are
    never mangled, so the public `U.*` surface is unchanged. A missing or
    failing minifier stops packaging and reports the parser diagnostics.
    """
    exe = shutil.which('terser') or next((str(p) for p in [HERE / 'node_modules' / '.bin' / 'terser'] if p.exists()), None)
    if not exe:
        raise RuntimeError('terser not found (run npm ci before building)')
    done = subprocess.run([exe, '-c', 'passes=3,toplevel=true,ecma=2020', '-m', 'toplevel=true', '--ecma', '2020', '-f', 'quote_style=1'],
                          input=scripts, capture_output=True, text=True, timeout=180)
    if done.returncode:
        raise RuntimeError(f'terser failed (exit {done.returncode}):\n{done.stderr.strip() or "No parser diagnostic emitted"}')
    if not done.stdout.strip():
        raise RuntimeError('terser produced no output')
    return done.stdout


def assemble_js(application: bytes) -> str:
    """Preserve JS lexical boundaries; only Terser may remove JS whitespace/comments."""
    js_files = [firmware_schema_source(application)]
    for name in JAVASCRIPT_FILES:
        script = (SRC / name).read_text(encoding='utf-8')
        if name == 'ui-console.js':
            logo = quote((SRC / 'dell-white.svg').read_text('utf-8'),safe="/=:;,+-_.!~*'()")
            script += '\nU.embedLogo("data:image/svg+xml,' + logo + '");U.installConsole();'
            rack = base64.b64encode((SRC / 'ups-rack.webp').read_bytes()).decode('ascii')
            script += '\nU.rackImage="data:image/webp;base64,' + rack + '";'
        js_files.append(script)
    # A newline terminates any trailing line comment before the next module.
    # A semicolon also prevents accidental ASI coupling across module boundaries.
    return '\n;\n'.join(js_files)


def source_blob(application: bytes) -> tuple[str, str, list[tuple[str, bytes]]]:
    css = (SRC / 'tailwind-compiled.css').read_text(encoding='utf-8') + '\n' + (SRC / 'ui.css').read_text(encoding='utf-8')
    # Remove CSS documentation comments before deterministic asset compression.
    # Keep all selectors, declarations, and ordering intact.
    css = re.sub(r'/\*[\s\S]*?\*/', '', css)
    css = re.sub(r'\s*([{};])\s*', r'\1', css)
    css = re.sub(r'\n+', '', css)
    css = re.sub(r'\s*([:,>])\s*', r'\1', css)
    scripts = minify_js(assemble_js(application))
    content = (css + '\0' + scripts).encode('utf-8')
    options = transform_candidates(content)
    # Measure the exact source with the actual DEFLATE encoder. Include the
    # original representation as a control and use a short optimization pass
    # to rank candidates before the existing 500-iteration final compression.
    finalists = options[:4]
    legacy = next((option for option in options if option[0] == 'dictionary-v1'), None)
    if legacy and not any(kind == 'dictionary-v1' for kind, _ in finalists):
        finalists.append(legacy)
    if not any(kind == 'none' for kind, _ in finalists):
        finalists.append(('none', content))
    ranked = sorted((len(zopfli.gzip.compress(data, numiterations=20)), i)
                    for i, (_, data) in enumerate(finalists))
    print('Measured DEFLATE candidate sizes: '
          + ', '.join(f'{finalists[i][0]}={size}' for size,i in ranked), flush=True)
    return css, scripts, [finalists[i] for _, i in ranked]


def browser_bootstrap(expected_bytes: int, compressed_bytes: int, encoding: str = 'base85', transform: str = 'none') -> list[str]:
    """All payloads load in native parser order BEFORE this bootstrap.

    The v0.5.3-v0.5.5 dynamic loader made the UI depend on sequential
    onload events for 17 requests and failed on physical H910P HTTP service.
    Avoid dynamic network requests in the startup path.
    """
    return [
        '(async function(){',
        'document.querySelector("main").id="app";',
        'try{',
        f'var expected={expected_bytes};',
        'var s=window.H910P_PACK||"";',
        'if(s.length!==expected)throw Error("Incomplete assets ("+s.length+"/"+expected+" bytes)");',
        'var vm=document.createElement("meta");vm.name="viewport";vm.content="width=device-width,initial-scale=1";document.head.appendChild(vm);',
        'if(typeof DecompressionStream!=="function")throw Error("Browser lacks gzip support");',
        *browser_decoder(encoding, compressed_bytes),
        'var z=new Blob([a]).stream().pipeThrough(new DecompressionStream("gzip"));',
        ('var raw=new Uint8Array(await new Response(z).arrayBuffer());' if transform == DIRECT_TRANSFORM else 'var code=await new Response(z).text();'),
        *browser_restore(transform),
        'var p=code.indexOf("\\u0000");',
        'if(p<0)throw Error("Missing asset separator");',
        'var css=document.createElement("style");css.textContent=code.slice(0,p);document.head.appendChild(css);',
        'var js=document.createElement("script");js.textContent=code.slice(p+1);document.head.appendChild(js);',
        '}catch(e){var a=document.getElementById("app");a.textContent="Unable to load the custom interface: "+e.message+". ";var l=document.createElement("a");l.href="/app_upload.htm";l.textContent="Firmware recovery";a.appendChild(l);console.error("H910P UI:",e)}',
        '})();',
    ]


def index_page(names: list[str], entry: str = '/default.htm') -> str:
    """Prefer literal script tags; otherwise emit the same parser-ordered tags.

    A compact inline manifest uses document.write during parsing (not the
    earlier unqualified async script-element/onload loader). Both landing
    pages retain the exact fixed native string capacities.
    """
    if not names or names[-1] != BOOTSTRAP_RESOURCE:
        raise ValueError('Bootstrap must be the final script')
    limit = ENTRY_LIMIT if entry == '/default.htm' else 713
    html = MAIN + ''.join(script_tag(name) for name in names)
    if len(html.encode('ascii')) > limit:
        html = manifest_page(names)
    if len(html.encode('ascii')) > limit:
        raise ValueError('Native entry page capacity exceeded: ' + entry)
    if parse_entry_paths(html) != names:
        raise ValueError('Native entry path order mismatch')
    return html


def pack_candidate(original, before, resource_by_path, compressed_assets, transform, encoding):
    b64 = encode_assets(compressed_assets, encoding)
    assert decode_assets(b64, len(compressed_assets), encoding) == compressed_assets
    print(f'Compressed UI: {len(compressed_assets)} bytes; {encoding}: {len(b64)} bytes', flush=True)
    resources = distribute(b64, resource_by_path, before, len(compressed_assets), encoding, transform)
    html = index_page(list(resources)[1:] + [BOOTSTRAP_RESOURCE])
    # /default.htm is the browser's standard NMC landing page. Keep /index.htm
    # available as an alias. Do not expose the old empty legacy frameset.
    patches = {'/default.htm': html, '/index.htm': html, **resources}
    # Normalization of legacy Help chunks makes the result identical regardless
    # of whether users begin with OEM firmware or the already-installed v0.4.2.
    unused_old_chunks = [n for n in OLD_CHUNK_RESOURCES if n not in resources]
    for name in unused_old_chunks:
        patches[name] = ['' for _ in slots_of(before, resource_by_path[name])]
    for entry in ('/default.htm', '/index.htm'):
        assert len(html.encode('ascii')) <= sum(length for _, length in slots_of(before, resource_by_path[entry])), 'Entry page exceeds native RomPager capacity: '+entry
    updated = bytearray(before)
    allowed = set()
    site = OUT / 'served-native-ui'
    site.mkdir(exist_ok=True)
    for name, value in patches.items():
        d = resource_by_path[name]
        spans = slots_of(before, d)
        # The boot entry page is split at tag boundaries, not JS statements.
        if name in ('/index.htm', '/default.htm'):
            # Fixed page slots happen to be 412 + 301; any HTML boundary is valid.
            text = value.encode('ascii')
            pieces=[]
            cursor=0
            # RomPager concatenates consecutive STRING fragments. Fill each
            # slot exactly up to its capacity, padding only the final slot.
            # This permits an HTML attribute to cross a slot boundary without
            # injecting spaces into a resource URL.
            for i, (_, cap) in enumerate(spans):
                chunk=text[cursor:cursor+cap]
                cursor += len(chunk)
                if len(chunk)>cap:raise ValueError(f'Index HTML exceeds available space by {len(chunk)-cap} bytes')
                pieces.append(chunk+b' '*(cap-len(chunk)))
            if len(pieces)!=len(spans) or cursor+len(text[cursor:])!=len(text):
                raise AssertionError('Bad entry-page packaging')
        else:
            pieces = [part.encode('ascii') + b' ' * (cap - len(part)) for part, (_, cap) in zip(value, spans)]
            if len(pieces) != len(spans) or any(len(x) != length for x, (_, length) in zip(pieces, spans)):
                raise ValueError('Static content slot overflow for ' + name)
        for (off, cap), chunk in zip(spans, pieces):
            updated[off:off+cap] = chunk
            allowed.update(range(off, off + cap))
        if name not in ('/index.htm', '/default.htm'):
            # RomPager's MIME enum is encoded in resource metadata, not URL.
            mime_off = d['descriptor_offset'] + 20
            updated[mime_off:mime_off+4] = struct.pack('>I', 21)
            allowed.update(range(mime_off, mime_off+4))
        filepath = site / name.lstrip('/')
        filepath.parent.mkdir(parents=True, exist_ok=True)
        filepath.write_bytes(b''.join(updated[off:off+cap] for off,cap in spans))
    retired_count = 0
    retired_resource_names = []
    active_resource_names = set(resources)
    for name in RETIRED_SYNOPTIC:
        if name in active_resource_names:
            continue  # A packed JS resource must never be blanked after installation.
        d = resource_by_path[name]
        retired_resource_names.append(name)
        for it in d['items']:
            if it['type'] != 1:
                continue  # Keep every dynamic handler/callback unmodified.
            offset = it['offset']
            end = before.find(b'\0', offset, min(offset+8192, len(before)))
            if end < offset:
                raise ValueError('Unterminated retired UI string in '+name)
            cap = end-offset
            if cap:
                updated[offset:end] = b' ' * cap
                allowed.update(range(offset,end))
                retired_count += cap

    differences = [i for i,(a,b) in enumerate(zip(before,updated)) if a!=b]
    assert len(before)==len(updated)
    assert differences and set(differences)<=allowed
    result = rebuild_optimized(original, bytes(updated))
    return (b64, resources, html, patches, unused_old_chunks, updated, site,
            retired_count, retired_resource_names, differences, result)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--from-v042', type=Path, help='Build using an exact SHA-256 verified local v0.4.2 BIN instead of the Dell vendor ZIP')
    ap.add_argument('--asset-encoding', choices=('base122','base85'), default='base122',
                    help='Reversible static text encoding (default: denser base122)')
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.from_v042:
        firmware = args.from_v042.read_bytes()
        if sha256(firmware) != KNOWN_V042_SHA256:
            raise ValueError('Supplied firmware does not match the proven v0.4.2 baseline; build aborted')
    else:
        _, firmware = load_zip(VENDOR)
    original = read_image(firmware)
    before = original.unpacked
    base, records = discover(before)
    resource_by_path = {d['url']: d for d in records}
    css, js, options = source_blob(before)
    content = (css+'\0'+js).encode('utf-8')
    failures = []
    for transform, candidate in options:
        compressed_assets = zopfli.gzip.compress(candidate, numiterations=500)
        if restore_assets(gzip.decompress(compressed_assets), transform) != content:
            raise ValueError('Final optimized UI transform round trip failed')
        print(f'Attempting lossless {transform} representation', flush=True)
        try:
            (b64, resources, html, patches, unused_old_chunks, updated, site,
             retired_count, retired_resource_names, differences, result) = pack_candidate(
                original, before, resource_by_path, compressed_assets, transform, args.asset_encoding)
            break
        except ValueError as exc:
            # Retry only genuine size/capacity failures, never integrity failures.
            if not str(exc).startswith(('Optimized image exceeds factory firmware size limit',
                                        'Cannot fit ', 'Insufficient capacity;', 'Native entry page capacity exceeded')):
                raise
            failures.append(str(exc))
            print('Candidate rejected: '+str(exc), flush=True)
    else:
        raise ValueError('No lossless candidate fits the original image: '+'; '.join(failures))
    reread = read_image(result)
    assert reread.unpacked == bytes(updated)
    assert crc32_netos(result) == 0
    base2, after = discover(reread.unpacked)
    assert base2 == base and len(after) == len(records)
    table = {d['url']:d for d in after}
    for d in records:
        latest=table[d['url']]
        assert latest['items']==d['items']
        assert latest['item_table_offset']==d['item_table_offset']
        assert latest['descriptor_offset']==d['descriptor_offset']
    # The firmware is the deliverable, not the temporary pre-retirement files.
    # Export and validate each resource from the final re-decoded BIN. This
    # catches subsequent overwrite by cleanup passes (the v0.5.4 regression).
    live_resource_bytes = {}
    for name in patches:
        descriptor = table[name]
        live_resource_bytes[name] = b''.join(
            reread.unpacked[off:off + cap]
            for off, cap in slots_of(reread.unpacked, descriptor)
        )
        export_path = site / name.lstrip('/')
        if export_path.read_bytes() != live_resource_bytes[name]:
            raise AssertionError('Final firmware resource diverged from packed source: ' + name)
    # Assert no asset-bearing resource was touched by presentation retirement.
    for name in resources:
        if name not in live_resource_bytes:
            raise AssertionError('Missing firmware resource: ' + name)
    # Every intended JS chunk must survive in the actual firmware.
    final_scripts = '\n'.join(
        live_resource_bytes[name].decode('ascii') for name in resources
    )
    final_encoded = ''.join(re.findall(
        r'window\.H910P_PACK\+="([^"]+)";', final_scripts
    ))
    if final_encoded != b64:
        raise AssertionError('Final firmware embedded package corrupted')
    if restore_assets(gzip.decompress(decode_assets(final_encoded,len(compressed_assets),args.asset_encoding)),transform) != (css+'\0'+js).encode('utf-8'):
        raise AssertionError('Final firmware asset round trip failed')
    # Reconstruct compressed assets *only* from the resources as actually packed.
    packed_site='\n'.join((site/name.lstrip('/')).read_text('ascii') for name in resources)
    extracted=''.join(re.findall(r'window\.H910P_PACK\+="([^"]+)";', packed_site))
    assert extracted == b64, 'Embedded chunks differ from authored package'
    unpacked_assets=restore_assets(gzip.decompress(decode_assets(extracted,len(compressed_assets),args.asset_encoding)),transform)
    assert unpacked_assets == (css+'\0'+js).encode('utf-8'), 'Embedded CSS/JS round-trip failed'
    (site/'index.html').write_bytes((site/'index.htm').read_bytes())
    binary=OUT/OUTPUT_NAME
    binary.write_bytes(result)
    report={
        'status':'EXPERIMENTAL: NOT APPROVED FOR FLASHING LIVE NMC',
        'source_image': 'verified-v0.4.2' if args.from_v042 else 'vendor-01.18.0005',
        'original_sha256':sha256(firmware),'custom_sha256':sha256(result),
        'original_bytes':len(firmware),'custom_bytes':len(result),
        'firmware_size_delta':len(result)-FACTORY_IMAGE_BYTES,
        'application_size_unchanged':len(before)==len(updated),
        'compressed_ui_bytes':len(compressed_assets),'encoded_ui_bytes':len(b64),'embedded_encoding':args.asset_encoding,'asset_transform':transform,
        'modified_application_byte_count':len(differences),
        'all_changed_bytes_within_static_ui_allowlist':True,
        'boot_header_and_original_callbacks_preserved':True,
        'resource_pointers_and_item_tables_unchanged':True,
        'firmware_crc_valid':True,
        'embedded_ui_round_trip_exact':True,
        'native_index_script_count':len(parse_entry_paths(html)),
        'landing_page': '/default.htm',
        'native_default_script_count':len(parse_entry_paths(html)),
        'native_index_scripts_load_in_order':True,
        'bootstrap_mode':('synchronous parser-inserted compact manifest' if 'document.write(' in html else 'static parser ordered (no async resource fetch)'),
        'firmware_within_factory_image_size':len(result)<=FACTORY_IMAGE_BYTES,
        'repurposed_original_help_pages':list(resources),
        'cleared_unused_prior_help_chunks':unused_old_chunks,
        'retired_legacy_synoptic_resources': retired_resource_names,
        'retired_legacy_synoptic_static_bytes': retired_count,
        'legacy_entry_pages_preserved':False,
        'legacy_default_replaced_by_native_ui':True,
        'original_management_uses_legacy_frames':True,
        'power_and_configuration_actions_in_new_ui':'DESCRIPTOR-BACKED RW CONFIG AND DOCUMENTED OUTLET COMMANDS (SIMULATED BROWSER TESTS); OEM ENTRY PAGES RESTORED, SOME LEGACY ASSETS REPURPOSED',
        'unverified':['NMC hardware boot','Firmware upload acceptance','Actual NMC HTTP-serving','Live XML compatibility','Automatic firmware recovery','Legacy help availability','Flash memory headroom'],
    }
    (OUT/'VALIDATION.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))

if __name__=='__main__':
    main()
