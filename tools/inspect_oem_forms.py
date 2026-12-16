#!/usr/bin/env python3
"""Read factory static form markup only. No network, device values, or writes."""
from __future__ import annotations

import argparse
from html.parser import HTMLParser
import json
from pathlib import Path
import re

from h910p_rebuild import load_zip, read_image, sha256
from rompager_map import discover

FACTORY_SHA = "7190e0b41be5af5f0e26819ccc73a69e13748273ec5504685c1522b293183866"
PAGES = ("/set_net.htm", "/ups_cont.htm", "/set_sys.htm")

class FormInventory(HTMLParser):
    def __init__(self):
        super().__init__()
        self.forms = []
        self.current = None
        self.scripts = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "form":
            self.current = {k: a[k] for k in ("name", "id", "method", "action", "enctype", "onsubmit") if k in a}
            self.current["fields"] = []
            self.forms.append(self.current)
        elif tag in ("input", "select", "textarea", "button") and self.current is not None:
            self.current["fields"].append({"tag": tag, **{k: a[k] for k in ("name", "id", "type", "maxlength", "onclick", "onchange") if k in a}})
        elif tag == "script" and "src" in a:
            self.scripts.append(a["src"])

    def handle_endtag(self, tag):
        if tag == "form":
            self.current = None


def extract(blob, record):
    chunks = []
    for item in record["items"]:
        if item["type"] == 1:
            start = item["offset"]
            end = blob.find(b"\0", start, min(start + 65536, len(blob)))
            if end < 0:
                raise ValueError("Unterminated static text in " + record["url"])
            chunks.append(blob[start:end].decode("latin-1"))
        else:
            chunks.append("__OEM_DYNAMIC__")
    return "".join(chunks)


def inspect(blob, records):
    table = {rec["url"]: rec for rec in records}
    result = {}
    for path in PAGES:
        if path not in table:
            result[path] = {"error": "Not discovered in factory resource map"}
            continue
        html = extract(blob, table[path])
        parser = FormInventory()
        parser.feed(html)
        # Only factory markup; never include input values or callback data.
        result[path] = {"forms": parser.forms, "external_scripts": parser.scripts,
                        "cgi_paths": sorted(set(re.findall(r"/?Forms/[A-Za-z0-9_]+", html, re.I))),
                        "dynamic_items": sum(x["type"] != 1 for x in table[path]["items"])}
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    args = p.parse_args()
    if sha256(args.archive.read_bytes()) != FACTORY_SHA:
        p.error("Factory archive SHA-256 mismatch")
    _, image = load_zip(args.archive)
    blob = read_image(image).unpacked
    _, records = discover(blob)
    print(json.dumps(inspect(blob, records), indent=2))


if __name__ == "__main__":
    main()
