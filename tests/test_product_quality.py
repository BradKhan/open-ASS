"""Product-quality and exact-source design-evidence tests."""
import hashlib
import json
import struct
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path

from scripts import design as design_cli
from scripts import product_quality as q


def png(width, height):
    return q.PNG + b"\x00\x00\x00\x0dIHDR" + struct.pack(">II", width, height) + b"\x08\x02\x00\x00\x00" + b"\x00\x00\x00\x00"


def evidence_fixture(root):
    head = "a" * 40
    source_url = "https://preview.example.test/"
    browser = {
        "passed": True,
        "target": source_url,
        "checks": [
            {
                "viewport": width,
                "viewport_height": q.VIEWPORT_HEIGHTS[width],
                "horizontal_overflow": False,
                "broken_images": 0,
                "font_errors": 0,
            }
            for width in q.DEFAULT_VIEWPORTS
        ],
        "console_errors": [],
        "page_errors": [],
        "failed_requests": [],
        "failed_responses": [],
        "reduced_motion": {"reduced_motion": True, "animations": 0},
    }
    accessibility = {
        "violations": [],
        "passes": [{"id": "color-contrast", "viewport": width} for width in q.DEFAULT_VIEWPORTS],
        "incomplete": [],
        "blockers": 0,
        "viewport_coverage": list(q.DEFAULT_VIEWPORTS),
        "standard": "WCAG 2.2 AA axe-core tags",
    }
    artifacts = []

    def add(kind, name, payload, **metadata):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
        artifacts.append({
            "kind": kind,
            "path": path.relative_to(root).as_posix(),
            "sha256": hashlib.sha256(payload).hexdigest(),
            **metadata,
        })

    add("browser", "design/evidence/42/browser.json", json.dumps(browser).encode())
    add("accessibility", "design/evidence/42/accessibility.json", json.dumps(accessibility).encode())
    for width in q.DEFAULT_VIEWPORTS:
        height = q.VIEWPORT_HEIGHTS[width]
        add(
            "screenshot",
            "design/evidence/42/viewport-" + str(width) + ".png",
            png(width, max(height, 1100)),
            viewport=width,
            width=width,
            height=max(height, 1100),
            viewport_height=height,
        )
    document = {
        "version": 1,
        "task_id": "42",
        "head_sha": head,
        "test_exit": 0,
        "source_url": source_url,
        "viewports": list(q.DEFAULT_VIEWPORTS),
        "artifacts": artifacts,
        "review": {
            "reviewed": False,
            "reviewer": "",
            "reviewed_sha": "",
            "verdict": "pending",
            "reference_match": "not-reviewed",
            "notes": "Awaiting independent visual review.",
        },
    }
    return document


class QualityTests(unittest.TestCase):
    def test_valid_semantic_html(self):
        html = '<!doctype html><html lang="en"><head><title>App</title></head><body><h1>App</h1><label for="q">Query</label><input id="q"><img src="x.png" alt=""><button>Go</button></body></html>'
        self.assertTrue(q.inspect_html(html)["passed"])

    def test_inaccessible_form_and_images_rejected(self):
        html = '<html><head><title>App</title></head><body><h1>App</h1><img src="x"><input><button></button></body></html>'
        report = q.inspect_html(html)
        self.assertFalse(report["passed"])
        self.assertGreaterEqual(len(report["errors"]), 4)

    def test_generic_copy_detected_as_warning(self):
        html = '<html lang="en"><title>T</title><h1>Unlock the power of magic</h1></html>'
        report = q.inspect_html(html)
        self.assertTrue(report["passed"])
        self.assertEqual(len(report["warnings"]), 1)

    def test_external_link_security(self):
        html = '<html lang="en"><title>T</title><h1>H</h1><a target="_blank" href="https://x">X</a></html>'
        self.assertFalse(q.inspect_html(html)["passed"])

    def test_plan_has_specialist_design_and_copy_review(self):
        report = q.quality_plan()
        steps = {item["step"]: item for item in report["stages"]}
        self.assertIn("browser-accessibility", steps)
        self.assertIn("task-authorization", steps)
        self.assertIn("copy-review", steps)
        self.assertIn("humanizer", steps["copy-review"]["skills"])
        self.assertEqual(steps["research"]["role"], "design-researcher")
        self.assertEqual(steps["domain-review"]["role"], "design-domain-reviewer")

    def test_approved_task_pins_design_authority_and_issue_comment(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            design = b"# Project design authority\n\nApproved visual system.\n"
            (root / "DESIGN.md").write_bytes(design)
            document = {
                "version": 1,
                "canonical_issue": "example-org/example-project#42",
                "goal": "Refine the product landing page while preserving its established identity and content hierarchy.",
                "scope": ["Hero composition and responsive behavior"],
                "constraints": ["Preserve approved copy and brand tokens"],
                "acceptance": ["No horizontal overflow at required viewport widths"],
                "source_of_truth": [{
                    "path": "DESIGN.md",
                    "sha256": hashlib.sha256(design).hexdigest(),
                    "role": "Project design authority",
                }],
                "references": [{
                    "id": "reference-01",
                    "source": "Approved reference",
                    "url": "https://example.com/reference",
                    "traits": ["Editorial hierarchy"],
                }],
                "status": "approved",
                "approval": {
                    "status": "approved",
                    "approver": "project-owner",
                    "reference": "https://github.com/example-org/example-project/issues/42#issuecomment-12345",
                    "approved_at": "2026-12-11T10:00:00Z",
                    "task_sha256": "",
                },
            }
            document["approval"]["task_sha256"] = q.design_task_digest(document)
            result = q.validate_design_task(document, expected_issue=42, require_approved=True, root=root)
            self.assertEqual(result["status"], "design-task-validated")

    def test_delegated_task_authorization_is_valid_and_names_delegating_owner(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            design = b"# Project design authority\n"
            (root / "DESIGN.md").write_bytes(design)
            document = {
                "version": 1,
                "canonical_issue": "example-org/example-project#42",
                "goal": "Refine the product landing page while preserving its established identity and content hierarchy.",
                "scope": ["Hero composition and responsive behavior"],
                "constraints": ["Preserve approved copy and brand tokens"],
                "acceptance": ["No horizontal overflow at all required viewport widths"],
                "source_of_truth": [{"path": "DESIGN.md", "sha256": hashlib.sha256(design).hexdigest(), "role": "Project design authority"}],
                "references": [{"id": "reference-01", "source": "Approved reference", "url": "https://example.com/reference", "traits": ["Editorial hierarchy"]}],
                "status": "approved",
                "approval": {
                    "status": "approved",
                    "mode": "delegated_agent",
                    "approver": "agent-bot",
                    "delegated_by": "project-owner",
                    "reference": "https://github.com/example-org/example-project/issues/42#issuecomment-12345",
                    "approved_at": "2026-12-11T10:00:00Z",
                    "task_sha256": "",
                },
            }
            document["approval"]["task_sha256"] = q.design_task_digest(document)
            result = q.validate_design_task(document, expected_issue=42, require_approved=True, root=root)
            self.assertEqual(result["authorization_mode"], "delegated_agent")

    def test_task_authorize_cli_records_delegated_user_instruction(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "config").mkdir()
            (root / "design/tasks").mkdir(parents=True)
            design = b"# Project design authority\\n"
            (root / "DESIGN.md").write_bytes(design)
            (root / "config/owners.json").write_text(json.dumps({
                "version": 1,
                "github_logins": ["project-owner"],
                "delegated_github_logins": ["agent-bot"],
            }))
            document = {
                "version": 1,
                "canonical_issue": "example-org/example-project#42",
                "goal": "Refine the product landing page while preserving its established identity and content hierarchy.",
                "scope": ["Hero composition and responsive behavior"],
                "constraints": ["Preserve approved copy and brand tokens"],
                "acceptance": ["No horizontal overflow at all required viewport widths"],
                "source_of_truth": [{"path": "DESIGN.md", "sha256": hashlib.sha256(design).hexdigest(), "role": "Project design authority"}],
                "references": [{"id": "reference-01", "source": "Approved reference", "url": "https://example.com/reference", "traits": ["Editorial hierarchy"]}],
                "status": "draft",
                "approval": {"status": "pending", "approver": "", "reference": "", "approved_at": "", "task_sha256": ""},
            }
            task_path = root / "design/tasks/42.json"
            task_path.write_text(json.dumps(document, indent=2))
            args = SimpleNamespace(
                task="design/tasks/42.json",
                issue=42,
                agent="agent-bot",
                delegated_by="project-owner",
                reference="https://github.com/example-org/example-project/issues/42#issuecomment-12345",
                approved_at="2026-12-11T10:00:00Z",
            )
            with patch.object(design_cli, "ROOT", root):
                result = design_cli.authorize_task(args)
                approved = json.loads(task_path.read_text())
            self.assertEqual(result, 0)
            self.assertEqual(approved["status"], "approved")
            self.assertEqual(approved["approval"]["mode"], "delegated_agent")
            self.assertEqual(approved["approval"]["delegated_by"], "project-owner")
            self.assertEqual(approved["approval"]["task_sha256"], q.design_task_digest(approved))

    def test_task_rejects_wrong_issue_approval_comment(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            payload = b"# Design\n"
            (root / "DESIGN.md").write_bytes(payload)
            document = {
                "version": 1,
                "canonical_issue": "example-org/example-project#42",
                "goal": "Refine the product landing page while preserving its established identity and content hierarchy.",
                "scope": ["Hero composition"],
                "constraints": ["Preserve approved copy"],
                "acceptance": ["No horizontal overflow"],
                "source_of_truth": [{"path": "DESIGN.md", "sha256": hashlib.sha256(payload).hexdigest(), "role": "authority"}],
                "references": [{"id": "ref", "source": "Approved", "url": "https://example.com", "traits": ["hierarchy"]}],
                "status": "approved",
                "approval": {
                    "status": "approved",
                    "approver": "owner",
                    "reference": "https://github.com/example-org/example-project/issues/43#issuecomment-12345",
                    "approved_at": "2026-12-11T10:00:00Z",
                    "task_sha256": "",
                },
            }
            document["approval"]["task_sha256"] = q.design_task_digest(document)
            with self.assertRaisesRegex(q.QualityError, "belong to the canonical issue"):
                q.validate_design_task(document, expected_issue=42, require_approved=True, root=root)

    def test_task_digest_binds_immutable_scope_but_not_approval_metadata(self):
        document = {
            "version": 1,
            "canonical_issue": "example-org/example-project#42",
            "goal": "Refine the product landing page while preserving its established identity and content hierarchy.",
            "scope": ["Hero composition"],
            "constraints": ["Preserve approved copy"],
            "acceptance": ["No horizontal overflow"],
            "source_of_truth": [{"path": "DESIGN.md", "sha256": "a" * 64, "role": "authority"}],
            "references": [{"id": "ref", "source": "Approved", "url": "https://example.com", "traits": ["hierarchy"]}],
            "status": "draft",
            "approval": {"status": "pending", "task_sha256": ""},
        }
        digest = q.design_task_digest(document)
        document["status"] = "approved"
        document["approval"] = {"status": "approved", "task_sha256": digest}
        self.assertEqual(q.design_task_digest(document), digest)
        document["scope"].append("Primary CTA")
        self.assertNotEqual(q.design_task_digest(document), digest)

    def test_task_rejects_stale_source_hash(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "DESIGN.md").write_text("# Initial\n")
            document = {
                "version": 1,
                "canonical_issue": "example-org/example-project#42",
                "goal": "Refine the product landing page while preserving its established identity and content hierarchy.",
                "scope": ["Hero composition"],
                "constraints": ["Preserve approved copy"],
                "acceptance": ["No horizontal overflow"],
                "source_of_truth": [{"path": "DESIGN.md", "sha256": hashlib.sha256(b"# Initial\n").hexdigest(), "role": "authority"}],
                "references": [{"id": "ref", "source": "Approved", "url": "https://example.com", "traits": ["hierarchy"]}],
                "status": "draft",
                "approval": {"status": "pending", "approver": "", "reference": "", "approved_at": "", "task_sha256": ""},
            }
            (root / "DESIGN.md").write_text("# Changed\n")
            with self.assertRaisesRegex(q.QualityError, "hash mismatch"):
                q.validate_design_task(document, root=root)

    def test_complete_browser_and_axe_evidence_validates_before_review(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            document = evidence_fixture(root)
            result = q.verify_evidence(document, root=root, expected_head_sha="a" * 40, require_review=False)
            self.assertEqual(result["status"], "evidence-validated")
            self.assertEqual(result["screenshots"], 5)
            self.assertEqual(result["artifacts"], 7)

    def test_review_is_bound_to_exact_tested_sha(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            document = evidence_fixture(root)
            document["review"] = {
                "reviewed": True,
                "reviewer": "independent-reviewer",
                "reviewed_sha": document["head_sha"],
                "verdict": "approved",
                "reference_match": "pass",
                "notes": "Reviewed all viewport screenshots and verified the approved design direction.",
            }
            self.assertEqual(q.verify_evidence(document, root=root, require_review=True)["status"], "evidence-validated")
            document["review"]["reviewed_sha"] = "b" * 40
            with self.assertRaisesRegex(q.QualityError, "not bound"):
                q.verify_evidence(document, root=root, require_review=True)

    def test_evidence_rejects_stale_source_sha(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            document = evidence_fixture(root)
            with self.assertRaisesRegex(q.QualityError, "stale"):
                q.verify_evidence(document, root=root, expected_head_sha="b" * 40, require_review=False)

    def test_evidence_rejects_tampered_artifact(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            document = evidence_fixture(root)
            path = root / "design/evidence/42/viewport-320.png"
            path.write_bytes(b"tampered")
            with self.assertRaisesRegex(q.QualityError, "checksum mismatch"):
                q.verify_evidence(document, root=root, require_review=False)

    def test_evidence_rejects_browser_overflow_and_font_failure(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            document = evidence_fixture(root)
            browser_path = root / "design/evidence/42/browser.json"
            browser = json.loads(browser_path.read_text())
            browser["checks"][0]["font_errors"] = 1
            browser_path.write_text(json.dumps(browser))
            document["artifacts"][0]["sha256"] = hashlib.sha256(browser_path.read_bytes()).hexdigest()
            with self.assertRaisesRegex(q.QualityError, "overflow, broken images or font errors"):
                q.verify_evidence(document, root=root, require_review=False)

    def test_evidence_rejects_animations_that_ignore_reduced_motion(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            document = evidence_fixture(root)
            browser_path = root / "design/evidence/42/browser.json"
            browser = json.loads(browser_path.read_text())
            browser["reduced_motion"]["animations"] = 1
            browser_path.write_text(json.dumps(browser))
            document["artifacts"][0]["sha256"] = hashlib.sha256(browser_path.read_bytes()).hexdigest()
            with self.assertRaisesRegex(q.QualityError, "animations remain active"):
                q.verify_evidence(document, root=root, require_review=False)

    def test_evidence_requires_axe_passes_at_every_viewport(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            document = evidence_fixture(root)
            axe_path = root / "design/evidence/42/accessibility.json"
            axe = json.loads(axe_path.read_text())
            axe["passes"] = [item for item in axe["passes"] if item["viewport"] != 1440]
            axe_path.write_text(json.dumps(axe))
            document["artifacts"][1]["sha256"] = hashlib.sha256(axe_path.read_bytes()).hexdigest()
            with self.assertRaisesRegex(q.QualityError, "every required viewport"):
                q.verify_evidence(document, root=root, require_review=False)

    def test_evidence_requires_all_viewports_and_real_reports(self):
        incomplete = {
            "version": 1, "head_sha": "a" * 40, "test_exit": 0,
            "task_id": "42", "source_url": "https://preview.example.test/",
            "viewports": list(q.DEFAULT_VIEWPORTS), "artifacts": [],
        }
        with self.assertRaisesRegex(q.QualityError, "browser, accessibility and all five viewport screenshots"):
            q.verify_evidence(incomplete)

    def test_serious_accessibility_violations_block(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            document = evidence_fixture(root)
            axe_path = root / "design/evidence/42/accessibility.json"
            axe = json.loads(axe_path.read_text())
            axe["violations"] = [{"impact": "serious", "id": "color-contrast"}]
            axe_path.write_text(json.dumps(axe))
            document["artifacts"][1]["sha256"] = hashlib.sha256(axe_path.read_bytes()).hexdigest()
            with self.assertRaisesRegex(q.QualityError, "serious or critical"):
                q.verify_evidence(document, root=root, require_review=False)


if __name__ == "__main__":
    unittest.main()
