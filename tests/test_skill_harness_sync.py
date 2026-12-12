import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts import skills_harness_sync as sync


RECORD = {
    "id": "efficient-context",
    "source": "BradKhan/open-ASS",
    "revision": "e71771e210870c12e67477c1b4a15bc8d593ea30",
    "directory": ".agents/skills/efficient-context",
    "license": "MIT",
    "description": "Context efficiency"
}


class HarnessSkillSyncTests(unittest.TestCase):
    def test_source_is_pinned_to_catalog_commit_and_directory(self):
        self.assertEqual(
            sync.pinned_source(RECORD),
            "https://github.com/BradKhan/open-ASS/tree/"
            "e71771e210870c12e67477c1b4a15bc8d593ea30/"
            ".agents/skills/efficient-context"
        )

    def test_verified_skill_is_copied_to_claude_and_hermes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            canonical = root / ".agents/skills/efficient-context"
            canonical.mkdir(parents=True)
            source = "---\nname: efficient-context\ndescription: Context efficiency\n---\n"
            (canonical / "SKILL.md").write_text(source, encoding="utf-8")
            captured = []

            def runner(command, **kwargs):
                captured.append(command)
                for directory, _agent in sync.TARGETS:
                    target = root / directory / "efficient-context"
                    target.mkdir(parents=True)
                    (target / "SKILL.md").write_text(source, encoding="utf-8")
                (root / "skills-lock.json").write_text(json.dumps({
                    "skills": [{
                        "name": "efficient-context",
                        "commit": RECORD["revision"]
                    }]
                }), encoding="utf-8")
                return SimpleNamespace(returncode=0, stdout="", stderr="")

            with patch.object(sync.skills, "audit", return_value=["efficient-context"]):
                result = sync.sync([RECORD], root, runner)

            self.assertEqual(result[0]["id"], "efficient-context")
            self.assertEqual(set(result[0]["targets"]), {"claude-code", "hermes-agent"})
            self.assertIn("skills@1.10.1", captured[0])
            self.assertIn("--agent", captured[0])
            self.assertIn("claude-code", captured[0])
            self.assertIn("hermes-agent", captured[0])
            self.assertIn("--copy", captured[0])
            self.assertIn(RECORD["revision"], captured[0][4])

    def test_unverified_canonical_skill_blocks_external_installer(self):
        called = []
        with patch.object(sync.skills, "audit", return_value=[]):
            with self.assertRaisesRegex(sync.SkillSyncError, "install and audit"):
                sync.sync([RECORD], Path("."), lambda *a, **k: called.append(True))
        self.assertEqual(called, [])

    def test_tampered_target_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            canonical = root / ".agents/skills/efficient-context"
            canonical.mkdir(parents=True)
            (canonical / "SKILL.md").write_text("trusted", encoding="utf-8")

            def runner(command, **kwargs):
                target = root / ".claude/skills/efficient-context"
                target.mkdir(parents=True)
                (target / "SKILL.md").write_text("tampered", encoding="utf-8")
                other = root / ".hermes/skills/efficient-context"
                other.mkdir(parents=True)
                (other / "SKILL.md").write_text("trusted", encoding="utf-8")
                (root / "skills-lock.json").write_text(json.dumps({
                    "skill": "efficient-context", "commit": RECORD["revision"]
                }), encoding="utf-8")
                return SimpleNamespace(returncode=0, stdout="", stderr="")

            with patch.object(sync.skills, "audit", return_value=["efficient-context"]):
                with self.assertRaisesRegex(sync.SkillSyncError, "differs from pinned"):
                    sync.sync([RECORD], root, runner)


if __name__ == "__main__":
    unittest.main()
