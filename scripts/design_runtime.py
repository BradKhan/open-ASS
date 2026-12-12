#!/usr/bin/env python3
"""Explicit, isolated runtime management for Open ASS design tools."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "integrations" / "design-runtime.lock.json"


class RuntimeErrorDetail(RuntimeError):
    pass


def safe_project_root(value):
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    current = Path(candidate.anchor)
    for part in candidate.parts[1:]:
        current = current / part
        if current.is_symlink():
            raise RuntimeErrorDetail("project root contains a symlink: " + str(current))
    try:
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise RuntimeErrorDetail("project root does not exist: " + str(candidate)) from exc
    if not resolved.is_dir():
        raise RuntimeErrorDetail("project root must be a directory")
    return resolved


def resolve_project_root(value=None):
    resolved = safe_project_root(value if value is not None else Path.cwd())
    result = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"], cwd=resolved,
        capture_output=True, text=True, check=False
    )
    if result.returncode or Path(result.stdout.strip()).resolve() != resolved:
        raise RuntimeErrorDetail("project root must be the top level of a Git working tree")
    return resolved


def load_lock():
    data = json.loads(LOCK.read_text(encoding="utf-8"))
    if data.get("version") != 1:
        raise RuntimeErrorDetail("unsupported design runtime lock version")
    return data


def run(command, *, cwd=ROOT, env=None, capture=False):
    result = subprocess.run(
        [str(x) for x in command],
        cwd=cwd,
        env=env,
        capture_output=capture,
        text=True,
        check=False,
    )
    if result.returncode and not capture:
        raise RuntimeErrorDetail("command failed with exit " + str(result.returncode) + ": " + " ".join(map(str, command)))
    return result


def repo_path(value, label="runtime path", allow_final_symlink=False, root=ROOT):
    root = safe_project_root(root)
    relative = Path(value)
    if relative.is_absolute() or any(part in ("", ".", "..") for part in relative.parts):
        raise RuntimeErrorDetail(label + " must be a confined relative path")
    path = root / relative
    current = path.parent if allow_final_symlink else path
    while current != root and current != current.parent:
        if current.is_symlink():
            raise RuntimeErrorDetail(label + " contains a symlink: " + str(current.relative_to(root)))
        current = current.parent
    if not path.resolve().is_relative_to(root):
        raise RuntimeErrorDetail(label + " escapes the selected project")
    return path


def node_executable(lock):
    node = shutil.which("node")
    if not node:
        raise RuntimeErrorDetail("Node.js is missing; install the pinned version " + lock["node"]["version"])
    result = subprocess.run([node, "--version"], capture_output=True, text=True, check=False)
    actual = result.stdout.strip().lstrip("v") if result.returncode == 0 else "failed"
    if actual != lock["node"]["version"]:
        raise RuntimeErrorDetail("Taste and design CLIs require Node " + lock["node"]["version"] + "; found " + actual)
    return node


def npm_executable(lock):
    npm = shutil.which("npm")
    if not npm:
        raise RuntimeErrorDetail("npm is missing; install the pinned version " + lock["node"]["npm"])
    result = subprocess.run([npm, "--version"], capture_output=True, text=True, check=False)
    actual = result.stdout.strip() if result.returncode == 0 else "failed"
    if actual != lock["node"]["npm"]:
        raise RuntimeErrorDetail("design runtime requires npm " + lock["node"]["npm"] + "; found " + actual)
    return npm


def venv_python(lock, root=ROOT):
    path = repo_path(lock["python"]["venv"], "Python virtual environment", root=root)
    return path / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def npm_package_path(runtime, name):
    return runtime / "node_modules" / Path(*name.split("/")) / "package.json"


def package_version(runtime, name):
    path = npm_package_path(runtime, name)
    if path.is_symlink():
        return "symlinked"
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("version")
    except (OSError, ValueError):
        return "unreadable"


def chromium_path(python, root=ROOT):
    code = (
        "from playwright.sync_api import sync_playwright; "
        "p=sync_playwright().start(); "
        "print(p.chromium.executable_path); "
        "p.stop()"
    )
    result = subprocess.run([str(python), "-c", code], cwd=root, capture_output=True, text=True, check=False)
    if result.returncode:
        return None, (result.stderr or result.stdout).strip()[:500]
    path = Path(result.stdout.strip())
    return path, None


def skill_status(project_root=ROOT):
    try:
        from skills import audit, load
        catalog = load(ROOT)
        installed = set(audit(project_root, catalog_root=ROOT))
        required_profiles = (
            "design-research", "design-build", "design-critique",
            "design-domain-review", "design-motion", "design-qa",
        )
        required = set()
        for profile in required_profiles:
            if profile not in catalog["profiles"]:
                return False, [], ["missing profile: " + profile]
            required.update(catalog["profiles"][profile])
        missing = sorted(required - installed)
        return not missing, sorted(installed), missing
    except Exception as exc:
        return False, [], ["skill audit failed: " + str(exc)]


def doctor(as_json=False, project_root=ROOT):
    project_root = resolve_project_root(project_root)
    lock = load_lock()
    runtime = repo_path(lock["paths"]["runtime"], "design runtime directory", root=project_root)
    checks = []

    node = shutil.which("node")
    npm = shutil.which("npm")
    python = sys.executable
    if node:
        result = subprocess.run([node, "--version"], capture_output=True, text=True, check=False)
        actual = result.stdout.strip().lstrip("v") if result.returncode == 0 else "failed"
        checks.append({"name": "node", "ok": result.returncode == 0 and actual == lock["node"]["version"], "expected": lock["node"]["version"], "actual": actual})
    else:
        checks.append({"name": "node", "ok": False, "expected": lock["node"]["version"], "actual": "missing"})
    if npm:
        result = subprocess.run([npm, "--version"], capture_output=True, text=True, check=False)
        actual = result.stdout.strip() if result.returncode == 0 else "failed"
        checks.append({"name": "npm", "ok": result.returncode == 0 and actual == lock["node"]["npm"], "expected": lock["node"]["npm"], "actual": actual})
    else:
        checks.append({"name": "npm", "ok": False, "expected": lock["node"]["npm"], "actual": "missing"})
    py_actual = ".".join(map(str, sys.version_info[:3]))
    py_ok = sys.version_info >= tuple(int(x) for x in lock["python"]["minimum"].split(".")) + (0,)
    checks.append({"name": "python", "ok": py_ok, "expected": ">=" + lock["python"]["minimum"], "actual": py_actual})

    npm_names = {
        "impeccable": lock["npm"]["impeccable"],
        "ui-ux-pro-max-cli": lock["npm"]["ui_ux_pro_max_cli"],
        "playwright": lock["npm"]["playwright"],
        "@playwright/cli": lock["npm"]["playwright_cli"],
        "axe-core": lock["npm"]["axe_core"],
    }
    for name, expected in npm_names.items():
        actual = package_version(runtime, name)
        checks.append({"name": "npm:" + name, "ok": actual == expected, "expected": expected, "actual": actual or "missing"})
    binaries = {
        "impeccable": repo_path(lock["paths"]["impeccable"], "Impeccable executable", allow_final_symlink=True, root=project_root),
        "uipro": repo_path(lock["paths"]["uipro"], "UI/UX Pro Max executable", allow_final_symlink=True, root=project_root),
        "playwright-cli": repo_path(lock["paths"]["playwright_cli"], "Playwright CLI executable", allow_final_symlink=True, root=project_root),
        "playwright": repo_path(lock["paths"]["playwright"], "Playwright executable", allow_final_symlink=True, root=project_root),
        "axe-core": repo_path(lock["paths"]["axe"], "axe-core script", root=project_root),
    }
    for name, path in binaries.items():
        exists = path.is_file()
        checks.append({"name": "binary:" + name, "ok": exists, "expected": str(path.relative_to(project_root)), "actual": "present" if exists else "missing"})

    pyvenv = venv_python(lock, root=project_root)
    if pyvenv.is_file():
        result = subprocess.run(
            [str(pyvenv), "-c", "import importlib.metadata as m; print(m.version('playwright'))"],
            cwd=project_root, capture_output=True, text=True, check=False
        )
        actual = result.stdout.strip() if result.returncode == 0 else "missing"
        checks.append({"name": "python:playwright", "ok": actual == lock["python"]["playwright"], "expected": lock["python"]["playwright"], "actual": actual})
        browser, error = chromium_path(pyvenv, root=project_root)
        checks.append({"name": "chromium", "ok": bool(browser and browser.is_file()), "expected": "Playwright-managed Chromium", "actual": str(browser) if browser and browser.is_file() else (error or "not installed")})
    else:
        checks.append({"name": "python:playwright", "ok": False, "expected": lock["python"]["playwright"], "actual": "runtime venv missing"})
        checks.append({"name": "chromium", "ok": False, "expected": "Playwright-managed Chromium", "actual": "runtime venv missing"})

    skills_ok, installed, missing = skill_status(project_root)
    checks.append({"name": "skill-bundles", "ok": skills_ok, "expected": "all design profiles installed and hash-audited", "actual": "installed: " + ", ".join(installed) + ("; missing: " + ", ".join(missing) if missing else "")})
    taste_dir = project_root / ".agents" / "skills" / lock["taste"]["skill"]
    for key in ("entrypoint", "consistency", "copy_lint", "layout", "performance", "screenshot"):
        path = taste_dir / lock["taste"][key]
        checks.append({"name": "taste:" + key, "ok": path.is_file(), "expected": str(path.relative_to(project_root)), "actual": "present" if path.is_file() else "missing"})

    missing = [item for item in checks if not item["ok"]]
    report = {"status": "ready" if not missing else "incomplete", "checks": checks, "missing": [item["name"] for item in missing]}
    if as_json:
        print(json.dumps(report, indent=2))
    else:
        print("Design runtime: " + report["status"].upper())
        for item in checks:
            print(("[PASS] " if item["ok"] else "[MISSING] ") + item["name"] + ": " + str(item["actual"]) + " (expected " + str(item["expected"]) + ")")
    return 0 if not missing else 1


def install_runtime(project_root=ROOT):
    project_root = resolve_project_root(project_root)
    lock = load_lock()
    try:
        node = node_executable(lock)
        npm = npm_executable(lock)
    except RuntimeErrorDetail as exc:
        raise RuntimeErrorDetail(str(exc) + ". Open ASS never installs a global Node toolchain.") from exc
    if sys.version_info < tuple(int(x) for x in lock["python"]["minimum"].split(".")) + (0,):
        raise RuntimeErrorDetail("Python " + lock["python"]["minimum"] + " or newer is required")

    runtime = repo_path(lock["paths"]["runtime"], "design runtime directory", root=project_root)
    runtime.mkdir(parents=True, exist_ok=True)
    package = {
        "name": "open-ass-design-runtime",
        "version": "1.0.0",
        "private": True,
        "description": "Pinned, isolated design tooling. Package lifecycle scripts are disabled.",
        "dependencies": {
            "impeccable": lock["npm"]["impeccable"],
            "ui-ux-pro-max-cli": lock["npm"]["ui_ux_pro_max_cli"],
            "playwright": lock["npm"]["playwright"],
            "@playwright/cli": lock["npm"]["playwright_cli"],
            "axe-core": lock["npm"]["axe_core"],
        },
    }
    package_path = runtime / "package.json"
    for protected in (runtime / "node_modules", runtime / "package-lock.json"):
        if protected.is_symlink():
            raise RuntimeErrorDetail("refusing symlinked runtime installation path: " + str(protected.relative_to(project_root)))
    if package_path.is_symlink():
        raise RuntimeErrorDetail("runtime package manifest must not be a symlink")
    desired = json.dumps(package, indent=2) + "\n"
    if package_path.exists() and package_path.read_text(encoding="utf-8") != desired:
        raise RuntimeErrorDetail("runtime package manifest drifted; inspect and remove .openass/runtime explicitly before reinstalling")
    if not package_path.exists():
        package_path.write_text(desired, encoding="utf-8")
    npm_args = [
        npm, "install", "--prefix", str(runtime),
        *lock["install"]["npm_flags"],
    ]
    print("Installing pinned npm packages with lifecycle scripts disabled.")
    run(npm_args, cwd=project_root)

    pyvenv = venv_python(lock, root=project_root)
    if not pyvenv.exists():
        venv.EnvBuilder(with_pip=True).create(pyvenv.parent.parent)
    pip = [str(pyvenv), "-m", "pip", "install", "--disable-pip-version-check", "--no-input",
           "playwright==" + lock["python"]["playwright"], "greenlet==3.2.4", "pyee==13.0.0"]
    print("Installing the pinned Python Playwright package into the local runtime venv.")
    run(pip, cwd=project_root)
    print("Downloading Playwright Chromium. This step runs only because install-runtime was explicitly invoked.")
    run([str(pyvenv), "-m", "playwright", "install", "chromium"], cwd=project_root)
    doctor(project_root=project_root)
    print("Runtime installation commands completed. Install the pinned skill bundles separately, then rerun design doctor for end-to-end readiness.")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    doctor_parser = sub.add_parser("doctor", help="report installed tools and missing dependencies")
    doctor_parser.add_argument("--json", action="store_true")
    doctor_parser.add_argument("--project-root", type=Path, default=None)
    runtime_parser = sub.add_parser("install-runtime", help="explicitly install pinned isolated design dependencies")
    runtime_parser.add_argument("--project-root", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        target = resolve_project_root(args.project_root)
        if args.command == "doctor":
            return doctor(args.json, project_root=target)
        return install_runtime(project_root=target)
    except (RuntimeErrorDetail, OSError, ValueError) as exc:
        print("design-runtime: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
