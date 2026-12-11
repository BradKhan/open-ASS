#!/usr/bin/env python3
"""Portable design workflow, runtime doctor, capture and evidence commands."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import venv
from pathlib import Path

try:
    from scripts import browser_probe, product_quality, skills, context
except ModuleNotFoundError:
    import browser_probe, product_quality, skills, context

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "integrations/design-runtime.lock.json"
DESIGN_SKILLS = (
    "refero-design", "ui-ux-pro-max", "frontend-design", "design-taste-frontend",
    "impeccable", "better-interface", "interface-review", "emil-design-eng",
    "choreograph", "animation-performance", "review-animations", "animation-vocabulary",
    "web-design-guidelines", "playwright-cli", "better-accessibility", "better-layout",
    "better-typography", "better-colors", "better-ui", "better-writing", "better-motion"
)


class DesignError(ValueError):
    pass


def runtime_lock():
    try:
        data = json.loads(LOCK.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise DesignError("design runtime lock is missing or invalid") from exc
    if data.get("version") != 1:
        raise DesignError("unsupported design runtime lock version")
    return data


def run(argv, cwd=ROOT, env=None, capture=False):
    return subprocess.run(argv, cwd=cwd, env=env, text=True,
                          stdout=subprocess.PIPE if capture else None,
                          stderr=subprocess.PIPE if capture else None,
                          check=False, timeout=1800)


def venv_python(lock=None):
    lock = lock or runtime_lock()
    path = ROOT / lock["python"]["venv"]
    return path / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def chromium_executable(lock=None):
    py = venv_python(lock)
    if not py.is_file():
        return None
    result = run([str(py), "-c",
                  "from playwright.sync_api import sync_playwright; p=sync_playwright().start(); print(p.chromium.executable_path); p.stop()"],
                 capture=True)
    if result.returncode:
        return None
    value = result.stdout.strip().splitlines()
    if not value:
        return None
    candidate = Path(value[-1])
    return candidate if candidate.is_file() else None


def runtime_report():
    lock = runtime_lock()
    checks = []

    def add(name, ready, detail):
        checks.append({"name": name, "ready": bool(ready), "detail": str(detail)})

    node = shutil.which("node")
    npm = shutil.which("npm")
    node_version = run([node, "--version"], capture=True).stdout.strip() if node else "not installed"
    npm_version = run([npm, "--version"], capture=True).stdout.strip() if npm else "not installed"
    expected_node = "v" + lock["node"]["version"]
    expected_npm = lock["node"]["npm"]
    add("Node.js", node_version == expected_node, node_version + " (required " + expected_node + ")")
    add("npm", npm_version == expected_npm, npm_version + " (required " + expected_npm + ")")

    installed = set()
    audit_error = ""
    try:
        installed = set(skills.audit(ROOT))
    except (skills.SkillError, OSError, ValueError) as exc:
        audit_error = str(exc)
    add("Pinned skill provenance", not audit_error, audit_error or str(len(installed)) + " managed bundle(s) audited")
    for skill_id in DESIGN_SKILLS:
        add("Skill: " + skill_id, skill_id in installed,
            "installed and audited" if skill_id in installed else "install the design skill profiles")

    runtime = ROOT / lock["paths"]["runtime"]
    node_modules = runtime / "node_modules"
    add("Impeccable CLI", (runtime / "node_modules/.bin/impeccable").is_file(),
        "pinned npm package " + lock["npm"]["impeccable"])
    add("UI/UX Pro Max CLI", (runtime / "node_modules/.bin/uipro").is_file(),
        "pinned npm package " + lock["npm"]["ui-ux-pro-max-cli"])
    add("axe-core", (runtime / "node_modules/axe-core/axe.min.js").is_file(),
        "pinned axe-core " + lock["npm"]["axe_core"])

    py = venv_python(lock)
    add("Project Playwright environment", py.is_file(), str(py))
    chrome = chromium_executable(lock)
    add("Playwright Chromium", chrome is not None, str(chrome) if chrome else "run design install-runtime")

    taste = ROOT / ".agents/skills/design-taste-frontend"
    for name, path in (
        ("Taste finish gate", taste / "scripts/gate.mjs"),
        ("Taste consistency checker", taste / "scripts/consistency.mjs"),
        ("Taste layout checker", taste / "assets/layout/check.mjs"),
        ("Taste copy linter", taste / "scripts/copy-lint.mjs")
    ):
        add(name, path.is_file() and "design-taste-frontend" in installed,
            str(path.relative_to(ROOT)) if path.is_file() else "install the design-build profile")

    return {"ready": all(x["ready"] for x in checks), "checks": checks,
            "node": node_version, "npm": npm_version,
            "chromium": str(chrome) if chrome else None}


def doctor():
    report = runtime_report()
    print(json.dumps(report, indent=2))
    return 0 if report["ready"] else 1


def check_contracts():
    try:
        import jsonschema
    except ImportError as exc:
        raise DesignError("install requirements-dev.txt to validate JSON schemas") from exc
    catalog = skills.load(ROOT)
    for kind in ("design-task", "design-evidence"):
        schema = json.loads((ROOT / "contracts" / (kind + ".schema.json")).read_text(encoding="utf-8"))
        fixture = json.loads((ROOT / "examples" / (kind + ".json")).read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator.check_schema(schema)
        jsonschema.validate(fixture, schema, format_checker=jsonschema.FormatChecker())
    references = json.loads((ROOT / "integrations/design-references.json").read_text(encoding="utf-8"))
    if references.get("version") != 1 or not isinstance(references.get("references"), list):
        raise DesignError("invalid design reference lock")
    required_profiles = {"design-research", "design-build", "design-critique", "design-motion", "design-qa"}
    if not required_profiles <= set(catalog["profiles"]):
        raise DesignError("design skill profiles missing from skills catalog")
    plan = product_quality.quality_plan("design")
    if not {"research", "owner-approval", "browser-accessibility", "independent-acceptance"} <= {x["step"] for x in plan["stages"]}:
        raise DesignError("design workflow stages incomplete")
    print(json.dumps({"status": "design-contracts-valid", "skills": len(catalog["skills"]),
                      "profiles": sorted(required_profiles), "schemas": ["design-task", "design-evidence"]}, indent=2))
    return 0


def install_runtime():
    lock = runtime_lock()
    node = shutil.which("node")
    npm = shutil.which("npm")
    if not node or not npm:
        raise DesignError("install Node.js " + lock["node"]["version"] + " and npm " + lock["node"]["npm"] + " first")
    actual_node = run([node, "--version"], capture=True).stdout.strip()
    actual_npm = run([npm, "--version"], capture=True).stdout.strip()
    if actual_node != "v" + lock["node"]["version"] or actual_npm != lock["node"]["npm"]:
        raise DesignError("Node/npm version mismatch. Required Node " + lock["node"]["version"] +
                          " and npm " + lock["node"]["npm"] + "; found " + actual_node + " / " + actual_npm)
    runtime = ROOT / lock["paths"]["runtime"]
    if runtime.is_symlink() or not runtime.resolve().is_relative_to(ROOT.resolve()):
        raise DesignError("runtime directory escapes repository or is a symlink")
    runtime.mkdir(parents=True, exist_ok=True)
    package = {"private": True, "name": "open-ass-design-runtime", "version": "1.0.0",
               "dependencies": {"axe-core": lock["npm"]["axe_core"],
                                "impeccable": lock["npm"]["impeccable"],
                                "ui-ux-pro-max-cli": lock["npm"]["ui-ux-pro-max-cli"]}}
    package_path = runtime / "package.json"
    payload = json.dumps(package, indent=2) + "\n"
    if package_path.exists() and package_path.read_text(encoding="utf-8") != payload:
        raise DesignError("existing runtime package.json differs from the pinned lock; inspect it before replacing")
    package_path.write_text(payload, encoding="utf-8")
    npm_result = run([npm, "install", "--ignore-scripts", "--no-audit", "--no-fund", "--save-exact"], cwd=runtime)
    if npm_result.returncode:
        raise DesignError("npm runtime installation failed")
    py = venv_python(lock)
    if not py.exists():
        venv.EnvBuilder(with_pip=True).create(str(py.parent.parent if os.name == "nt" else py.parent.parent))
    if not py.is_file():
        raise DesignError("Python virtual environment creation failed")
    pip = run([str(py), "-m", "pip", "install", "--disable-pip-version-check",
               "playwright==" + lock["python"]["playwright"]])
    if pip.returncode:
        raise DesignError("Playwright installation failed")
    browser = run([str(py), "-m", "playwright", "install", "chromium"])
    if browser.returncode:
        raise DesignError("Playwright Chromium installation failed. Install required OS libraries and retry.")
    print("Pinned design runtime installed. No npm lifecycle scripts or skill scripts were executed.")
    return 0


def capture(args):
    lock = runtime_lock()
    axe = Path(args.axe_js) if args.axe_js else ROOT / lock["paths"]["axe"]
    head = args.head_sha
    if not head:
        result = run(["git", "rev-parse", "HEAD"], capture=True)
        if result.returncode:
            raise DesignError("cannot determine current Git head; pass --head-sha")
        head = result.stdout.strip()
    source = args.html if args.html else args.url
    out = Path(args.out) if args.out else ROOT / "design/evidence" / args.task_id
    result = browser_probe.probe(source, axe, out, head, reviewer=args.reviewer,
                                 viewports=browser_probe.DEFAULT_VIEWPORTS, task_id=args.task_id)
    print(json.dumps(result, indent=2))
    if not result["browser"]["passed"] or result["accessibility"]["blockers"]:
        return 1
    return 0


def validate_task(args):
    path = context.confined_file(ROOT, args.path)
    if path.is_symlink() or not path.is_file():
        raise DesignError("design task path missing or symlinked")
    document = json.loads(path.read_text(encoding="utf-8"))
    result = product_quality.validate_design_task(document, args.issue, args.approved, ROOT)
    print(json.dumps(result, indent=2))
    return 0


def validate_evidence(args):
    path = context.confined_file(ROOT, args.path)
    if path.is_symlink() or not path.is_file():
        raise DesignError("evidence manifest missing or symlinked")
    document = json.loads(path.read_text(encoding="utf-8"))
    result = product_quality.verify_evidence(document, ROOT, args.expected_head_sha, not args.allow_pending_review)
    print(json.dumps(result, indent=2))
    return 0


def taste(args):
    lock = runtime_lock()
    report = runtime_report()
    if not report["chromium"]:
        raise DesignError("Playwright Chromium is missing; run design install-runtime")
    if "design-taste-frontend" not in skills.audit(ROOT):
        raise DesignError("Taste source bundle is not installed or failed provenance audit")
    gate = ROOT / ".agents/skills/design-taste-frontend/scripts/gate.mjs"
    if not gate.is_file():
        raise DesignError("Taste finish gate missing")
    node = shutil.which("node")
    if not node or run([node, "--version"], capture=True).stdout.strip() != "v" + lock["node"]["version"]:
        raise DesignError("Taste requires the exact pinned Node runtime")
    env = os.environ.copy()
    env["CHROME_PATH"] = report["chromium"]
    argv = [node, str(gate), args.target, "--rounds", str(args.rounds)]
    if args.kind:
        argv += ["--kind", args.kind]
    if args.category:
        argv += ["--category", args.category]
    if args.primary:
        argv += ["--primary", args.primary]
    if args.quick:
        argv.append("--quick")
    return run(argv, env=env).returncode


def run_tool(args):
    lock = runtime_lock()
    if args.name == "impeccable":
        executable = ROOT / lock["paths"]["impeccable"]
    else:
        executable = ROOT / lock["paths"]["uipro"]
    if not executable.is_file():
        raise DesignError(args.name + " CLI is missing; run design install-runtime")
    argv = [str(executable), *args.arguments]
    return run(argv).returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check")
    sub.add_parser("doctor")
    sub.add_parser("install-runtime")
    plan = sub.add_parser("plan")
    plan.add_argument("--profile", choices=("web", "design"), default="design")
    install = sub.add_parser("install-skills")
    install.add_argument("--profile", action="append", default=[])
    cap = sub.add_parser("capture")
    source = cap.add_mutually_exclusive_group(required=True)
    source.add_argument("--html")
    source.add_argument("--url")
    cap.add_argument("--task-id", required=True)
    cap.add_argument("--head-sha")
    cap.add_argument("--out")
    cap.add_argument("--axe-js")
    cap.add_argument("--reviewer", default="")
    task = sub.add_parser("validate-task")
    task.add_argument("path")
    task.add_argument("--issue")
    task.add_argument("--approved", action="store_true")
    evidence = sub.add_parser("validate-evidence")
    evidence.add_argument("path")
    evidence.add_argument("--expected-head-sha")
    evidence.add_argument("--allow-pending-review", action="store_true")
    t = sub.add_parser("taste")
    t.add_argument("--target", required=True)
    t.add_argument("--kind", choices=("tech", "software", "gaming", "product", "place", "service"))
    t.add_argument("--category")
    t.add_argument("--primary")
    t.add_argument("--rounds", type=int, default=3)
    t.add_argument("--quick", action="store_true")
    tool = sub.add_parser("tool")
    tool.add_argument("name", choices=("impeccable", "uipro"))
    tool.add_argument("arguments", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    try:
        if args.command == "check":
            return check_contracts()
        if args.command == "doctor":
            return doctor()
        if args.command == "install-runtime":
            return install_runtime()
        if args.command == "plan":
            print(json.dumps(product_quality.quality_plan(args.profile), indent=2))
            return 0
        if args.command == "install-skills":
            profiles = args.profile or ["design-research", "design-build", "design-critique", "design-motion", "design-qa"]
            records = skills.selected(skills.load(ROOT), profiles=profiles)
            print("Installed design skills:", ", ".join(skills.install(records, ROOT)))
            return 0
        if args.command == "capture":
            return capture(args)
        if args.command == "validate-task":
            return validate_task(args)
        if args.command == "validate-evidence":
            return validate_evidence(args)
        if args.command == "taste":
            return taste(args)
        if args.command == "tool":
            return run_tool(args)
        raise DesignError("unknown design command")
    except (DesignError, product_quality.QualityError, skills.SkillError, OSError, ValueError,
            KeyError, json.JSONDecodeError, context.ContextError, subprocess.TimeoutExpired) as exc:
        print("design: " + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
