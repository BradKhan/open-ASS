"""Browser probe safety and local-preview tests; no browser binary required."""
import json
import tempfile
import unittest
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlparse

from scripts import browser_probe as bp


class BrowserProbeTests(unittest.TestCase):
    def test_png_dimensions_reads_exact_header(self):
        raw = bp.PNG + b"\x00\x00\x00\x0dIHDR" + (320).to_bytes(4, "big") + (844).to_bytes(4, "big")
        self.assertEqual(bp.png_dimensions(raw), (320, 844))

    def test_png_dimensions_rejects_invalid_signature(self):
        with self.assertRaises(bp.BrowserError):
            bp.png_dimensions(b"not a png")

    def test_safe_url_removes_credentials_and_query(self):
        self.assertEqual(bp.safe_url("https://user:pass@example.com/path?token=secret#frag"), "https://example.com/path")

    def test_evidence_json_writer_produces_parseable_newline_terminated_json(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "report.json"
            bp.write_json(path, {"passed": True})
            raw = path.read_bytes()
            self.assertTrue(raw.endswith(b"\n"))
            self.assertEqual(json.loads(raw), {"passed": True})

    def test_local_html_is_served_only_on_loopback(self):
        with tempfile.TemporaryDirectory(dir=bp.ROOT) as temp:
            html = Path(temp) / "index.html"
            html.write_text("<!doctype html><title>Local preview</title>", encoding="utf-8")
            server, thread, url = bp._local_server(html)
            try:
                parsed = urlparse(url)
                self.assertEqual(parsed.hostname, "127.0.0.1")
                with urllib.request.urlopen(url, timeout=5) as response:
                    self.assertEqual(response.status, 200)
                    self.assertIn(b"Local preview", response.read())
                secret = Path(temp) / "private.txt"
                secret.write_text("must not be served", encoding="utf-8")
                from urllib.error import HTTPError
                with self.assertRaises(HTTPError) as denied:
                    urllib.request.urlopen(url.rsplit("/", 1)[0] + "/private.txt", timeout=5)
                self.assertEqual(denied.exception.code, 404)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)

    def test_local_html_outside_repository_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            html = Path(temp) / "outside.html"
            html.write_text("<title>Outside</title>", encoding="utf-8")
            with self.assertRaisesRegex(bp.BrowserError, "inside the repository"):
                bp._local_server(html)

    def test_capture_requires_exact_current_head(self):
        def git_results(command, **kwargs):
            value = str(bp.ROOT) if command[-1] == "--show-toplevel" else "b" * 40
            return SimpleNamespace(returncode=0, stdout=value, stderr="")
        with patch.object(bp.subprocess, "run", side_effect=git_results):
            with self.assertRaisesRegex(bp.BrowserError, "current checked-out Git HEAD"):
                bp.probe("https://preview.example.test", bp.ROOT / "scripts/browser_probe.py",
                         bp.ROOT / ".openass/test-output", "a" * 40)

    def test_capture_rejects_incomplete_viewport_matrix(self):
        def git_results(command, **kwargs):
            value = str(bp.ROOT) if command[-1] == "--show-toplevel" else "a" * 40
            return SimpleNamespace(returncode=0, stdout=value, stderr="")
        with patch.object(bp.subprocess, "run", side_effect=git_results):
            with self.assertRaisesRegex(bp.BrowserError, "required viewports"):
                bp.probe("https://preview.example.test", bp.ROOT / "scripts/browser_probe.py",
                         bp.ROOT / ".openass/test-output", "a" * 40, viewports=(320, 390))


if __name__ == "__main__":
    unittest.main()
