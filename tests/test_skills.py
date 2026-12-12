"""Hermetic security and behavior tests for the pinned Agent Skills installer."""
import base64
import copy
import hashlib
import json
import os
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from scripts import skills


def fixture():
    text = b"---\nname: sample-skill\ndescription: A fixture\n---\n\n# Sample\n\nOnly instructions.\n"
    reference = b"# Reference\n\nNever execute fetched code.\n"
    blocked = b"#!/bin/sh\nexit 0\n"
    image = b"\x89PNG\r\n\x1a\n\x00fixture"
    blobs = {
        "skills/sample-skill/SKILL.md": text,
        "skills/sample-skill/LICENSE": b"MIT License; keep the notice with the skill.",
        "skills/sample-skill/reference/guide.md": reference,
        "skills/sample-skill/scripts/run.sh": blocked,
        "skills/sample-skill/scripts/run.mjs": b"throw new Error('installer must never execute this file');\n",
        "skills/sample-skill/scripts/data/huge-index.json": b"{}" * 500_000,
        "skills/sample-skill/scripts/data/bad.json": b"\xff\xfe",
        "skills/sample-skill/assets/sample.png": image,
    }
    entries = [
        {"path": path, "type": "blob", "mode": "100644",
         "size": len(content), "sha": skills.blob_sha(content)}
        for path, content in blobs.items()
    ]
    for entry in entries:
        if entry["path"].endswith(("/scripts/run.sh", "/scripts/run.mjs")):
            entry["mode"] = "100755"
    commit = "a" * 40
    catalog = {"version": 1, "profiles": {"core": ["sample-skill"]},
               "skills": [{"id": "sample-skill", "source": "example/skills",
                           "revision": commit, "directory": "skills/sample-skill",
                           "license": "MIT", "description": "Test skill"}]}
    def fetch(url, limit):
        if "/git/trees/" in url:
            return json.dumps({"tree": entries, "truncated": False}).encode()
        for path, value in blobs.items():
            if url.endswith("/" + path):
                assert len(value) <= limit
                return value
        raise AssertionError("Unexpected fetch: " + url)
    return catalog, fetch, blobs


class SkillCatalogTests(unittest.TestCase):
    def test_github_token_is_sent_only_to_api_host(self):
        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self, limit):
                return b"{}"

        class Opener:
            def __init__(self):
                self.requests = []
            def open(self, request, timeout):
                self.requests.append(request)
                return Response()

        opener = Opener()
        with patch.dict(os.environ, {"GITHUB_TOKEN": "test-read-only-token"}):
            with patch.object(skills.urllib.request, "build_opener", return_value=opener):
                skills.fetch_bytes("https://api.github.com/repos/example/skills/git/trees/" + "a" * 40, 1024)
                skills.fetch_bytes("https://raw.githubusercontent.com/example/skills/" + "a" * 40 + "/SKILL.md", 1024)
        self.assertEqual(opener.requests[0].get_header("Authorization"), "Bearer test-read-only-token")
        self.assertIsNone(opener.requests[1].get_header("Authorization"))

    def test_real_catalog(self):
        catalog = skills.load()
        self.assertGreaterEqual(len(catalog["skills"]), 30)
        self.assertTrue({"core", "web", "security", "writing", "authoring",
                         "design-research", "design-build", "design-critique",
                         "design-domain-review", "design-motion", "design-qa"} <= set(catalog["profiles"]))
        self.assertTrue({
            "impeccable", "design-taste-frontend", "web-design-guidelines",
            "vercel-react-best-practices", "humanizer", "skill-creator",
            "refero-design", "ui-ux-pro-max", "frontend-design", "playwright-cli",
            "emil-design-eng", "choreograph", "animation-performance",
            "review-animations", "animation-vocabulary", "better-interface",
            "better-accessibility", "better-layout", "better-writing",
            "better-typography", "better-colors", "better-ui", "better-motion",
            "viewport-audit"
        } <= {x["id"] for x in catalog["skills"]})
        taste = next(x for x in catalog["skills"] if x["id"] == "design-taste-frontend")
        self.assertEqual(taste["bundle"]["sources"][0]["directory"], "skills/taste-skill")
        self.assertEqual(taste["bundle"]["sources"][0]["include"], ["SKILL.md", "**"])
        self.assertEqual(taste["bundle"]["sources"][1]["include"], ["LICENSE"])
        self.assertEqual(skills.MAX_FILES, 2200)
        self.assertIn(".webp", skills.ALLOWED_EXT)
        vercel_guidelines = next(x for x in catalog["skills"] if x["id"] == "web-design-guidelines")
        self.assertEqual(vercel_guidelines["source"], "vercel-labs/agent-skills")
        self.assertEqual(vercel_guidelines["revision"], "18e8440f8e9eebe072fe1617bf19af957e942a97")
        self.assertIn("references/**", vercel_guidelines["bundle"]["sources"][0]["include"])
        react = next(x for x in catalog["skills"] if x["id"] == "vercel-react-best-practices")
        self.assertEqual(react["revision"], vercel_guidelines["revision"])
        self.assertIn("REFERENCE.md", react["bundle"]["sources"][0]["include"])

    def test_design_profiles_route_by_responsibility(self):
        catalog = skills.load()
        self.assertEqual(set(catalog["profiles"]["design-research"]), {"refero-design", "ui-ux-pro-max"})
        self.assertIn("design-taste-frontend", catalog["profiles"]["design-build"])
        self.assertIn("vercel-react-best-practices", catalog["profiles"]["design-build"])
        self.assertIn("impeccable", catalog["profiles"]["design-critique"])
        self.assertIn("better-accessibility", catalog["profiles"]["design-domain-review"])
        self.assertIn("playwright-cli", catalog["profiles"]["design-qa"])

    def test_selection_deduplicates_across_profiles_and_explicit_skills(self):
        catalog = skills.load()
        records = skills.selected(catalog, ["web", "core"], ["impeccable"])
        self.assertEqual(len(records), len({r["id"] for r in records}))

    def test_no_selection_or_unknown_profile(self):
        catalog = skills.load()
        with self.assertRaises(skills.SkillError):
            skills.selected(catalog)
        with self.assertRaisesRegex(skills.SkillError, "unknown profile"):
            skills.selected(catalog, ["everything"])

    def test_reject_duplicate_ids_and_invalid_pin(self):
        catalog, _, _ = fixture()
        bad = copy.deepcopy(catalog)
        bad["skills"][0]["revision"] = "main"
        with self.assertRaises(skills.SkillError):
            skills.validate(bad)
        bad = copy.deepcopy(catalog)
        bad["skills"].append(copy.deepcopy(bad["skills"][0]))
        with self.assertRaises(skills.SkillError):
            skills.validate(bad)

    def test_reject_unsafe_paths(self):
        for name in ("../x", "x/../y", "/etc/passwd", "x//y", "x\\y", "./x"):
            with self.subTest(name=name), self.assertRaises(skills.SkillError):
                skills.check_path(name)

    def test_reject_unclosed_frontmatter(self):
        with self.assertRaisesRegex(skills.SkillError, "unclosed"):
            skills.inspect_skill(b"---\nname: sample-skill\ndescription: valid\n", "sample-skill")

    def test_reject_missing_description(self):
        with self.assertRaisesRegex(skills.SkillError, "description"):
            skills.inspect_skill(b"---\nname: sample-skill\n---\nHi\n", "sample-skill")

    def test_reject_empty_body(self):
        with self.assertRaisesRegex(skills.SkillError, "empty skill"):
            skills.inspect_skill(b"---\nname: sample-skill\ndescription: valid\n---\n", "sample-skill")

    def test_reject_overlong_description(self):
        payload = ("---\nname: sample-skill\ndescription: " + "a"*1025 + "\n---\n# Instructions").encode()
        with self.assertRaisesRegex(skills.SkillError, "description length"):
            skills.inspect_skill(payload, "sample-skill")

    def test_multiline_frontmatter_description(self):
        skill = b"---\nname: sample-skill\ndescription: |\n  Writes a good\n  explanation.\n---\n# Do the thing"
        self.assertTrue(skills.inspect_skill(skill, "sample-skill"))

    def test_reject_mismatched_frontmatter(self):
        with self.assertRaises(skills.SkillError):
            skills.inspect_skill(b"---\nname: different\n---\n", "sample-skill")


class SkillInstallerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.catalog, self.fetch, self.blobs = fixture()
        (self.root / "integrations").mkdir()
        (self.root / "integrations" / "skills.lock.json").write_text(json.dumps(self.catalog))

    def tearDown(self):
        self.temp.cleanup()

    def write_catalog(self):
        path = self.root / "integrations" / "skills.lock.json"
        path.write_text(json.dumps(self.catalog))

    def test_installer_uses_pins_and_never_fetches_executable(self):
        self.write_catalog()
        result = skills.install(self.catalog["skills"], self.root, self.fetch)
        self.assertEqual(result, ["sample-skill"])
        root = self.root / ".agents/skills/sample-skill"
        self.assertTrue((root / "SKILL.md").exists())
        self.assertIn("MIT License", (root / "LICENSE").read_text())
        self.assertTrue((root / "reference/guide.md").exists())
        self.assertFalse((root / "scripts/run.sh").exists())
        self.assertFalse((root / "scripts/data/huge-index.json").exists())
        self.assertEqual(skills.audit(self.root), ["sample-skill"])
        stamp = json.loads((root / ".open-ass-source.json").read_text())
        self.assertEqual(stamp["revision"], "a" * 40)

    def test_audit_rejects_symlinked_project_root(self):
        alias = self.root.parent / (self.root.name + "-alias")
        try:
            alias.symlink_to(self.root, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("directory symlinks are unavailable")
        try:
            with self.assertRaisesRegex(skills.SkillError, "symlink"):
                skills.audit(alias, catalog_root=self.root)
        finally:
            alias.unlink(missing_ok=True)

    def test_installs_into_separate_project_using_framework_catalog(self):
        self.write_catalog()
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp)
            result = skills.install(
                self.catalog["skills"], target, self.fetch, catalog_root=self.root
            )
            self.assertEqual(result, ["sample-skill"])
            self.assertEqual(
                skills.audit(target, catalog_root=self.root), ["sample-skill"]
            )
            self.assertFalse((target / "integrations").exists())
            self.assertTrue((target / ".agents/skills/sample-skill/SKILL.md").is_file())

    def test_complete_bundle_installs_runtime_sources_as_inert_data(self):
        self.catalog["skills"][0]["bundle"] = {"sources": [
            {"directory": "skills/sample-skill",
             "include": ["SKILL.md", "LICENSE", "reference/**", "scripts/*.mjs", "scripts/*.sh",
                         "scripts/data/huge-index.json", "assets/*.png"],
             "destination": "."}
        ]}
        self.assertTrue(skills.validate(self.catalog))
        self.write_catalog()
        result = skills.install(self.catalog["skills"], self.root, self.fetch)
        self.assertEqual(result, ["sample-skill"])
        folder = self.root / ".agents/skills/sample-skill"
        self.assertTrue((folder / "reference/guide.md").is_file())
        self.assertTrue((folder / "scripts/run.mjs").is_file())
        self.assertTrue((folder / "scripts/run.sh").is_file())
        self.assertTrue((folder / "scripts/data/huge-index.json").is_file())
        self.assertEqual((folder / "assets/sample.png").read_bytes(), self.blobs["skills/sample-skill/assets/sample.png"])
        self.assertEqual((folder / "assets/sample.png").stat().st_mode & 0o111, 0)
        self.assertFalse((folder / "scripts/data/bad.json").exists())
        self.assertEqual((folder / "scripts/run.mjs").read_bytes(), self.blobs["skills/sample-skill/scripts/run.mjs"])
        self.assertEqual((folder / "scripts/run.mjs").stat().st_mode & 0o111, 0)
        self.assertEqual((folder / "scripts/run.sh").stat().st_mode & 0o111, 0)
        self.assertEqual(skills.audit(self.root), ["sample-skill"])
        stamp = json.loads((folder / ".open-ass-source.json").read_text())
        self.assertEqual(stamp["source_files"]["scripts/run.mjs"], "skills/sample-skill/scripts/run.mjs")
        self.assertEqual(stamp["git_blobs"]["scripts/run.mjs"], skills.blob_sha(self.blobs["skills/sample-skill/scripts/run.mjs"]))
        self.assertEqual(stamp["source_modes"]["scripts/run.mjs"], "100755")

    def test_bundle_audit_rejects_source_map_drift(self):
        self.catalog["skills"][0]["bundle"] = {"sources": [
            {"directory": "skills/sample-skill",
             "include": ["SKILL.md", "LICENSE", "reference/**"], "destination": "."}
        ]}
        self.write_catalog()
        skills.install(self.catalog["skills"], self.root, self.fetch)
        folder = self.root / ".agents/skills/sample-skill"
        stamp_path = folder / ".open-ass-source.json"
        stamp = json.loads(stamp_path.read_text())
        stamp["source_files"]["SKILL.md"] = "skills/sample-skill/reference/guide.md"
        stamp_path.write_text(json.dumps(stamp))
        with self.assertRaisesRegex(skills.SkillError, "source map drift"):
            skills.audit(self.root)

    def test_bundle_rejects_file_count_over_limit(self):
        record = copy.deepcopy(self.catalog["skills"][0])
        record["bundle"] = {"sources": [{
            "directory": "skills/sample-skill",
            "include": ["**"],
            "destination": ".",
        }]}
        entries = [{
            "path": "skills/sample-skill/SKILL.md", "type": "blob", "mode": "100644",
            "size": len(self.blobs["skills/sample-skill/SKILL.md"]),
            "sha": skills.blob_sha(self.blobs["skills/sample-skill/SKILL.md"]),
        }]
        for index in range(skills.MAX_FILES):
            entries.append({
                "path": f"skills/sample-skill/file-{index}.md",
                "type": "blob", "mode": "100644", "size": 1, "sha": "a" * 40,
            })
        fetch = lambda url, limit: json.dumps({"tree": entries, "truncated": False}).encode()
        with self.assertRaisesRegex(skills.SkillError, "exceeds size limits"):
            skills.remote_files(record, fetch, {})

    def test_bundle_rejects_total_size_over_limit(self):
        record = copy.deepcopy(self.catalog["skills"][0])
        record["bundle"] = {"sources": [{
            "directory": "skills/sample-skill",
            "include": ["**"],
            "destination": ".",
        }]}
        entries = [{
            "path": "skills/sample-skill/SKILL.md", "type": "blob", "mode": "100644",
            "size": len(self.blobs["skills/sample-skill/SKILL.md"]),
            "sha": skills.blob_sha(self.blobs["skills/sample-skill/SKILL.md"]),
        }]
        for index in range(7):
            entries.append({
                "path": f"skills/sample-skill/large-{index}.md",
                "type": "blob", "mode": "100644",
                "size": skills.MAX_FILE, "sha": "a" * 40,
            })
        fetch = lambda url, limit: json.dumps({"tree": entries, "truncated": False}).encode()
        with self.assertRaisesRegex(skills.SkillError, "exceeds size limits"):
            skills.remote_files(record, fetch, {})

    def test_bundle_include_rejects_path_traversal(self):
        self.catalog["skills"][0]["bundle"] = {"sources": [
            {"directory": "skills/sample-skill", "include": ["SKILL.md", "../**"], "destination": "."}
        ]}
        with self.assertRaisesRegex(skills.SkillError, "unsafe bundle"):
            skills.validate(self.catalog)

    def test_bundle_rejects_binary_payload_even_with_text_extension(self):
        self.catalog["skills"][0]["bundle"] = {"sources": [
            {"directory": "skills/sample-skill",
             "include": ["SKILL.md", "scripts/data/bad.json"], "destination": "."}
        ]}
        with self.assertRaisesRegex(skills.SkillError, "not UTF-8 text"):
            self.write_catalog()
            skills.install(self.catalog["skills"], self.root, self.fetch)
        self.assertFalse((self.root / ".agents/skills/sample-skill").exists())

    def test_bundle_rejects_destination_collision(self):
        self.catalog["skills"][0]["bundle"] = {"sources": [
            {"directory": "skills/sample-skill", "include": ["SKILL.md"], "destination": "."},
            {"directory": "skills/sample-skill", "include": ["SKILL.md"], "destination": "."}
        ]}
        with self.assertRaisesRegex(skills.SkillError, "destination collision"):
            self.write_catalog()
            skills.install(self.catalog["skills"], self.root, self.fetch)

    def test_bundle_audit_detects_changed_include_scope(self):
        self.catalog["skills"][0]["bundle"] = {"sources": [
            {"directory": "skills/sample-skill", "include": ["SKILL.md", "scripts/*.mjs"], "destination": "."}
        ]}
        self.write_catalog()
        skills.install(self.catalog["skills"], self.root, self.fetch)
        changed = copy.deepcopy(self.catalog)
        changed["skills"][0]["bundle"]["sources"][0]["include"].append("reference/**")
        (self.root / "integrations/skills.lock.json").write_text(json.dumps(changed))
        with self.assertRaisesRegex(skills.SkillError, "bundle scope"):
            skills.audit(self.root)

    def test_bundle_audit_rejects_executable_local_mode(self):
        self.catalog["skills"][0]["bundle"] = {"sources": [
            {"directory": "skills/sample-skill", "include": ["SKILL.md", "scripts/*.mjs"], "destination": "."}
        ]}
        self.write_catalog()
        skills.install(self.catalog["skills"], self.root, self.fetch)
        path = self.root / ".agents/skills/sample-skill/scripts/run.mjs"
        path.chmod(0o755)
        with self.assertRaisesRegex(skills.SkillError, "must not be executable"):
            skills.audit(self.root)

    def test_modified_content_rejected(self):
        self.write_catalog()
        skills.install(self.catalog["skills"], self.root, self.fetch)
        path = self.root / ".agents/skills/sample-skill/SKILL.md"
        path.write_text(path.read_text() + "unexpected")
        with self.assertRaisesRegex(skills.SkillError, "modified"):
            skills.audit(self.root)

    def test_untracked_payload_rejected(self):
        self.write_catalog()
        skills.install(self.catalog["skills"], self.root, self.fetch)
        (self.root / ".agents/skills/sample-skill/evil.sh").write_text("#!/bin/sh\n")
        with self.assertRaisesRegex(skills.SkillError, "untracked"):
            skills.audit(self.root)

    def test_catalog_version_change_rejected(self):
        self.write_catalog()
        skills.install(self.catalog["skills"], self.root, self.fetch)
        updated = copy.deepcopy(self.catalog)
        updated["skills"][0]["revision"] = "b" * 40
        (self.root / "integrations/skills.lock.json").write_text(json.dumps(updated))
        with self.assertRaisesRegex(skills.SkillError, "pinned catalog"):
            skills.audit(self.root)

    def test_raw_404_uses_github_raw_mirror(self):
        payload = b"MIT License\n"
        expected = skills.blob_sha(payload)
        record = {"source": "example/skills", "revision": "a" * 40}
        seen = []
        def mocked(url, limit):
            seen.append(url)
            if "raw.githubusercontent.com" in url:
                raise skills.SkillError("HTTP 404 fetching pinned source: " + url)
            if "github.com/example/skills/raw/" in url:
                return payload
            raise AssertionError("Unexpected fetch: " + url)
        result = skills.fetch_pinned_blob(record, "LICENSE", expected, 1024, mocked)
        self.assertEqual(result, payload)
        self.assertEqual(len(seen), 2)
        self.assertIn("/raw/" + record["revision"] + "/LICENSE", seen[1])

    def test_pinned_blob_falls_back_to_github_git_blob_api_after_both_raw_hosts_miss(self):
        payload = b"MIT License\n"
        expected = skills.blob_sha(payload)
        record = {"source": "example/skills", "revision": "a" * 40}
        seen = []
        def mocked(url, limit):
            seen.append(url)
            if "raw.githubusercontent.com" in url or "github.com/example/skills/raw/" in url:
                raise skills.SkillError("HTTP 404 fetching pinned source: " + url)
            return json.dumps({
                "sha": expected,
                "encoding": "base64",
                "content": base64.b64encode(payload).decode("ascii"),
            }).encode()
        result = skills.fetch_pinned_blob(record, "LICENSE", expected, 1024, mocked)
        self.assertEqual(result, payload)
        self.assertEqual(len(seen), 3)
        self.assertIn("/git/blobs/" + expected, seen[2])

    def test_pinned_blob_fallback_rejects_mismatched_git_object(self):
        payload = b"MIT License\n"
        expected = skills.blob_sha(payload)
        record = {"source": "example/skills", "revision": "a" * 40}
        def mocked(url, limit):
            if "raw.githubusercontent.com" in url or "github.com/example/skills/raw/" in url:
                raise skills.SkillError("HTTP 404 fetching pinned source: " + url)
            return json.dumps({
                "sha": "b" * 40,
                "encoding": "base64",
                "content": base64.b64encode(payload).decode("ascii"),
            }).encode()
        with self.assertRaisesRegex(skills.SkillError, "unexpected provenance"):
            skills.fetch_pinned_blob(record, "LICENSE", expected, 1024, mocked)

    def test_partial_or_tampered_download_fails_without_install(self):
        def tampered(url, limit):
            if "/git/trees/" in url:
                return self.fetch(url, limit)
            return b"tampered!"
        with self.assertRaisesRegex(skills.SkillError, "blob verification"):
            self.write_catalog()
            skills.install(self.catalog["skills"], self.root, tampered)
        self.assertFalse((self.root / ".agents/skills/sample-skill").exists())

    def test_exact_unmanaged_skill_is_adopted_after_source_verification(self):
        folder = self.root / ".agents/skills/sample-skill"
        (folder / "reference").mkdir(parents=True)
        for relative in ("SKILL.md", "LICENSE", "reference/guide.md"):
            (folder / relative).write_bytes(self.blobs["skills/sample-skill/" + relative])
        self.write_catalog()
        result = skills.install(self.catalog["skills"], self.root, self.fetch)
        self.assertEqual(result, ["sample-skill"])
        self.assertEqual(skills.audit(self.root), ["sample-skill"])
        self.assertTrue((folder / ".open-ass-source.json").is_file())
        self.assertEqual((folder / "SKILL.md").read_bytes(), self.blobs["skills/sample-skill/SKILL.md"])

    def test_existing_unmanaged_skill_is_preserved(self):
        root = self.root / ".agents/skills/sample-skill"
        root.mkdir(parents=True)
        (root / "SKILL.md").write_text("my work")
        with self.assertRaisesRegex(skills.SkillError, "unmanaged"):
            self.write_catalog()
            skills.install(self.catalog["skills"], self.root, self.fetch)
        self.assertEqual((root / "SKILL.md").read_text(), "my work")

    def test_refuses_symlinked_install_destination(self):
        with tempfile.TemporaryDirectory() as dest:
            base = self.root / ".agents"
            base.mkdir()
            (base / "skills").symlink_to(Path(dest), target_is_directory=True)
            with self.assertRaisesRegex(skills.SkillError, "escapes repository or is a symlink"):
                self.write_catalog()
                skills.install(self.catalog["skills"], self.root, self.fetch)
            self.assertFalse((Path(dest) / "sample-skill").exists())

    def test_never_overwrites_installed_skill(self):
        self.write_catalog()
        skills.install(self.catalog["skills"], self.root, self.fetch)
        with self.assertRaisesRegex(skills.SkillError, "already installed"):
            self.write_catalog()
            skills.install(self.catalog["skills"], self.root, self.fetch)

    def test_symlink_upstream_is_excluded(self):
        entries = [
            {"path": "skills/sample-skill/SKILL.md", "type": "blob", "mode": "120000",
             "size": 10, "sha": "0"*40},
        ]
        def mocked(url, limit):
            return json.dumps({"tree": entries, "truncated": False}).encode()
        with self.assertRaisesRegex(skills.SkillError, "symlink, submodule or unsupported mode"):
            self.write_catalog()
            skills.install(self.catalog["skills"], self.root, mocked)

    def test_reject_truncated_remote_tree(self):
        def mocked(url, limit):
            return json.dumps({"tree": [], "truncated": True}).encode()
        with self.assertRaisesRegex(skills.SkillError, "truncated"):
            self.write_catalog()
            skills.install(self.catalog["skills"], self.root, mocked)


if __name__ == "__main__":
    unittest.main()
