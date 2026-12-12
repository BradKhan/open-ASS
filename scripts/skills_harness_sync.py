#!/usr/bin/env python3
"""Mirror pinned OpenASS skills into Claude Code and Hermes using Vercel's upstream installer."""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

try:
    from scripts import skills
except ModuleNotFoundError:
    import skills

ROOT = Path(__file__).resolve().parents[1]
CLI_VERSION = "1.10.1"
TARGETS = ((".claude/skills", "claude-code"), (".hermes/skills", "hermes-agent"))
REPOSITORY = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


class SkillSyncError(skills.SkillError):
    pass


def pinned_source(record):
    source = record.get("source")
    revision = record.get("revision")
    directory = record.get("directory")
    if not isinstance(source, str) or not REPOSITORY.fullmatch(source):
        raise SkillSyncError("harness mirror requires a pinned GitHub owner/repository source")
    if not isinstance(revision, str) or not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise SkillSyncError("harness mirror requires a full pinned commit SHA")
    if not isinstance(directory, str) or not directory or directory.startswith("/") or ".." in Path(directory).parts:
        raise SkillSyncError("invalid pinned skill directory")
    return "https://github.com/" + source + "/tree/" + revision + "/" + quote(directory, safe="/")


def sync(records, root=ROOT, runner=subprocess.run):
    """Install verified .agents skills into Claude and Hermes project skill directories.

    Vercel's skills CLI owns target-specific paths and its skills-lock.json records
    source commits and computed hashes. OpenASS remains the authoritative catalog.
    """
    records = list(records)
    if not records:
        raise SkillSyncError("select at least one pinned skill to mirror")
    installed = set(skills.audit(root))
    missing = [record["id"] for record in records if record["id"] not in installed]
    if missing:
        raise SkillSyncError("install and audit canonical .agents skills first: " + ", ".join(missing))

    results = []
    for record in records:
        skill_id = record["id"]
        source_url = pinned_source(record)
        command = [
            "npx", "--yes", "skills@" + CLI_VERSION, "add", source_url,
            "--agent", "claude-code", "--agent", "hermes-agent",
            "--copy", "--yes", "--no-gitignore"
        ]
        completed = runner(
            command, cwd=root, text=True, capture_output=True,
            timeout=600, check=False
        )
        if completed.returncode:
            detail = (completed.stderr or completed.stdout or "no installer output")[-2000:]
            raise SkillSyncError("Vercel skills installer failed for " + skill_id + ": " + detail)

        canonical = root / ".agents" / "skills" / skill_id / "SKILL.md"
        if canonical.is_symlink() or not canonical.is_file():
            raise SkillSyncError("canonical audited skill entrypoint missing: " + skill_id)
        expected = canonical.read_bytes()
        mirrored = {}
        for relative, agent in TARGETS:
            target = root / relative / skill_id / "SKILL.md"
            if target.is_symlink() or not target.is_file():
                raise SkillSyncError(agent + " skill entrypoint was not installed: " + skill_id)
            if target.read_bytes() != expected:
                raise SkillSyncError(agent + " skill content differs from pinned OpenASS source: " + skill_id)
            mirrored[agent] = target.relative_to(root).as_posix()

        lock_path = root / "skills-lock.json"
        if not lock_path.is_file():
            raise SkillSyncError("Vercel skills-lock.json was not created")
        try:
            lock = json.loads(lock_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise SkillSyncError("invalid Vercel skills lock file") from exc
        serialized = json.dumps(lock, sort_keys=True)
        if record["revision"] not in serialized or skill_id not in serialized:
            raise SkillSyncError("Vercel lock does not attest the pinned source for " + skill_id)
        results.append({"id": skill_id, "source": source_url, "targets": mirrored})
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", action="append", default=[])
    parser.add_argument("--skill", action="append", default=[])
    args = parser.parse_args()
    try:
        if not args.profile and not args.skill:
            raise SkillSyncError("provide --profile or --skill")
        catalog = skills.load()
        records = skills.selected(catalog, args.profile, args.skill)
        for item in sync(records):
            print(item["id"] + ": " + ", ".join(item["targets"].values()))
    except (SkillSyncError, OSError, ValueError, KeyError) as exc:
        print("skills-harness-sync: " + str(exc), file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
