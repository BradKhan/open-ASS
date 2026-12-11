#!/usr/bin/env python3
"""Portable design workflow, runtime doctor, capture and evidence commands."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import design_runtime
import product_quality
import skills


class DesignError(RuntimeError):
    pass


DESIGN_PROFILES = (
    "design-research", "design-build", "design-critique",
    "design-domain-review", "design-motion", "design-qa",
)


def read_json(path):
    path = Path(path)
    if not path.is_absolute():
        path = ROOT / path
    resolved = path.resolve()
    if not resolved.is_relative_to(ROOT.resolve()) or path.is_symlink() or not resolved.is_file():
        raise DesignError("file is missing, symlinked or outside the repository: " + str(path))
    return json.loads(resolved.read_text(encoding="utf-8"))


def checked_path(value):
    path = Path(value)
    if not path.is_absolute():
        path = ROOT / path
    if path.is_symlink():
        raise DesignError("refusing a symlinked design path")
    resolved = path.resolve()
    if not resolved.is_relative_to(ROOT.resolve()):
        raise DesignError("design path escapes the repository")
    return resolved


def git_head():
    result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=False)
    if result.returncode:
        raise DesignError("could not resolve current Git HEAD")
    return result.stdout.strip()


def check_contracts():
    try:
        import jsonschema
    except ImportError as exc:
        raise DesignError("install requirements-dev.txt to validate JSON schemas") from exc
    catalog = skills.load(ROOT)
    for kind in ("design-task", "design-evidence", "owners"):
        schema = read_json("contracts/" + kind + ".schema.json")
        fixture = read_json("examples/" + kind + ".json")
        jsonschema.Draft202012Validator.check_schema(schema)
        jsonschema.validate(fixture, schema, format_checker=jsonschema.FormatChecker())
        if kind == "owners":
            jsonschema.validate(
                read_json("config/owners.json"), schema,
                format_checker=jsonschema.FormatChecker()
            )
    references = read_json("integrations/design-references.json")
    if references.get("version") != 1 or not isinstance(references.get("references"), list):
        raise DesignError("invalid reference lock")
    if not set(DESIGN_PROFILES) <= set(catalog["profiles"]):
        raise DesignError("one or more responsibility-specific design profiles are missing")
    plan = product_quality.quality_plan("design")
    required_steps = {"research", "owner-approval", "browser-accessibility", "independent-acceptance"}
    if not required_steps <= {item["step"] for item in plan["stages"]}:
        raise DesignError("design workflow stages are incomplete")
    print(json.dumps({
        "status": "design-contracts-valid",
        "skills": len(catalog["skills"]),
        "profiles": list(DESIGN_PROFILES),
        "schemas": ["design-task", "design-evidence", "owners"],
    }, indent=2))
    return 0


def install_skills(args):
    profiles = args.profile or list(DESIGN_PROFILES)
    catalog = skills.load(ROOT)
    records = skills.selected(catalog, profiles=profiles)
    installed = skills.install(records, ROOT)
    print(json.dumps({"installed": installed, "status": "source bundles installed as non-executable data"}, indent=2))
    return 0


def task_digest(args):
    document = read_json(args.task)
    product_quality.validate_design_task(
        document, root=ROOT, expected_issue=args.issue, require_approved=False
    )
    digest = product_quality.design_task_digest(document)
    print(json.dumps({
        "task_sha256": digest,
        "owner_approval_comment": "APPROVE DESIGN TASK " + digest,
        "note": "Commit the draft task first. The owner approves this exact digest on its canonical GitHub issue."
    }, indent=2))
    return 0


def validate_task(args):
    document = read_json(args.task)
    result = product_quality.validate_design_task(
        document, root=ROOT, expected_issue=args.issue,
        require_approved=args.require_approved
    )
    print(json.dumps(result, indent=2))
    return 0


def validate_evidence(args):
    document = read_json(args.evidence)
    expected = args.expected_head_sha or document.get("head_sha")
    result = product_quality.verify_evidence(
        document, root=ROOT, expected_head_sha=expected,
        require_review=args.require_review
    )
    print(json.dumps(result, indent=2))
    return 0


def capture(args):
    task_id = args.task_id
    if not task_id or not all(ch.isalnum() or ch in "._-" for ch in task_id):
        raise DesignError("invalid task ID")
    task_path = checked_path(args.task or ("design/tasks/" + task_id + ".json"))
    task_doc = read_json(task_path)
    product_quality.validate_design_task(
        task_doc, root=ROOT, expected_issue=task_id, require_approved=True
    )
    head = git_head()
    if not args.url and not args.html:
        raise DesignError("capture requires --url for a preview or --html for a local page")
    if args.url and args.html:
        raise DesignError("choose either --url or --html")
    if args.html:
        html = checked_path(args.html)
        if html.is_symlink() or not html.is_file():
            raise DesignError("local HTML source is missing or symlinked")
        source_args = ["--html", str(html)]
    else:
        parsed = urllib.parse.urlparse(args.url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise DesignError("preview URL must be HTTP or HTTPS")
        source_args = ["--url", args.url]

    out = checked_path("design/evidence/" + task_id)
    manifest_path = checked_path("design/evidence/" + task_id + ".json")
    if (out.exists() or manifest_path.exists()) and not args.replace:
        raise DesignError("evidence already exists; use --replace to recapture")
    if args.replace:
        if out.is_symlink() or manifest_path.is_symlink():
            raise DesignError("refusing to replace symlinked evidence")
        if out.exists():
            shutil.rmtree(out)
        if manifest_path.exists():
            manifest_path.unlink()
    out.parent.mkdir(parents=True, exist_ok=True)

    lock = design_runtime.load_lock()
    python = design_runtime.venv_python(lock)
    axe = design_runtime.repo_path(lock["paths"]["axe"], "axe-core script")
    if not python.is_file() or not axe.is_file():
        raise DesignError("design runtime is incomplete; run openass design install-runtime")
    command = [
        str(python), str(ROOT / "scripts" / "browser_probe.py"),
        *source_args, "--axe-js", str(axe), "--out", str(out),
        "--head-sha", head, "--task-id", task_id,
    ]
    result = subprocess.run(command, cwd=ROOT, check=False)
    if result.returncode:
        raise DesignError("browser capture failed; inspect the reported browser diagnostics")
    generated = out / "manifest.json"
    if not generated.is_file():
        raise DesignError("browser capture did not produce its manifest")
    manifest_path.write_text(generated.read_text(encoding="utf-8"), encoding="utf-8")
    generated.unlink()
    document = read_json(manifest_path)
    verified = product_quality.verify_evidence(
        document, root=ROOT, expected_head_sha=head, require_review=False
    )
    print(json.dumps({
        "status": "captured-review-pending",
        "tested_sha": head,
        "manifest": manifest_path.relative_to(ROOT).as_posix(),
        "artifact_count": len(document["artifacts"]),
        "next": "Inspect all screenshots and reports, then record an independent review. Capture is not approval."
    }, indent=2))
    return 0


def taste(args):
    lock = design_runtime.load_lock()
    gate = design_runtime.repo_path(
        ".agents/skills/" + lock["taste"]["skill"] + "/" + lock["taste"]["entrypoint"],
        "Taste finish gate"
    )
    node = design_runtime.node_executable(lock)
    python = design_runtime.venv_python(lock)
    if not gate.is_file() or not python.is_file():
        raise DesignError("Taste bundle or runtime missing; install design skill profiles and design runtime")
    chrome, error = design_runtime.chromium_path(python)
    if not chrome or not chrome.is_file():
        raise DesignError("Playwright Chromium is missing; run openass design install-runtime")
    env = os.environ.copy()
    env["CHROME_PATH"] = str(chrome)
    command = [node, str(gate)]
    if args.arm:
        if not args.kind or not args.category or not args.primary:
            raise DesignError("Taste gate setup requires --kind, --category and --primary with --arm")
        command += ["--start", args.target, "--kind", args.kind,
                    "--category", args.category, "--primary", args.primary]
    else:
        command.append(args.target)
    return subprocess.call(command, cwd=ROOT, env=env)


def run_tool(args):
    lock = design_runtime.load_lock()
    names = {
        "impeccable": lock["paths"]["impeccable"],
        "uipro": lock["paths"]["uipro"],
        "playwright-cli": lock["paths"]["playwright_cli"],
        "playwright": lock["paths"]["playwright"],
    }
    executable = design_runtime.repo_path(names[args.name], args.name + " executable", allow_final_symlink=True)
    if not executable.is_file():
        raise DesignError(args.name + " CLI is missing; run openass design install-runtime")
    arguments = args.arguments[1:] if args.arguments and args.arguments[0] == "--" else args.arguments
    return subprocess.call([str(executable), *arguments], cwd=ROOT)


def references(args):
    reference_lock = read_json("integrations/design-references.json")
    cache = ROOT / ".openass" / "references"
    if not cache.resolve().is_relative_to(ROOT.resolve()) or cache.is_symlink():
        raise DesignError("reference cache escapes the repository or is symlinked")
    if args.action == "fetch":
        fetched = []
        for reference in reference_lock["references"]:
            for item in reference["files"]:
                url = (
                    "https://raw.githubusercontent.com/" + reference["source"] + "/" +
                    reference["commit"] + "/" + urllib.parse.quote(item["path"], safe="/")
                )
                request = urllib.request.Request(url, headers={"User-Agent": "open-ass-pinned-design-reference/1"})
                with urllib.request.urlopen(request, timeout=30) as response:
                    if urllib.parse.urlparse(response.geturl()).hostname != "raw.githubusercontent.com":
                        raise DesignError("pinned reference redirected to an unapproved host")
                    payload = response.read(4_000_001)
                if len(payload) > 4_000_000 or skills.blob_sha(payload) != item["git_blob"]:
                    raise DesignError("pinned reference failed Git blob verification: " + item["path"])
                destination = checked_path((cache / reference["id"] / item["path"]).relative_to(ROOT))
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(payload)
                fetched.append(destination.relative_to(ROOT).as_posix())
        print(json.dumps({
            "status": "verified-reference-cache",
            "files": fetched,
            "distribution": "local cache only; upstream text is not redistributed"
        }, indent=2))
        return 0
    missing = []
    for reference in reference_lock["references"]:
        for item in reference["files"]:
            path = checked_path((cache / reference["id"] / item["path"]).relative_to(ROOT))
            if not path.is_file() or skills.blob_sha(path.read_bytes()) != item["git_blob"]:
                missing.append(item["path"])
    print(json.dumps({"status": "ready" if not missing else "missing", "missing": missing}, indent=2))
    return 0 if not missing else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="validate design schemas, profile registry and workflow plan")
    sub.add_parser("doctor", help="report installed skills and runtime dependencies")
    sub.add_parser("install-runtime", help="explicitly install pinned runtime dependencies")
    install_parser = sub.add_parser("install-skills", help="install complete pinned skill bundles as inert data")
    install_parser.add_argument("--profile", action="append", default=[])
    plan_parser = sub.add_parser("plan", help="show stage-specific design workflow")
    plan_parser.add_argument("--profile", choices=("web", "design"), default="design")
    digest_parser = sub.add_parser("task-digest", help="compute the immutable design task digest for owner approval")
    digest_parser.add_argument("--task", required=True)
    digest_parser.add_argument("--issue")
    task_parser = sub.add_parser("validate-task", help="validate task authority and source hashes")
    task_parser.add_argument("--task", required=True)
    task_parser.add_argument("--issue")
    task_parser.add_argument("--require-approved", action="store_true")
    evidence_parser = sub.add_parser("validate-evidence", help="validate browser, screenshot, axe and review evidence")
    evidence_parser.add_argument("--evidence", required=True)
    evidence_parser.add_argument("--expected-head-sha")
    evidence_parser.add_argument("--require-review", action="store_true")
    capture_parser = sub.add_parser("capture", help="capture exact-HEAD browser and accessibility evidence")
    capture_parser.add_argument("--task-id", required=True)
    capture_parser.add_argument("--task")
    capture_parser.add_argument("--url")
    capture_parser.add_argument("--html")
    capture_parser.add_argument("--replace", action="store_true")
    taste_parser = sub.add_parser("taste", help="run the pinned Taste finish gate")
    taste_parser.add_argument("--target", required=True)
    taste_parser.add_argument("--arm", action="store_true")
    taste_parser.add_argument("--kind", choices=("tech", "software", "gaming", "product", "place", "service"))
    taste_parser.add_argument("--category")
    taste_parser.add_argument("--primary")
    tool_parser = sub.add_parser("tool", help="run a pinned design CLI")
    tool_parser.add_argument("name", choices=("impeccable", "uipro", "playwright-cli", "playwright"))
    tool_parser.add_argument("arguments", nargs=argparse.REMAINDER)
    reference_parser = sub.add_parser("references", help="fetch or verify reference-only upstream documents")
    reference_parser.add_argument("action", choices=("fetch", "check"))
    args = parser.parse_args(argv)
    try:
        if args.command == "check":
            return check_contracts()
        if args.command == "doctor":
            return design_runtime.doctor()
        if args.command == "install-runtime":
            return design_runtime.install_runtime()
        if args.command == "install-skills":
            return install_skills(args)
        if args.command == "plan":
            print(json.dumps(product_quality.quality_plan(args.profile), indent=2))
            return 0
        if args.command == "task-digest":
            return task_digest(args)
        if args.command == "validate-task":
            return validate_task(args)
        if args.command == "validate-evidence":
            return validate_evidence(args)
        if args.command == "capture":
            return capture(args)
        if args.command == "taste":
            return taste(args)
        if args.command == "tool":
            return run_tool(args)
        if args.command == "references":
            return references(args)
    except (DesignError, product_quality.QualityError, skills.SkillError,
            design_runtime.RuntimeErrorDetail, OSError, ValueError) as exc:
        print("design: " + str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
