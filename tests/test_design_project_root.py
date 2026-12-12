"""Cross-repository design CLI tests: framework authority stays separate from target projects."""
import hashlib
import json
import subprocess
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
            with patch.object(
                browser_probe.subprocess, "run",
                return_value=SimpleNamespace(returncode=0, stdout="b" * 40, stderr=""),
            ) as run:
                with self.assertRaisesRegex(browser_probe.BrowserError, "current checked-out Git HEAD"):
                    browser_probe.probe(
                        "https://preview.example.test", axe, root / ".openass/evidence",
                        "a" * 40, root=root,
                    )
            self.assertEqual(Path(run.call_args.kwargs["cwd"]), root.resolve())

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
