"""Read-only live verification distinguishes padding from stale/corrupt scripts."""
import contextlib
import gzip
import io
import json
from pathlib import Path
import tempfile
import unittest

import build_native as builder
from asset_codec import encode
from asset_transform import DIRECT_TRANSFORM, pack_direct
from verify_live_ui import compare, digest, installed_version, plan


class LiveVerificationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.expected = self.root / "build/served-native-ui"
        self.live = self.root / "live"
        self.binary = self.root / "test.bin"
        self.binary.write_bytes(b"firmware fixture")
        self.paths = ["/default.htm", "/Help/hlpconf.htm", "/Help/hlpnetw.htm"]
        self.make_ui(self.expected, "0.5.11-beta.7")
        self.make_ui(self.live, "0.5.11-beta.7")
        (self.root / "build/VALIDATION.json").write_text(json.dumps({
            "custom_sha256": digest(self.binary.read_bytes()),
            "repurposed_original_help_pages": [self.paths[-1], self.paths[1]]
        }))

    def make_ui(self, folder, version):
        (folder / "Help").mkdir(parents=True, exist_ok=True)
        source = ('body{color:black}\0U.uiVersion=\'' + version + "';").encode()
        data = gzip.compress(pack_direct(source, ["body", "uiVersion"]), mtime=0)
        enc = encode(data, "base122")
        (folder / "default.htm").write_text(builder.index_page(self.paths[1:]) + "  ")
        (folder / self.paths[1].lstrip("/")).write_bytes(
            b'window.H910P_PACK="";window.H910P_PACK+="' + enc.encode("ascii") + b'";    ')
        (folder / self.paths[2].lstrip("/")).write_bytes(
            ("  \n".join(builder.browser_bootstrap(len(enc), len(data), "base122", DIRECT_TRANSFORM)) + "\n    ").encode())

    def outcome(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            ok = compare(self.root, self.live, self.binary)
        return ok, buf.getvalue()

    def test_exact_and_padding_only(self):
        self.assertEqual(plan(self.root, self.binary), self.paths)
        self.assertTrue(self.outcome()[0])
        for path in self.paths:
            f = self.live / path.lstrip("/")
            f.write_bytes(f.read_bytes().rstrip(b" \t\r\n").replace(b"  \n", b"\r\n"))
        ok, log = self.outcome()
        self.assertTrue(ok, log)
        self.assertIn("ROM PADDING ONLY", log)
        self.assertIn("Live UI version: 0.5.11-beta.7", log)

    def test_old_firmware_and_changed_bootstrap(self):
        self.make_ui(self.live, "0.5.11-beta.6")
        ok, log = self.outcome()
        self.assertFalse(ok)
        self.assertIn("Live UI version: 0.5.11-beta.6", log)
        self.make_ui(self.live, "0.5.11-beta.7")
        f = self.live / self.paths[-1].lstrip("/")
        f.write_bytes(f.read_bytes().replace(b"Browser lacks gzip support", b"Changed"))
        self.assertFalse(self.outcome()[0])

    def test_payload_whitespace_not_ignored(self):
        f = self.live / self.paths[1].lstrip("/")
        f.write_bytes(f.read_bytes().replace(b'";    ', b' ";    '))
        ok, log = self.outcome()
        self.assertFalse(ok)
        self.assertIn("PACKED PAYLOAD MISMATCH", log)

    def test_missing_resource_and_wrong_image(self):
        (self.live / self.paths[-1].lstrip("/")).unlink()
        self.assertFalse(self.outcome()[0])
        self.binary.write_bytes(b"wrong")
        with self.assertRaises(ValueError):
            plan(self.root, self.binary)


if __name__ == "__main__":
    unittest.main()
