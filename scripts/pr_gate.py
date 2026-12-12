#!/usr/bin/env python3
"""Read-only PR policy gate. Visual PR evidence is inspected as Git data, never executed."""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RANK = {"fast": 0, "standard": 1, "critical": 2}
SENSITIVE = (
    ".github/workflows/", ".github/CODEOWNERS", "config/", ".mcp.json",
    ".codex/", ".claude/agents/", ".githooks/",
    "AGENTS.md", "POLICY.md", "SECURITY.md",
    "integrations/skills.lock.json", "integrations/design-runtime.lock.json",
    "integrations/design-references.json", "integrations/hermes-hooks.example.yaml",
    "contracts/design-task.schema.json", "contracts/design-evidence.schema.json",
    "docs/design-workflow.md", "templates/DESIGN.md",
    "scripts/pr_gate.py", "scripts/attest.py", "scripts/hermes_hook.py",
    "scripts/security_baseline.py", "scripts/verify.py", "scripts/skills.py",
    "scripts/mcp_server.py", "scripts/hook_gate.py", "scripts/agents.py",
    "scripts/context.py", "scripts/design.py", "scripts/design_runtime.py",
    "scripts/browser_probe.py", "scripts/product_quality.py", "scripts/role_sync.py",
)
CODE = ("scripts/", "tests/", ".agents/", "contracts/", "context/", "integrations/", "src/", "app/", "packages/", "server/", "worker/", "workers/", "web/", "website/", "pages/", "components/", "public/")
RISK = re.compile(r"(?im)^\s*Risk(?: class)?\s*:\s*(fast|standard|critical)\s*$")
ISSUE = re.compile(r"(?im)^\s*Issue\s*:\s*(?:[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)?#([1-9][0-9]*)\s*$")
SHA40 = re.compile(r"^[a-f0-9]{40}$")
SHA64 = re.compile(r"^[a-f0-9]{64}$")
COMMENT_URL = re.compile(r"^https://github\.com/([^/]+/[^/]+)/issues/([1-9][0-9]*)#issuecomment-([0-9]+)$")
VISUAL_EXTENSIONS = {
    ".css", ".scss", ".sass", ".less", ".html", ".htm", ".svg", ".png",
    ".jpg", ".jpeg", ".webp", ".gif", ".avif", ".ico", ".woff", ".woff2",
    ".ttf", ".otf", ".jsx", ".tsx", ".vue", ".svelte", ".astro", ".mdx",
}
VISUAL_SEGMENTS = {
    "app", "src", "pages", "components", "ui", "web", "website", "content", "copy", "sections", "styles",
    "assets", "public", "design-system", "tokens", "brand", "theme",
}


class GateError(ValueError):
    pass


def required_risk(paths):
    if not isinstance(paths, list) or not paths:
        raise GateError("cannot determine PR changes")
    minimum = "fast"
    for path in paths:
        if not isinstance(path, str) or not path or path.startswith("/") or ".." in path.split("/"):
            raise GateError("unsafe PR path")
        if path.startswith(SENSITIVE) or re.search(r"(^|/)(auth|payment|permissions|secrets|credentials)(/|[._-])", path, re.I):
            return "critical"
        if path.startswith(CODE) or path in ("AGENTS.md", "ARCHITECTURE.md", "justfile"):
            minimum = "standard"
    return minimum


def check(body, changed, initialized=False, security_command=None):
    if not isinstance(body, str):
        raise GateError("missing PR body")
    risks = RISK.findall(body)
    links = ISSUE.findall(body)
    if len(risks) != 1 or len(links) != 1:
        raise GateError("PR must contain one Risk: fast|standard|critical and one Issue: #number")
    risk = risks[0].lower()
    required = required_risk(changed)
    if RANK[risk] < RANK[required]:
        raise GateError("declared risk " + risk + " is below required " + required)
    if initialized and risk == "critical" and not security_command:
        raise GateError("critical application PR requires configured application security checks")
    if not re.search(r"(?im)^\s*Verification\s*:", body):
        raise GateError("PR needs a Verification: line with reproducible evidence")
    if risk == "critical" and not re.search(r"(?im)^\s*Security review\s*:", body):
        raise GateError("critical PR needs Security review: independent reviewer/evidence")
    return {
        "issue": int(links[0]), "declared": risk, "minimum": required,
        "paths": len(changed), "note": "PR metadata validation is not independent approval."
    }


def is_visual_path(path):
    if path.startswith(("design/tasks/", "design/evidence/")):
        return False
    suffix = Path(path).suffix.lower()
    parts = set(Path(path).parts[:-1])
    if suffix in VISUAL_EXTENSIONS:
        return True
    if suffix in (".js", ".mjs", ".ts", ".json", ".md", ".yml", ".yaml"):
        if parts & VISUAL_SEGMENTS:
            return True
        if any(token in path.lower() for token in ("design-token", "design-system", "typography", "palette", "brand-system")):
            return True
        if path.startswith("website/"):
            return True
    return False


def visual_changes(paths):
    return sorted(path for path in paths if is_visual_path(path))


def git_changes(base, head):
    if not all(isinstance(value, str) and SHA40.fullmatch(value) for value in (base, head)):
        raise GateError("invalid PR Git revisions")
    command = ["git", "diff", "--name-only", "-z", base + "..." + head]
    result = subprocess.run(command, cwd=ROOT, capture_output=True)
    if result.returncode:
        raise GateError("cannot determine PR changed files: " + result.stderr.decode(errors="replace")[:200])
    return [item.decode() for item in result.stdout.split(b"\x00") if item]


def git_diff_paths(base, head):
    if not SHA40.fullmatch(str(base)) or not SHA40.fullmatch(str(head)):
        raise GateError("invalid tested or PR-head SHA")
    command = ["git", "diff", "--name-only", "-z", base + ".." + head]
    result = subprocess.run(command, cwd=ROOT, capture_output=True)
    if result.returncode:
        raise GateError("cannot inspect changes after the tested commit")
    return [item.decode() for item in result.stdout.split(b"\x00") if item]


def git_show(revision, path):
    if not SHA40.fullmatch(str(revision)) or not isinstance(path, str) or not path or path.startswith("/") or ".." in path.split("/"):
        raise GateError("unsafe Git tree read")
    result = subprocess.run(["git", "show", revision + ":" + path], cwd=ROOT, capture_output=True)
    if result.returncode:
        raise GateError("required file missing from tested Git tree: " + path)
    return result.stdout


def is_ancestor(ancestor, head):
    result = subprocess.run(["git", "merge-base", "--is-ancestor", ancestor, head], cwd=ROOT, capture_output=True)
    return result.returncode == 0


def github_get_json(path):
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise GateError("visual PR gate requires a read-only GITHUB_TOKEN to verify issue approval and current-head reviews")
    api = os.environ.get("GITHUB_API_URL", "https://api.github.com").rstrip("/")
    request = urllib.request.Request(
        api + path,
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "open-ass-read-only-pr-gate/1",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            raw = response.read(2_000_001)
    except Exception as exc:
        raise GateError("GitHub read-only verification request failed: " + str(exc)) from exc
    if len(raw) > 2_000_000:
        raise GateError("GitHub verification response exceeds size limit")
    try:
        return json.loads(raw)
    except ValueError as exc:
        raise GateError("GitHub verification returned invalid JSON") from exc


def _timestamp(value):
    if not isinstance(value, str) or not value:
        raise GateError("missing approval timestamp")
    try:
        parsed = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise GateError("invalid approval timestamp") from exc
    if parsed.tzinfo is None:
        raise GateError("approval timestamp must include a timezone")
    return parsed.astimezone(datetime.timezone.utc)


def git_commit_time(revision):
    result = subprocess.run(["git", "show", "-s", "--format=%cI", revision], cwd=ROOT, capture_output=True, text=True)
    if result.returncode:
        raise GateError("cannot read tested commit timestamp")
    return _timestamp(result.stdout.strip())


def verify_task_authorization(repo, issue_number, task, tested_sha):
    approval = task.get("approval", {})
    mode = approval.get("mode", "owner_comment")
    reference = approval.get("reference", "")
    match = COMMENT_URL.fullmatch(reference)
    if not match:
        raise GateError("task authorization must link to an exact GitHub issue comment")
    ref_repo, ref_issue, comment_id = match.groups()
    if ref_repo.lower() != repo.lower() or int(ref_issue) != issue_number:
        raise GateError("task authorization comment does not belong to the PR's canonical issue")
    owners_path = ROOT / "config" / "owners.json"
    try:
        owner_config = json.loads(owners_path.read_text(encoding="utf-8"))
        owners = owner_config.get("github_logins") if isinstance(owner_config, dict) else None
        delegated_agents = owner_config.get("delegated_github_logins", []) if isinstance(owner_config, dict) else None
    except (OSError, ValueError) as exc:
        raise GateError("configured repository owner/agent allowlists are missing or invalid") from exc
    valid_logins = lambda values: (
        isinstance(values, list)
        and len(values) == len(set(values))
        and all(isinstance(login, str) and re.fullmatch(r"[A-Za-z0-9-]{1,39}", login) for login in values)
    )
    if (not isinstance(owner_config, dict) or owner_config.get("version") != 1
            or not valid_logins(owners) or not valid_logins(delegated_agents)):
        raise GateError("configured repository owner/agent allowlists are missing or invalid")
    authorized = {login.lower() for login in owners}
    delegated = {login.lower() for login in delegated_agents}
    if not authorized:
        raise GateError("configure config/owners.json with authorized GitHub owner logins before visual PRs")
    approver = str(approval.get("approver", "")).lower()
    delegated_by = str(approval.get("delegated_by", "")).lower()
    if mode == "owner_comment":
        if approver not in authorized:
            raise GateError("task approver is not in the trusted repository owner allowlist")
    elif mode == "delegated_agent":
        if approver not in delegated:
            raise GateError("task approver is not an allowlisted delegated agent")
        if delegated_by not in authorized:
            raise GateError("delegating owner is not in the trusted repository owner allowlist")
        if approver in authorized:
            raise GateError("delegated agent identity must be distinct from the human owner")
    else:
        raise GateError("unsupported task authorization mode")
    comment = github_get_json("/repos/" + repo + "/issues/comments/" + comment_id)
    if comment.get("html_url") != reference:
        raise GateError("task authorization comment URL does not match the task manifest")
    user = comment.get("user", {})
    if user.get("login", "").lower() != approver:
        raise GateError("task authorization comment author does not match the recorded actor")
    body = str(comment.get("body", ""))
    task_hash = approval.get("task_sha256", "")
    if not SHA64.fullmatch(str(task_hash)):
        raise GateError("approved task does not contain a valid immutable content digest")
    if mode == "owner_comment":
        if user.get("type") != "User":
            raise GateError("owner approval must be authored by a human GitHub user")
        authorization_line = re.compile(
            r"(?im)^\\s*APPROVE DESIGN TASK\\s+" + re.escape(task_hash) + r"\\s*$"
        )
        if not authorization_line.search(body):
            raise GateError("owner approval comment must approve the exact task digest")
    else:
        if user.get("type") not in ("User", "Bot"):
            raise GateError("delegated authorization must be recorded by an allowlisted agent identity")
        authorization_line = re.compile(
            r"(?im)^\\s*DELEGATED DESIGN AUTHORIZATION\\s+" + re.escape(task_hash) + r"\\s*$"
        )
        delegated_line = re.compile(
            r"(?im)^\\s*DELEGATED BY\\s+@?" + re.escape(delegated_by) + r"\\s*$"
        )
        if not authorization_line.search(body):
            raise GateError("delegated authorization comment must contain the exact task digest")
        if not delegated_line.search(body):
            raise GateError("delegated authorization comment must name the allowlisted delegating owner")
    if not str(comment.get("issue_url", "")).endswith("/issues/" + str(issue_number)):
        raise GateError("task authorization comment is attached to a different issue")
    comment_time = _timestamp(comment.get("created_at"))
    recorded_time = _timestamp(approval.get("approved_at"))
    if comment_time != recorded_time:
        raise GateError("task authorization timestamp must match the linked GitHub comment")
    if comment_time > git_commit_time(tested_sha):
        raise GateError("task authorization must precede the tested implementation commit")
    return {
        "mode": mode, "approver": approval["approver"], "delegated_by": approval.get("delegated_by"),
        "comment": reference, "approved_at": comment_time.isoformat()
    }

def verify_current_head_review(repo, pull_number, head_sha, author, required_reviewer):
    reviews = github_get_json("/repos/" + repo + "/pulls/" + str(pull_number) + "/reviews?per_page=100")
    if not isinstance(reviews, list):
        raise GateError("GitHub pull-request reviews response is invalid")
    latest = {}
    for review in sorted(reviews, key=lambda item: str(item.get("submitted_at", ""))):
        user = review.get("user", {}).get("login")
        if not user:
            continue
        latest[user.lower()] = review
    approved = []
    head_time = git_commit_time(head_sha)
    for login, review in latest.items():
        if login == author.lower():
            continue
        if (review.get("state") == "APPROVED" and review.get("commit_id") == head_sha
                and review.get("user", {}).get("type") == "User"):
            submitted = _timestamp(review.get("submitted_at"))
            if submitted >= head_time:
                approved.append(login)
    if required_reviewer.lower() not in approved:
        raise GateError("the recorded independent reviewer must approve the current PR head SHA")
    return {"approved_reviewer": required_reviewer, "head_sha": head_sha}


def validate_design_pr(pull, issue_number):
    try:
        from scripts import product_quality
    except ImportError:
        import product_quality

    repo = pull.get("base", {}).get("repo", {}).get("full_name")
    author = pull.get("user", {}).get("login")
    head_sha = pull.get("head", {}).get("sha")
    pull_number = pull.get("number")
    if not repo or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo) or not author or not SHA40.fullmatch(str(head_sha)) or not pull_number:
        raise GateError("pull request identity is incomplete")
    task_path = "design/tasks/" + str(issue_number) + ".json"
    evidence_path = "design/evidence/" + str(issue_number) + ".json"
    evidence_raw = git_show(head_sha, evidence_path)
    try:
        evidence = json.loads(evidence_raw)
    except ValueError as exc:
        raise GateError("design evidence manifest is invalid JSON") from exc
    tested_sha = evidence.get("head_sha")
    if not SHA40.fullmatch(str(tested_sha)) or not is_ancestor(tested_sha, head_sha):
        raise GateError("evidence must reference an ancestor code commit")
    task_raw = git_show(tested_sha, task_path)
    task_at_head = git_show(head_sha, task_path)
    if task_raw != task_at_head:
        raise GateError("approved task manifest changed after the tested code commit")
    try:
        task = json.loads(task_raw)
    except ValueError as exc:
        raise GateError("approved design task is invalid JSON") from exc
    expected_issue = repo + "#" + str(issue_number)
    if task.get("canonical_issue") != expected_issue:
        raise GateError("design task canonical issue does not match this repository and issue")
    product_quality.validate_design_task(
        task, expected_issue=issue_number, require_approved=True,
        source_reader=lambda path: git_show(tested_sha, path)
    )
    task_authorization = verify_task_authorization(repo, issue_number, task, tested_sha)

    if evidence.get("task_id") != str(issue_number):
        raise GateError("evidence task ID does not match the canonical issue")
    artifact_paths = set()
    for artifact in evidence.get("artifacts", []):
        path = artifact.get("path") if isinstance(artifact, dict) else None
        if not isinstance(path, str) or not path.startswith("design/evidence/" + str(issue_number) + "/"):
            raise GateError("all browser and screenshot artifacts must be stored in the issue-scoped evidence directory")
        artifact_paths.add(path)
    if len(artifact_paths) != len(evidence.get("artifacts", [])):
        raise GateError("duplicate or missing design artifact paths")

    changed_after = set(git_diff_paths(tested_sha, head_sha))
    expected_after = artifact_paths | {evidence_path}
    if changed_after != expected_after:
        extra = sorted(changed_after - expected_after)
        missing = sorted(expected_after - changed_after)
        raise GateError("source must not change after capture; evidence-only diff mismatch. Extra=" + str(extra) + " Missing=" + str(missing))

    review = evidence.get("review", {})
    reviewer = review.get("reviewer", "")
    if not reviewer or reviewer.lower() == author.lower():
        raise GateError("visual review must be independent of the PR author")
    with tempfile.TemporaryDirectory(prefix="openass-pr-evidence-") as temp:
        evidence_root = Path(temp)
        for path in sorted(artifact_paths):
            payload = git_show(head_sha, path)
            destination = evidence_root / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(payload)
        product_quality.verify_evidence(evidence, root=evidence_root, expected_head_sha=tested_sha, require_review=True)

    current_review = verify_current_head_review(
        repo, pull_number, head_sha, author, reviewer
    )
    return {
        "status": "visual-evidence-verified",
        "issue": expected_issue,
        "tested_sha": tested_sha,
        "pr_head_sha": head_sha,
        "task_authorization": task_authorization,
        "independent_review": current_review,
        "artifacts": len(artifact_paths),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--event", required=True, help="GitHub pull_request event JSON")
    args = parser.parse_args()
    try:
        event = json.loads(Path(args.event).read_text(encoding="utf-8"))
        pull = event.get("pull_request")
        if not isinstance(pull, dict):
            raise GateError("not a pull_request event")
        changed = git_changes(pull["base"]["sha"], pull["head"]["sha"])
        config = json.loads((ROOT / "config/project.json").read_text(encoding="utf-8"))
        settings = config.get("verification", {})
        result = check(
            pull.get("body"), changed,
            config.get("initialized") is True,
            settings.get("security_command"),
        )
        visuals = visual_changes(changed)
        if visuals:
            result["visual_paths"] = visuals
            result["design_evidence"] = validate_design_pr(pull, result["issue"])
        print(json.dumps(result, indent=2))
    except (GateError, OSError, KeyError, ValueError, TypeError) as exc:
        print("pr-gate: " + str(exc), file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
