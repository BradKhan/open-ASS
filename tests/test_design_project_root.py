"""Cross-repository design CLI tests: framework authority stays separate from target projects."""
import contextlib
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts import browser_probe, design, design_runtime, skills


def git_repo(root):
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)


def draft_task(root):
    source = b"# Project design authority\n\nOwner-approved source of truth.\n"
    (root / "DESIGN.md").write_bytes(source)
    return {
        "version": 1,
        "canonical_issue": "example-org/example-project#42",
        "goal": "Refine the product experience while preserving its accepted design direction and content hierarchy.",
        "scope": ["Responsive page composition"],
        "constraints": ["Preserve approved project identity"],
        "acceptance": ["No horizontal overflow at required viewport widths"],
        "source_of_truth": [{
            "path": "DESIGN.md",
            "sha256": hashlib.sha256(source).hexdigest(),
            "role": "Project design authority",
        }],
        "references": [{
            "id": "approved-reference",
            "source": "Owner-selected reference",
            "url": "https://example.com/reference",
            "traits": ["Editorial hierarchy"],
        }],
        "status": "draft",
        "approval": {"status": "pending"},
    }


class ProjectRootTests(unittest.TestCase):
    def test_resolves_explicit_target_git_repository(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            git_repo(root)
            self.assertEqual(design.resolve_project_root(root), root.resolve())

    def test_rejects_nested_directory_as_project_root(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            git_repo(root)
            nested = root / "website"
            nested.mkdir()
            with self.assertRaisesRegex(design.DesignError, "top level"):
                design.resolve_project_root(nested)

    def test_rejects_symlinked_project_root(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "repo"
            root.mkdir()
            git_repo(root)
            alias = Path(temp) / "alias"
            try:
                alias.symlink_to(root, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("directory symlinks are unavailable")
            with self.assertRaisesRegex(design.DesignError, "symlink"):
                design.resolve_project_root(alias)

    def test_project_paths_reject_parent_symlinks_and_outside_absolute_paths(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            outside = Path(temp) / "outside"
            root.mkdir()
            outside.mkdir()
            (outside / "private.txt").write_text("private")
            try:
                (root / "linked").symlink_to(outside, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("directory symlinks are unavailable")
            with self.assertRaisesRegex(design.DesignError, "symlink"):
                design.checked_path("linked/private.txt", root=root)
            with self.assertRaisesRegex(design.DesignError, "outside"):
                design.checked_path(outside / "private.txt", root=root)

    def test_read_json_uses_target_project_not_framework_root(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            git_repo(root)
            (root / "design").mkdir()
            (root / "design/task.json").write_text('{"project":"target"}')
            self.assertEqual(
                design.read_json("design/task.json", root=root),
                {"project": "target"},
            )

    def test_validate_task_cli_reads_target_project_sources(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            git_repo(root)
            (root / "design/tasks").mkdir(parents=True)
            task = draft_task(root)
            (root / "design/tasks/42.json").write_text(json.dumps(task))
            result = design.main([
                "validate-task", "--task", "design/tasks/42.json",
                "--issue", "42", "--project-root", str(root),
            ])
            self.assertEqual(result, 0)

    def test_skill_install_routes_to_target_and_uses_framework_catalog(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            git_repo(root)
            catalog = {"profiles": {}, "skills": []}
            records = [{"id": "sample"}]
            with patch.object(design.skills, "load", return_value=catalog):
                with patch.object(design.skills, "selected", return_value=records):
                    with patch.object(design.skills, "install", return_value=["sample"]) as installer:
                        result = design.install_skills(SimpleNamespace(project_root=root, profile=[]))
            self.assertEqual(result, 0)
            installer.assert_called_once_with(records, root.resolve(), catalog_root=design.ROOT)

    def test_runtime_paths_are_confined_to_target_project(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            expected = root / ".openass/runtime/bin"
            self.assertEqual(
                design_runtime.repo_path(".openass/runtime/bin", root=root),
                expected,
            )

    def test_runtime_rejects_symlinked_parent_in_target_project(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            outside = Path(temp) / "outside"
            root.mkdir()
            outside.mkdir()
            try:
                (root / ".openass").symlink_to(outside, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("directory symlinks are unavailable")
            with self.assertRaisesRegex(design_runtime.RuntimeErrorDetail, "symlink"):
                design_runtime.repo_path(".openass/runtime", root=root)

    def test_skill_status_audits_target_project_against_framework_catalog(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with patch.object(design.skills, "audit", return_value=["target-skill"]) as audit:
                ok, installed, missing = design_runtime.skill_status(root)
            audit.assert_called_once_with(root, catalog_root=design.ROOT)
            self.assertIn("target-skill", installed)

    def test_browser_probe_checks_head_in_target_project(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            git_repo(root)
            axe = root / "axe.js"
            axe.write_text("/* axe fixture */")
            def git_results(command, **kwargs):
                if command[-1] == "--show-toplevel":
                    return SimpleNamespace(returncode=0, stdout=str(root.resolve()), stderr="")
                return SimpleNamespace(returncode=0, stdout="b" * 40, stderr="")
            with patch.object(browser_probe.subprocess, "run", side_effect=git_results) as run:
                with self.assertRaisesRegex(browser_probe.BrowserError, "current checked-out Git HEAD"):
                    browser_probe.probe(
                        "https://preview.example.test", axe, root / ".openass/evidence",
                        "a" * 40, root=root,
                    )
            self.assertEqual(Path(run.call_args.kwargs["cwd"]), root.resolve())

    def test_browser_probe_rejects_symlinked_or_nested_project_roots(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "repo"
            root.mkdir()
            git_repo(root)
            nested = root / "website"
            nested.mkdir()
            with self.assertRaisesRegex(browser_probe.BrowserError, "top level"):
                browser_probe.resolve_project_root(nested)
            alias = Path(temp) / "alias"
            try:
                alias.symlink_to(root, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("directory symlinks are unavailable")
            with self.assertRaisesRegex(browser_probe.BrowserError, "symlink"):
                browser_probe.resolve_project_root(alias)

    def test_skills_audit_cli_uses_target_project_and_framework_catalog(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            git_repo(root)
            with patch.object(skills, "audit", return_value=[]) as audit:
                with patch.object(sys, "argv", [
                    "skills.py", "audit", "--project-root", str(root)
                ]):
                    with contextlib.redirect_stdout(io.StringIO()):
                        skills.main()
            audit.assert_called_once_with(root.resolve(), catalog_root=skills.ROOT)

    def test_runtime_doctor_cli_resolves_target_project(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            git_repo(root)
            with patch.object(design_runtime, "doctor", return_value=0) as doctor:
                result = design_runtime.main(["doctor", "--project-root", str(root)])
            self.assertEqual(result, 0)
            doctor.assert_called_once_with(False, project_root=root.resolve())

    def test_validate_evidence_cli_uses_target_project(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            git_repo(root)
            evidence = root / "design/evidence/42.json"
            evidence.parent.mkdir(parents=True)
            evidence.write_text(json.dumps({"head_sha": "b" * 40}))
            with patch.object(
                design.product_quality, "verify_evidence",
                return_value={"status": "evidence-validated"},
            ) as verify:
                result = design.main([
                    "validate-evidence", "--evidence", "design/evidence/42.json",
                    "--project-root", str(root),
                ])
            self.assertEqual(result, 0)
            self.assertEqual(verify.call_args.kwargs["root"], root.resolve())
            self.assertEqual(verify.call_args.kwargs["expected_head_sha"], "b" * 40)

    def test_capture_writes_manifest_and_artifacts_to_target_project(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            git_repo(root)
            task = root / "design/tasks/42.json"
            task.parent.mkdir(parents=True)
            task.write_text("{}")
            python = root / ".openass/runtime/venv/bin/python"
            python.parent.mkdir(parents=True)
            python.write_text("#!/bin/sh\\n")
            axe = root / ".openass/runtime/axe.js"
            axe.write_text("/* pinned fixture */")
            head = "a" * 40

            def run_capture(command, **kwargs):
                command = [str(item) for item in command]
                if command[:3] == ["git", "rev-parse", "--show-toplevel"]:
                    return SimpleNamespace(returncode=0, stdout=str(root.resolve()), stderr="")
                if command[:3] == ["git", "rev-parse", "HEAD"]:
                    return SimpleNamespace(returncode=0, stdout=head, stderr="")
                output = Path(command[command.index("--out") + 1])
                output.mkdir(parents=True, exist_ok=True)
                (output / "manifest.json").write_text(json.dumps({
                    "head_sha": head,
                    "artifacts": [{"kind": "screenshot", "path": "design/evidence/42/desktop.png"}],
                }))
                return SimpleNamespace(returncode=0, stdout="", stderr="")

            with patch.object(design.product_quality, "validate_design_task"), \\
                 patch.object(design.product_quality, "verify_evidence", return_value={"status": "evidence-validated"}) as verify, \\
                 patch.object(design.design_runtime, "load_lock", return_value={"paths": {"axe": ".openass/runtime/axe.js"}}), \\
                 patch.object(design.design_runtime, "venv_python", return_value=python), \\
                 patch.object(design.design_runtime, "repo_path", return_value=axe), \\
                 patch.object(design.subprocess, "run", side_effect=run_capture):
                result = design.main([
                    "capture", "--task-id", "42", "--url", "https://preview.example.test",
                    "--project-root", str(root),
                ])
            self.assertEqual(result, 0)
            manifest = root / "design/evidence/42.json"
            self.assertTrue(manifest.is_file())
            self.assertFalse((root / "design/evidence/42/manifest.json").exists())
            self.assertEqual(verify.call_args.kwargs["root"], root.resolve())

    def test_local_html_capture_accepts_target_project_root(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            html = root / "preview.html"
            html.write_text("<!doctype html><title>Target</title>")
            server, thread, url = browser_probe._local_server(html, root=root)
            try:
                self.assertIn("127.0.0.1", url)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
