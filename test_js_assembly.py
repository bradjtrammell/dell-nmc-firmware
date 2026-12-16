"""Offline verification of the actual input to the firmware JS minifier."""
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch
import build_native as builder

class JavaScriptAssemblyTests(unittest.TestCase):
    def test_complete_production_bundle_has_valid_syntax(self):
        schema = "window.U=window.U||{};U.oemCatalog=[];"
        with patch.object(builder, "firmware_schema_source", return_value=schema):
            bundle = builder.assemble_js(b"")
        # The inline comment was previously extended over the rest of the file.
        self.assertIn("failure=e; // A rejected response is not proof the card made no change.\n", bundle)
        self.assertIn("U.rackImage=", bundle)
        self.assertIn("U.embedLogo(", bundle)
        result = subprocess.run(["node", "--check"], input=bundle, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_line_comments_and_asi_are_preserved_across_files(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/"one.js").write_text("var result = [] // preserve newline\nresult.push(1) // trailing comment", encoding="utf-8")
            (root/"two.js").write_text("(function(){result.push(2)})()\nconsole.log(result.join(','))", encoding="utf-8")
            with patch.object(builder, "SRC", root), patch.object(builder, "JAVASCRIPT_FILES", ["one.js", "two.js"]), patch.object(builder, "firmware_schema_source", return_value=""):
                bundle = builder.assemble_js(b"")
            result = subprocess.run(["node"], input=bundle, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), "1,2")

    def test_minifier_failure_includes_real_diagnostic(self):
        with patch.object(builder.shutil, "which", return_value="/test/terser"), patch.object(builder.subprocess, "run", return_value=subprocess.CompletedProcess([], 1, "", "Parse error: Unexpected token")):
            with self.assertRaisesRegex(RuntimeError, "Parse error: Unexpected token"):
                builder.minify_js("broken")

if __name__ == "__main__":
    unittest.main()
