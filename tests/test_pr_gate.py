"""PR policy and read-only visual evidence gate tests."""
import hashlib
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import pr_gate as gate
from scripts import product_quality as quality


def git(root, *args):
    env = os.environ.copy()
    env.setdefault("GIT_AUTHOR_DATE", "2026-12-11T12:00:00Z")
    env.setdefault("GIT_COMMITTER_DATE", "2026-12-11T12:00:00Z")
    result = subprocess.run(["git", *args], cwd=root, env=env, capture_output=True, text=True, check=False)
    if result.returncode:
        raise AssertionError(result.stderr)
    return result.stdout.strip()


def png(width, height):
    return quality.PNG + b"\x00\x00\x00\x0dIHDR" + width.to_bytes(4, "big") + height.to_bytes(4, "big") + b"\x08\x02\x00\x00\x00" + b"\x00\x00\x00\x00"


class PolicyTests(unittest.TestCase):
    def test_sensitive_framework_changes_require_critical_risk(self):
        self.assertEqual(gate.required_risk(["scripts/pr_gate.py"]), "critical")
        self.assertEqual(gate.required_risk(["src/components/hero.tsx"]), "standard")
        self.assertEqual(gate.required_risk(["README.md"]), "fast")

    def test_visual_change_detection_excludes_evidence_and_tasks(self):
        paths = [
            "src/components/hero.tsx",
            "design/tasks/42.json",
            "design/evidence/42.json",
            "design/evidence/42/viewport-320.png",
            "docs/architecture.md",
        ]
        self.assertEqual(gate.visual_changes(paths), ["src/components/hero.tsx"])

    def test_visual_copy_and_design_tokens_trigger_gate(self):
        self.assertTrue(gate.is_visual_path("website/content/homepage.md"))
        self.assertTrue(gate.is_visual_path("src/design-tokens.json"))
        self.assertTrue(gate.is_visual_path("public/brand/apollo.svg"))
        self.assertFalse(gate.is_visual_path("scripts/database_migration.py"))

    def test_pr_body_requires_risk_issue_verification_and_security_review(self):
        body = "Issue: #53\nRisk: critical\nVerification: tests passed\nSecurity review: independent review required\n"
        result = gate.check(body, ["scripts/pr_gate.py"])
        self.assertEqual(result["minimum"], "critical")
        with self.assertRaisesRegex(gate.GateError, "Security review"):
            gate.check("Issue: #53\nRisk: critical\nVerification: tests\n", ["scripts/pr_gate.py"])


class VisualEvidenceGateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "config").mkdir()
        (self.root / "config/owners.json").write_text(
            json.dumps({"version": 1, "github_logins": ["project-owner"], "delegated_github_logins": ["agent-bot"]}) + "\n"
        )
        git(self.root, "init", "-q")
        git(self.root, "config", "user.email", "test@example.invalid")
        git(self.root, "config", "user.name", "Test Author")
        (self.root / "DESIGN.md").write_text("# Project design authority\n\nApproved visual rules.\n")
        (self.root / "src").mkdir()
        (self.root / "src/hero.css").write_text(".hero { color: #111; }\n")
        (self.root / "design/tasks").mkdir(parents=True)
        design_bytes = (self.root / "DESIGN.md").read_bytes()
        self.reference = "https://github.com/example-org/example-project/issues/42#issuecomment-12345"
        task = {
            "version": 1,
            "canonical_issue": "example-org/example-project#42",
            "goal": "Refine the product landing page while preserving its established identity and content hierarchy.",
            "scope": ["Hero composition and responsive behavior"],
            "constraints": ["Preserve approved copy and brand tokens"],
            "acceptance": ["No horizontal overflow at all required viewport widths"],
            "source_of_truth": [{
                "path": "DESIGN.md",
                "sha256": hashlib.sha256(design_bytes).hexdigest(),
                "role": "Project design authority",
            }],
            "references": [{
                "id": "ref-01",
                "source": "Approved reference",
                "url": "https://example.com/reference",
                "traits": ["Editorial hierarchy"],
            }],
            "status": "approved",
            "approval": {
                "status": "approved",
                "approver": "project-owner",
                "reference": self.reference,
                "approved_at": "2026-12-11T10:00:00Z",
                "task_sha256": "",
            },
        }
        task["approval"]["task_sha256"] = quality.design_task_digest(task)
        self.task_digest = task["approval"]["task_sha256"]
        (self.root / "design/tasks/42.json").write_text(json.dumps(task, indent=2) + "\n")
        git(self.root, "add", ".")
        git(self.root, "commit", "-qm", "approved design task")
        self.tested_sha = git(self.root, "rev-parse", "HEAD")
        self.task_commit_sha = self.tested_sha

        (self.root / "design/evidence/42").mkdir(parents=True)
        source_url = "https://preview.example.test/"
        browser = {
            "passed": True,
            "target": source_url,
            "checks": [{
                "viewport": width,
                "viewport_height": quality.VIEWPORT_HEIGHTS[width],
                "horizontal_overflow": False,
                "broken_images": 0,
                "font_errors": 0,
            } for width in quality.DEFAULT_VIEWPORTS],
            "console_errors": [],
            "page_errors": [],
            "failed_requests": [],
            "failed_responses": [],
            "reduced_motion": {"reduced_motion": True, "animations": 0},
        }
        accessibility = {
            "violations": [],
            "passes": [{"id": "color-contrast", "viewport": width} for width in quality.DEFAULT_VIEWPORTS],
            "incomplete": [],
            "blockers": 0,
            "viewport_coverage": list(quality.DEFAULT_VIEWPORTS),
            "standard": "WCAG 2.2 AA axe-core tags",
        }
        artifacts = []

        def add(kind, relative, payload, **metadata):
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(payload)
            artifacts.append({
                "kind": kind, "path": relative,
                "sha256": hashlib.sha256(payload).hexdigest(),
                **metadata,
            })

        add("browser", "design/evidence/42/browser.json", json.dumps(browser).encode())
        add("accessibility", "design/evidence/42/accessibility.json", json.dumps(accessibility).encode())
        for width in quality.DEFAULT_VIEWPORTS:
            height = quality.VIEWPORT_HEIGHTS[width]
            shot_height = max(height, 1100)
            add(
                "screenshot",
                "design/evidence/42/viewport-" + str(width) + ".png",
                png(width, shot_height),
                viewport=width, width=width, height=shot_height, viewport_height=height,
            )
        self.evidence = {
            "version": 1,
            "task_id": "42",
            "head_sha": self.tested_sha,
            "test_exit": 0,
            "source_url": source_url,
            "viewports": list(quality.DEFAULT_VIEWPORTS),
            "artifacts": artifacts,
            "review": {
                "reviewed": True,
                "reviewer": "independent-reviewer",
                "reviewed_sha": self.tested_sha,
                "verdict": "approved",
                "reference_match": "pass",
                "notes": "Reviewed all screenshots and confirmed alignment with the approved design direction.",
            },
        }
        (self.root / "design/evidence/42.json").write_text(json.dumps(self.evidence, indent=2) + "\n")
        git(self.root, "add", "design/evidence")
        git(self.root, "commit", "-qm", "add exact-source visual evidence")
        self.head_sha = git(self.root, "rev-parse", "HEAD")
        self.pull = {
            "number": 99,
            "user": {"login": "implementation-author"},
            "base": {"repo": {"full_name": "example-org/example-project"}},
            "head": {"sha": self.head_sha},
        }
        self.comment = {
            "html_url": self.reference,
            "user": {"login": "project-owner", "type": "User"},
            "issue_url": "https://api.github.com/repos/example-org/example-project/issues/42",
            "body": "APPROVE DESIGN TASK " + self.task_digest,
            "created_at": "2026-12-11T10:00:00Z",
        }
        self.reviews = [{
            "user": {"login": "independent-reviewer", "type": "User"},
            "state": "APPROVED",
            "commit_id": self.head_sha,
            "submitted_at": "2026-12-11T13:00:00Z",
        }]
        self.root_patch = patch.object(gate, "ROOT", self.root)
        self.root_patch.start()
        self.addCleanup(self.root_patch.stop)

    def tearDown(self):
        self.temp.cleanup()

    def api(self, path):
        if "/issues/comments/" in path:
            return self.comment
        if "/pulls/99/reviews" in path:
            return self.reviews
        raise AssertionError("unexpected GitHub API path: " + path)

    def _set_delegated_authorization(self, agent="agent-bot", delegated_by="project-owner"):
        artifact_payloads = {item["path"]: (self.root / item["path"]).read_bytes() for item in self.evidence["artifacts"]}
        git(self.root, "reset", "--hard", self.task_commit_sha)
        task_path = self.root / "design/tasks/42.json"
        task = json.loads(task_path.read_text())
        self.reference = "https://github.com/example-org/example-project/issues/42#issuecomment-54321"
        task["approval"] = {
            "status": "approved",
            "mode": "delegated_agent",
            "approver": agent,
            "delegated_by": delegated_by,
            "reference": self.reference,
            "approved_at": "2026-12-11T10:00:00Z",
            "task_sha256": quality.design_task_digest(task),
        }
        task_path.write_text(json.dumps(task, indent=2) + "\n")
        git(self.root, "add", "design/tasks/42.json")
        git(self.root, "commit", "-qm", "record delegated task authorization")
        self.tested_sha = git(self.root, "rev-parse", "HEAD")
        self.evidence["head_sha"] = self.tested_sha
        self.evidence["review"]["reviewed_sha"] = self.tested_sha
        for relative, payload in artifact_payloads.items():
            destination = self.root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(payload)
        (self.root / "design/evidence/42.json").write_text(json.dumps(self.evidence, indent=2) + "\n")
        git(self.root, "add", "design/evidence/42.json")
        git(self.root, "commit", "-qm", "refresh exact-source evidence after authorization")
        self.head_sha = git(self.root, "rev-parse", "HEAD")
        self.pull["head"]["sha"] = self.head_sha
        self.comment = {
            "html_url": self.reference,
            "user": {"login": agent, "type": "User"},
            "issue_url": "https://api.github.com/repos/example-org/example-project/issues/42",
            "body": (
                "Delegated task authorization recorded by the agent.\n"
                "DELEGATED DESIGN AUTHORIZATION " + task["approval"]["task_sha256"] + "\n"
                "DELEGATED BY @" + delegated_by + "\n"
                "Based on explicit owner instruction in the active ChatGPT conversation."
            ),
            "created_at": "2026-12-11T10:00:00Z",
        }
        self.reviews = [{
            "user": {"login": "independent-reviewer", "type": "User"},
            "state": "APPROVED",
            "commit_id": self.head_sha,
            "submitted_at": "2026-12-11T13:00:00Z",
        }]

    def test_visual_pr_passes_with_delegated_authorization_and_current_head_review(self):
        self._set_delegated_authorization()
        with patch.object(gate, "github_get_json", side_effect=self.api):
            result = gate.validate_design_pr(self.pull, 42)
        self.assertEqual(result["status"], "visual-evidence-verified")
        self.assertEqual(result["task_authorization"]["mode"], "delegated_agent")
        self.assertEqual(result["task_authorization"]["delegated_by"], "project-owner")

    def test_visual_pr_rejects_unallowlisted_delegated_agent(self):
        self._set_delegated_authorization(agent="untrusted-agent")
        with patch.object(gate, "github_get_json", side_effect=self.api):
            with self.assertRaisesRegex(gate.GateError, "not an allowlisted delegated agent"):
                gate.validate_design_pr(self.pull, 42)

    def test_visual_pr_rejects_unallowlisted_delegating_owner(self):
        self._set_delegated_authorization(delegated_by="untrusted-owner")
        with patch.object(gate, "github_get_json", side_effect=self.api):
            with self.assertRaisesRegex(gate.GateError, "delegating owner is not"):
                gate.validate_design_pr(self.pull, 42)

    def test_visual_pr_rejects_delegated_comment_without_exact_authorization(self):
        self._set_delegated_authorization()
        self.comment = dict(self.comment, body="Proceeding without a recorded digest.")
        with patch.object(gate, "github_get_json", side_effect=self.api):
            with self.assertRaisesRegex(gate.GateError, "exact task digest"):
                gate.validate_design_pr(self.pull, 42)

    def test_visual_pr_passes_only_with_owner_approval_and_current_head_review(self):
        with patch.object(gate, "github_get_json", side_effect=self.api):
            result = gate.validate_design_pr(self.pull, 42)
        self.assertEqual(result["status"], "visual-evidence-verified")
        self.assertEqual(result["tested_sha"], self.tested_sha)
        self.assertEqual(result["pr_head_sha"], self.head_sha)
        self.assertEqual(result["artifacts"], 7)

    def test_visual_pr_rejects_comment_without_explicit_approval(self):
        self.comment = dict(self.comment, body="I have read the proposal.")
        with patch.object(gate, "github_get_json", side_effect=self.api):
            with self.assertRaisesRegex(gate.GateError, "exact task digest"):
                gate.validate_design_pr(self.pull, 42)

    def test_visual_pr_rejects_owner_approval_from_a_bot(self):
        self.comment = dict(self.comment, user={"login": "project-owner", "type": "Bot"})
        with patch.object(gate, "github_get_json", side_effect=self.api):
            with self.assertRaisesRegex(gate.GateError, "human GitHub user"):
                gate.validate_design_pr(self.pull, 42)

    def test_visual_pr_rejects_independent_review_from_a_bot(self):
        self.reviews = [{
            "user": {"login": "independent-reviewer", "type": "Bot"},
            "state": "APPROVED",
            "commit_id": self.head_sha,
            "submitted_at": "2026-12-11T13:00:00Z",
        }]
        with patch.object(gate, "github_get_json", side_effect=self.api):
            with self.assertRaisesRegex(gate.GateError, "independent reviewer must approve"):
                gate.validate_design_pr(self.pull, 42)

    def test_visual_pr_rejects_missing_owner_approval(self):
        self.comment = dict(self.comment, user={"login": "unrelated-user"})
        with patch.object(gate, "github_get_json", side_effect=self.api):
            with self.assertRaisesRegex(gate.GateError, "author does not match"):
                gate.validate_design_pr(self.pull, 42)

    def test_visual_pr_rejects_review_not_on_current_head(self):
        self.reviews = [{
            "user": {"login": "independent-reviewer"},
            "state": "APPROVED",
            "commit_id": self.tested_sha,
            "submitted_at": "2026-12-11T13:00:00Z",
        }]
        with patch.object(gate, "github_get_json", side_effect=self.api):
            with self.assertRaisesRegex(gate.GateError, "current PR head SHA"):
                gate.validate_design_pr(self.pull, 42)

    def test_visual_pr_rejects_source_changes_after_capture(self):
        (self.root / "src/hero.css").write_text(".hero { color: #fff; }\n")
        git(self.root, "add", "src/hero.css")
        git(self.root, "commit", "-qm", "unreviewed source change after capture")
        self.pull["head"]["sha"] = git(self.root, "rev-parse", "HEAD")
        with patch.object(gate, "github_get_json", side_effect=self.api):
            with self.assertRaisesRegex(gate.GateError, "source must not change after capture"):
                gate.validate_design_pr(self.pull, 42)

    def test_visual_pr_rejects_author_as_visual_reviewer(self):
        evidence = dict(self.evidence)
        evidence["review"] = dict(evidence["review"], reviewer="implementation-author")
        (self.root / "design/evidence/42.json").write_text(json.dumps(evidence, indent=2) + "\n")
        git(self.root, "add", "design/evidence/42.json")
        git(self.root, "commit", "-qm", "tamper evidence reviewer")
        self.pull["head"]["sha"] = git(self.root, "rev-parse", "HEAD")
        with patch.object(gate, "github_get_json", side_effect=self.api):
            with self.assertRaisesRegex(gate.GateError, "independent of the PR author"):
                gate.validate_design_pr(self.pull, 42)


if __name__ == "__main__":
    unittest.main()
