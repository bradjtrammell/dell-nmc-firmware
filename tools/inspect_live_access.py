#!/usr/bin/env python3
"""Read-only access form discovery; never output field values or send a write."""
import argparse
import getpass
from html.parser import HTMLParser
import ipaddress
import json
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.parse import urlsplit

from h910p_rebuild import load_zip, read_image, sha256
from inspect_oem_forms import FACTORY_SHA, extract
from rompager_map import discover

SAFE_PATH = re.compile(r"/[A-Za-z0-9_./-]+")
SAFE_NAME = re.compile(r"[A-Za-z0-9_.:\[\]-]{1,100}")
ACCESS = re.compile(r"acc|login|password|pwd|secur|user|auth|pas_mgr", re.I)

def local_path(value):
    if not value:
        return None
    raw = urlsplit(value)
    if raw.scheme or raw.netloc:
        return None
    p = "/" + raw.path.lstrip("/")
    return p if SAFE_PATH.fullmatch(p) and ".." not in p.split("/") else None

class Inventory(HTMLParser):
    def __init__(self):
        super().__init__()
        self.forms = []
        self.scripts = []
        self.links = []
        self.form = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "form":
            self.form = {"action": local_path(a.get("action")),
                         "method": (a.get("method") or "get").lower(),
                         "fields": []}
            self.forms.append(self.form)
        elif self.form is not None and tag in ("input", "textarea", "select", "button"):
            field = {"tag": tag}
            for k in ("name", "id", "type", "maxlength"):
                v = a.get(k)
                if v and SAFE_NAME.fullmatch(v):
                    field[k] = v
            self.form["fields"].append(field)
        elif tag == "script" and local_path(a.get("src")):
            self.scripts.append(local_path(a["src"]))
        elif tag == "a" and local_path(a.get("href")):
            self.links.append(local_path(a["href"]))

    def handle_endtag(self, tag):
        if tag == "form":
            self.form = None

def inspect_page(body):
    parser = Inventory()
    parser.feed(body)
    return {"forms": parser.forms, "external_scripts": parser.scripts,
            "cgi_paths": sorted(set(re.findall(r"/?Forms/[A-Za-z0-9_]+", body, re.I)))}

def candidate_pages(paths):
    return sorted(p for p in paths if p.lower().endswith(".htm")
                  and not p.lower().startswith("/help/")
                  and ACCESS.search(p)
                  and not re.search(r"logout|reset|reboot|clear|delete|upload", p, re.I))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("host", type=ipaddress.IPv4Address)
    args = parser.parse_args()
    if sha256(args.archive.read_bytes()) != FACTORY_SHA:
        parser.error("factory archive checksum mismatch")
    _, image = load_zip(args.archive)
    blob = read_image(image).unpacked
    _, records = discover(blob)
    table = {r["url"]: r for r in records}
    paths = set(table)
    candidates = candidate_pages(paths)
    # The original menu identified pas_mgr.htm, and set_sys.htm is the
    # documented system settings page. Never POST to either page.
    targets = list(dict.fromkeys(["/app_upload.htm", *candidates, "/set_sys.htm"]))
    targets = [p for p in targets if p in paths]
    if "/app_upload.htm" not in targets:
        parser.error("factory upload-status resource not discovered")
    factory = {}
    for path in targets:
        factory[path] = inspect_page(extract(blob, table[path]))
        factory[path]["dynamic_items"] = sum(i["type"] != 1 for i in table[path]["items"])
    print(json.dumps({"factory_resources": factory}, indent=2))
    username = input("NMC username [admin]: ").strip() or "admin"
    password = getpass.getpass("NMC password: ")
    if any(ord(c) < 32 or ord(c) == 127 for c in username + password):
        parser.error("control characters are not supported")
    def quote(value):
        return '"' + value.replace(chr(92), chr(92)*2).replace('"', chr(92)+'"') + '"'
    with tempfile.TemporaryDirectory() as tmp:
        config = Path(tmp) / "curl-auth"
        config.touch(mode=0o600)
        config.write_text("user = " + quote(username + ":" + password) + "\n")
        del password
        headers = Path(tmp) / "headers"
        result = {}
        for path in targets:
            headers.unlink(missing_ok=True)
            response = subprocess.run(["curl", "-q", "--config", str(config), "--anyauth",
                "-sS", "--noproxy", "*", "--http1.0", "--connect-timeout", "5",
                "--max-time", "15", "--dump-header", str(headers),
                "-w", "\n%{http_code}", "http://" + str(args.host) + path],
                capture_output=True, check=False)
            body, _, code = response.stdout.rpartition(b"\n")
            schemes = sorted(set(re.findall(r"^WWW-Authenticate:\s*([A-Za-z]+)",
                headers.read_text(errors="replace") if headers.exists() else "", re.I | re.M)))
            result[path] = {"http_status": code.decode("ascii", "replace") if code.isdigit() else "000",
                            "authentication_schemes": schemes}
            if response.returncode == 0 and code == b"200":
                result[path].update(inspect_page(body.decode("latin-1")))
            elif code in (b"401", b"403"):
                # Avoid multiple rejected password attempts.
                break
        print(json.dumps({"live_resources": result}, indent=2))
        return 0 if result.get("/app_upload.htm", {}).get("http_status") == "200" else 1

if __name__ == "__main__":
    raise SystemExit(main())
