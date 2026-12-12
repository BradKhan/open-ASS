"""Design runtime doctor tests."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import design_runtime


class DesignRuntimeDoctorTests(unittest.TestCase):
    def test_doctor_reports_missing_tools_without_claiming_readiness(self):
        lock = {
            "version": 1,
            "node": {"version": "22.21.1", "npm": "10.9.4"},
            "python": {"minimum": "3.11", "playwright": "1.66.0", "venv": ".openass/runtime/python"},
            "npm": {
                "impeccable": "4.13.8",
                "ui_ux_pro_max_cli": "2.15.0",
                "playwright": "1.66.0",
                "playwright_cli": "0.1.26",
                "axe_core": "4.14.1",
            },
            "paths": {
                "runtime": ".openass/runtime",
                "impeccable": ".openass/runtime/node_modules/.bin/impeccable",
                "uipro": ".openass/runtime/node_modules/.bin/uipro",
                "playwright_cli": ".openass/runtime/node_modules/.bin/playwright-cli",
                "playwright": ".openass/runtime/node_modules/.bin/playwright",
                "axe": ".openass/runtime/node_modules/axe-core/axe.min.js",
            },
            "taste": {
                "skill": "design-taste-frontend",
                "entrypoint": "scripts/gate.mjs",
                "consistency": "scripts/consistency.mjs",
                "copy_lint": "scripts/copy-lint.mjs",
                "layout": "assets/layout/check.mjs",
                "performance": "scripts/perf.mjs",
                "screenshot": "scripts/shoot.mjs",
            },
        }
        with tempfile.TemporaryDirectory(prefix="openass-doctor-") as temporary:
            output = io.StringIO()
            with (
                patch.object(design_runtime, "ROOT", Path(temporary)),
                patch.object(design_runtime, "load_lock", return_value=lock),
                patch.object(design_runtime, "skill_status", return_value=(False, [], ["missing profile"])),
                patch.object(design_runtime.shutil, "which", return_value=None),
                contextlib.redirect_stdout(output),
            ):
                exit_code = design_runtime.doctor(as_json=True)

        report = json.loads(output.getvalue())
        checks = {item["name"]: item for item in report["checks"]}
        expected_missing = {
            "node", "npm",
            "npm:impeccable", "npm:ui-ux-pro-max-cli", "npm:playwright",
            "npm:@playwright/cli", "npm:axe-core",
            "binary:impeccable", "binary:uipro", "binary:playwright-cli",
            "binary:playwright", "binary:axe-core",
            "python:playwright", "chromium", "skill-bundles",
            "taste:entrypoint", "taste:consistency", "taste:copy_lint",
            "taste:layout", "taste:performance", "taste:screenshot",
        }
        self.assertEqual(exit_code, 1)
        self.assertEqual(report["status"], "incomplete")
        self.assertTrue(expected_missing <= set(report["missing"]))
        self.assertTrue(all(not checks[name]["ok"] for name in expected_missing))
        self.assertEqual(checks["node"]["actual"], "missing")
        self.assertEqual(checks["npm"]["actual"], "missing")
        self.assertEqual(checks["npm:impeccable"]["actual"], "missing")
        self.assertEqual(checks["python:playwright"]["actual"], "runtime venv missing")
        self.assertEqual(checks["chromium"]["actual"], "runtime venv missing")
        self.assertTrue(checks["python"]["ok"], "system Python meets the pinned minimum")


if __name__ == "__main__":
    unittest.main()
