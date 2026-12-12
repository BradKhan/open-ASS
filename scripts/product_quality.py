#!/usr/bin/env python3
"""Web product quality checks and inspectable browser/accessibility evidence."""
import argparse
import hashlib
import json
import re
import struct
from datetime import datetime
import sys
from html.parser import HTMLParser
from pathlib import Path
try:
    from scripts import context
except ModuleNotFoundError:
    import context
ROOT=Path(__file__).resolve().parents[1]
PNG=b"\x89PNG\r\n\x1a\n"
class QualityError(ValueError):pass

class WebAudit(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lang=False;self.title=False;self.in_title=False;self.h1=0
        self.images=0;self.labels=set();self.fields=[];self.buttons=[];self.links=[]
        self.current=None;self.stack=[];self.errors=[]
    def handle_starttag(self,tag,raw):
        a=dict(raw);self.stack.append(tag)
        if tag=="html":self.lang=bool(a.get("lang","").strip())
        if tag=="title":self.in_title=True
        if tag=="h1":self.h1+=1
        if tag=="img":
            self.images+=1
            if "alt" not in a:self.errors.append("image missing alt attribute")
        if tag=="label" and a.get("for"):self.labels.add(a["for"])
        if tag in ("input","select","textarea") and a.get("type") not in ("hidden","submit"):
            self.fields.append((tag,a))
        if tag in ("button","a"):
            self.current={"kind":tag,"attrs":a,"text":[]}
            if tag=="a" and a.get("target")=="_blank":
                if not {"noopener","noreferrer"}<=set(a.get("rel","").split()):
                    self.errors.append("external target=_blank link missing noopener noreferrer")
    def handle_data(self,data):
        if self.in_title and data.strip():self.title=True
        if self.current:self.current["text"].append(data)
    def handle_endtag(self,tag):
        if tag=="title":self.in_title=False
        if self.current and tag==self.current["kind"]:
            if not "".join(self.current["text"]).strip() and not self.current["attrs"].get("aria-label"):
                self.errors.append(tag+" missing accessible name")
            if tag=="a" and not self.current["attrs"].get("href"):
                self.errors.append("anchor without href")
            self.current=None
        if tag in self.stack:self.stack.remove(tag)

def inspect_html(text):
    if not isinstance(text,str):raise QualityError("HTML must be UTF-8 text")
    audit=WebAudit()
    audit.feed(text)
    errors=list(audit.errors)
    if not audit.lang:errors.append("document html lang missing")
    if not audit.title:errors.append("document title missing")
    if audit.h1!=1:errors.append("expected exactly one h1")
    for tag,a in audit.fields:
        if not any((a.get("aria-label"),a.get("aria-labelledby"),
                    a.get("id") in audit.labels if a.get("id") else False)):
            errors.append(tag+" missing accessible label")
    warnings=[]
    for phrase in ("unlock the power of","revolutionize your","seamlessly integrate",
                   "cutting-edge solutions","elevate your experience"):
        if phrase in text.lower():warnings.append("review generic copy: "+phrase)
    return {"passed":not errors,"errors":errors,"warnings":warnings,
            "metrics":{"headings":audit.h1,"images":audit.images,"fields":len(audit.fields)}}

DEFAULT_VIEWPORTS = (320, 390, 768, 1024, 1440)
VIEWPORT_HEIGHTS = {320: 844, 390: 844, 768: 1024, 1024: 768, 1440: 900}
SHA40 = re.compile(r"^[a-f0-9]{40}$")
SHA64 = re.compile(r"^[a-f0-9]{64}$")


def quality_plan(profile="design"):
    if profile not in ("web", "design"):
        raise QualityError("unknown product profile")
    return {
        "profile": profile,
        "portable": True,
        "stages": [
            {"step": "entry-gate", "role": "architect", "evidence": "project DESIGN.md, accepted issue, approved scope and source hashes"},
            {"step": "research", "role": "design-researcher", "skills": ["refero-design", "ui-ux-pro-max"], "evidence": "source-verified reference lock and synthesis"},
            {"step": "specify", "role": "design-director", "skills": ["frontend-design"], "evidence": "approved visual thesis, specimen and acceptance criteria"},
            {"step": "task-authorization", "role": "delegated-agent", "evidence": "explicit owner instruction recorded by an allowlisted delegated agent, or a direct owner issue comment"},
            {"step": "implementation", "role": "design-engineer", "skills": ["design-taste-frontend"], "evidence": "scoped implementation against project tokens and components"},
            {"step": "copy-review", "role": "writer", "skills": ["better-writing", "humanizer"], "evidence": "approved copy preserved and human-reviewed"},
            {"step": "critique", "role": "design-critic", "skills": ["impeccable", "better-interface"], "evidence": "ranked critique and file-specific findings"},
            {"step": "domain-review", "role": "design-domain-reviewer", "skills": ["better-accessibility", "better-layout", "better-writing", "better-typography", "better-colors", "better-ui", "better-motion", "viewport-audit"], "evidence": "separate domain coverage"},
            {"step": "motion-refinement", "role": "design-motion", "skills": ["emil-design-eng", "choreograph", "animation-performance", "review-animations", "animation-vocabulary"], "evidence": "purposeful motion and reduced-motion behavior"},
            {"step": "technical-audit", "role": "design-qa", "skills": ["web-design-guidelines"], "evidence": "pinned Vercel adapter and file-specific compliance findings"},
            {"step": "browser-accessibility", "role": "design-qa", "tools": ["playwright", "axe-core"], "evidence": "exact-source screenshots, browser diagnostics and WCAG 2.2 AA results at five widths"},
            {"step": "independent-acceptance", "role": "reviewer", "evidence": "tested SHA, reference match and current-head GitHub approval"}
        ],
        "routing": "Research establishes direction; implementation skills do not override the approved design; critique, domain review and QA are separate from implementation.",
        "limitation": "A planned skill is not evidence that it was loaded or run. Missing capabilities must be reported as not installed or not run."
    }


def _safe_design_path(path):
    if not isinstance(path, str) or not path or path.startswith("/") or "\\" in path:
        raise QualityError("unsafe design source path")
    if any(part in ("", ".", "..") for part in path.split("/")):
        raise QualityError("unsafe design source path")
    return path


def design_task_digest(document):
    """Hash the immutable design intent, excluding approval metadata and tested SHA."""
    fields = (
        "version", "canonical_issue", "goal", "scope", "constraints",
        "acceptance", "source_of_truth", "references",
    )
    payload = {key: document[key] for key in fields if key in document}
    canonical = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def validate_design_task(document, expected_issue=None, require_approved=False, root=ROOT, source_reader=None):
    if not isinstance(document, dict) or document.get("version") != 1:
        raise QualityError("design task must use version 1")
    issue = document.get("canonical_issue", "")
    if not isinstance(issue, str) or not re.fullmatch(r"[^/\s]+/[^#\s]+#[1-9][0-9]*", issue):
        raise QualityError("design task needs canonical_issue owner/repo#number")
    if expected_issue is not None:
        expected = str(expected_issue)
        if expected not in (issue, issue.split("#")[-1]):
            raise QualityError("design task issue does not match the expected issue")
    if not isinstance(document.get("goal"), str) or len(document["goal"].strip()) < 20:
        raise QualityError("design task goal is missing or too short")
    for field in ("scope", "constraints", "acceptance", "source_of_truth", "references"):
        values = document.get(field)
        if not isinstance(values, list) or not values:
            raise QualityError("design task " + field + " must be a nonempty list")
    for field in ("scope", "constraints", "acceptance"):
        values = document[field]
        if any(not isinstance(x, str) or not x.strip() for x in values) or len(values) != len(set(values)):
            raise QualityError("design task contains empty or duplicate " + field + " items")
    seen_sources = set()
    for item in document["source_of_truth"]:
        if not isinstance(item, dict) or not {"path", "sha256", "role"} <= set(item):
            raise QualityError("invalid source_of_truth entry")
        path = _safe_design_path(item["path"])
        if path in seen_sources:
            raise QualityError("duplicate source_of_truth path: " + path)
        seen_sources.add(path)
        if not isinstance(item["sha256"], str) or not SHA64.fullmatch(item["sha256"]):
            raise QualityError("source_of_truth must be SHA-256 pinned: " + path)
        if not isinstance(item["role"], str) or not item["role"].strip():
            raise QualityError("source_of_truth role missing: " + path)
        try:
            if source_reader:
                payload = source_reader(path)
            else:
                source_path = context.confined_file(root, path)
                if source_path.is_symlink() or not source_path.is_file():
                    raise QualityError("source_of_truth file missing or symlinked: " + path)
                payload = source_path.read_bytes()
        except (OSError, context.ContextError) as exc:
            raise QualityError("cannot read source_of_truth file " + path + ": " + str(exc)) from exc
        if not isinstance(payload, bytes) or hashlib.sha256(payload).hexdigest() != item["sha256"]:
            raise QualityError("source_of_truth hash mismatch: " + path)
    seen_refs = set()
    for item in document["references"]:
        if not isinstance(item, dict) or not {"id", "source", "url", "traits"} <= set(item):
            raise QualityError("invalid reference lock entry")
        if not all(isinstance(item.get(x), str) and item[x].strip() for x in ("id", "source", "url")):
            raise QualityError("reference lock metadata missing")
        if item["id"] in seen_refs:
            raise QualityError("duplicate reference ID: " + item["id"])
        seen_refs.add(item["id"])
        if not item["url"].startswith("https://"):
            raise QualityError("reference URLs must use HTTPS")
        traits = item["traits"]
        if not isinstance(traits, list) or not traits or any(not isinstance(x, str) or not x.strip() for x in traits):
            raise QualityError("reference lock traits missing")
    status = document.get("status")
    approval = document.get("approval")
    if status not in ("draft", "approved") or not isinstance(approval, dict):
        raise QualityError("design task status or approval record missing")
    if approval.get("status") not in ("pending", "approved"):
        raise QualityError("invalid design task approval status")
    if status == "draft" and approval.get("status") != "pending":
        raise QualityError("draft design task cannot carry approved status")
    mode = approval.get("mode", "owner_comment")
    if mode not in ("owner_comment", "delegated_agent"):
        raise QualityError("invalid design task authorization mode")
    if status == "approved":
        if approval.get("status") != "approved":
            raise QualityError("approved task needs an authorization record")
        for field in ("approver", "reference", "approved_at"):
            if not isinstance(approval.get(field), str) or not approval[field].strip():
                raise QualityError("approved design task missing " + field)
        if mode == "delegated_agent":
            delegated_by = approval.get("delegated_by")
            if not isinstance(delegated_by, str) or not delegated_by.strip():
                raise QualityError("delegated task authorization must name the delegating owner")
        task_sha = approval.get("task_sha256")
        if not isinstance(task_sha, str) or not SHA64.fullmatch(task_sha):
            raise QualityError("approved design task missing task_sha256")
        if task_sha != design_task_digest(document):
            raise QualityError("approved design task digest does not match its immutable scope")
        if not re.fullmatch(r"https://github\\.com/[^/]+/[^/]+/issues/[1-9][0-9]*#issuecomment-[0-9]+", approval["reference"]):
            raise QualityError("task authorization must reference an exact GitHub issue comment")
        try:
            approved_at = datetime.fromisoformat(approval["approved_at"].replace("Z", "+00:00"))
            if approved_at.tzinfo is None:
                raise ValueError("timezone required")
        except ValueError as exc:
            raise QualityError("invalid or timezone-naive task authorization timestamp") from exc
    tested = document.get("tested_sha")
    if tested is not None and (not isinstance(tested, str) or not SHA40.fullmatch(tested)):
        raise QualityError("tested_sha must be an exact Git commit SHA")
    if status == "approved":
        expected_comment_prefix = "https://github.com/" + issue.split("#", 1)[0] + "/issues/" + issue.split("#", 1)[1] + "#issuecomment-"
        if not approval.get("reference", "").startswith(expected_comment_prefix):
            raise QualityError("task authorization comment must belong to the canonical issue")
    if not any(item.get("path") == "DESIGN.md" for item in document["source_of_truth"]):
        raise QualityError("design task must pin the project DESIGN.md source of truth")
    return {"status": "design-task-validated", "issue": issue, "tested_sha": tested, "authorization_mode": approval.get("mode", "owner_comment")}


def _safe_artifact(root, item):
    if not isinstance(item, dict) or not isinstance(item.get("path"), str) or not SHA64.fullmatch(str(item.get("sha256", ""))):
        raise QualityError("invalid evidence artifact record")
    path = _safe_design_path(item["path"])
    target = context.confined_file(root, path)
    if target.is_symlink() or not target.is_file():
        raise QualityError("evidence artifact missing or symlinked: " + path)
    raw = target.read_bytes()
    if not raw or hashlib.sha256(raw).hexdigest() != item["sha256"]:
        raise QualityError("artifact missing or checksum mismatch: " + path)
    return raw


def verify_evidence(document, root=ROOT, expected_head_sha=None, require_review=True):
    if not isinstance(document, dict) or document.get("version") != 1:
        raise QualityError("design evidence must use version 1")
    head = document.get("head_sha")
    if not isinstance(head, str) or not SHA40.fullmatch(head):
        raise QualityError("exact tested Git revision required")
    if expected_head_sha and head != expected_head_sha:
        raise QualityError("evidence is stale for the required tested SHA")
    if type(document.get("test_exit")) is not int or document["test_exit"] != 0:
        raise QualityError("browser or accessibility checks did not pass")
    if not isinstance(document.get("task_id"), str) or not document["task_id"].strip():
        raise QualityError("evidence task_id missing")
    if not isinstance(document.get("source_url"), str) or not document["source_url"].startswith(("http://", "https://")):
        raise QualityError("evidence source_url missing or invalid")
    viewports = document.get("viewports")
    if not isinstance(viewports, list) or tuple(viewports) != DEFAULT_VIEWPORTS:
        raise QualityError("evidence must cover 320, 390, 768, 1024 and 1440 CSS pixels")
    artifacts = document.get("artifacts")
    if not isinstance(artifacts, list):
        raise QualityError("evidence artifacts missing")
    browser = accessibility = None
    screenshots = {}
    seen_paths = set()
    for item in artifacts:
        if not isinstance(item, dict):
            raise QualityError("invalid evidence artifact")
        path = item.get("path")
        if path in seen_paths:
            raise QualityError("duplicate evidence artifact path")
        seen_paths.add(path)
        kind = item.get("kind")
        raw = _safe_artifact(root, item)
        if kind == "browser":
            if browser is not None:
                raise QualityError("duplicate browser report")
            browser = json.loads(raw)
        elif kind == "accessibility":
            if accessibility is not None:
                raise QualityError("duplicate accessibility report")
            accessibility = json.loads(raw)
        elif kind == "screenshot":
            viewport = item.get("viewport")
            if type(viewport) is not int or viewport not in DEFAULT_VIEWPORTS or viewport in screenshots:
                raise QualityError("unknown or duplicate screenshot viewport")
            if not raw.startswith(PNG) or len(raw) < 24:
                raise QualityError("screenshot must be a valid PNG")
            width, height = struct.unpack(">II", raw[16:24])
            if width != item.get("width") or width != viewport or height != item.get("height") or height < VIEWPORT_HEIGHTS[viewport]:
                raise QualityError("screenshot dimensions do not match declared viewport")
            if item.get("viewport_height", VIEWPORT_HEIGHTS[viewport]) != VIEWPORT_HEIGHTS[viewport]:
                raise QualityError("screenshot viewport height does not match the responsive test matrix")
            screenshots[viewport] = item
        else:
            raise QualityError("unknown evidence artifact kind")
    if browser is None or accessibility is None or set(screenshots) != set(DEFAULT_VIEWPORTS):
        raise QualityError("browser, accessibility and all five viewport screenshots are required")
    if browser.get("passed") is not True:
        raise QualityError("browser report did not pass")
    checks = browser.get("checks")
    if not isinstance(checks, list) or len(checks) != len(DEFAULT_VIEWPORTS):
        raise QualityError("browser report must contain exactly five viewport checks")
    check_viewports = []
    for check in checks:
        if not isinstance(check, dict) or type(check.get("viewport")) is not int:
            raise QualityError("invalid browser viewport check")
        check_viewports.append(check["viewport"])
        viewport = check["viewport"]
        if viewport not in VIEWPORT_HEIGHTS or check.get("viewport_height") != VIEWPORT_HEIGHTS[viewport]:
            raise QualityError("browser report viewport height does not match the responsive test matrix")
        if check.get("horizontal_overflow") is not False or check.get("broken_images") != 0 or check.get("font_errors", 0) != 0:
            raise QualityError("browser report contains overflow, broken images or font errors")
    if set(check_viewports) != set(DEFAULT_VIEWPORTS) or len(set(check_viewports)) != len(DEFAULT_VIEWPORTS):
        raise QualityError("browser report viewport coverage is incomplete or duplicated")
    for field in ("page_errors", "failed_requests", "failed_responses"):
        values = browser.get(field)
        if not isinstance(values, list) or values:
            raise QualityError("browser report contains " + field.replace("_", " "))
    if not isinstance(browser.get("console_errors"), list):
        raise QualityError("browser console diagnostics missing")
    violations = accessibility.get("violations")
    if not isinstance(violations, list):
        raise QualityError("axe report missing violations array")
    if accessibility.get("viewport_coverage") != list(DEFAULT_VIEWPORTS):
        raise QualityError("axe report viewport coverage is incomplete")
    if accessibility.get("standard") != "WCAG 2.2 AA axe-core tags":
        raise QualityError("axe report must identify the WCAG 2.2 AA test standard")
    if browser.get("target") != document.get("source_url"):
        raise QualityError("browser report target does not match evidence source_url")
    reduced = browser.get("reduced_motion")
    if (not isinstance(reduced, dict) or reduced.get("reduced_motion") is not True
            or reduced.get("animations") != 0):
        raise QualityError("reduced-motion behavior was not verified or animations remain active")
    blockers = [x for x in violations if isinstance(x, dict) and x.get("impact") in ("critical", "serious")]
    if blockers:
        raise QualityError("axe reports serious or critical WCAG violations")
    passes = accessibility.get("passes")
    if not isinstance(passes, list) or not passes:
        raise QualityError("axe report contains no passing checks")
    pass_viewports = {
        item.get("viewport") for item in passes
        if isinstance(item, dict) and type(item.get("viewport")) is int
    }
    if pass_viewports != set(DEFAULT_VIEWPORTS):
        raise QualityError("axe report has no passing checks at every required viewport")
    review = document.get("review")
    if require_review:
        if not isinstance(review, dict) or review.get("reviewed") is not True:
            raise QualityError("independent visual review missing")
        if review.get("reviewed_sha") != head or not isinstance(review.get("reviewer"), str) or not review["reviewer"].strip():
            raise QualityError("visual review is not bound to the tested SHA")
        if not SHA40.fullmatch(str(review.get("reviewed_sha", ""))):
            raise QualityError("visual review must identify an exact Git commit SHA")
        if review.get("verdict") != "approved" or review.get("reference_match") != "pass":
            raise QualityError("visual review or reference alignment did not pass")
        if not isinstance(review.get("notes"), str) or len(review["notes"].strip()) < 20:
            raise QualityError("visual review needs substantive notes")
    return {"status": "evidence-validated", "head_sha": head, "viewports": list(DEFAULT_VIEWPORTS),
            "screenshots": len(screenshots), "artifacts": len(artifacts), "axe_blockers": len(blockers),
            "review": "record-validated" if require_review else "not-required-for-fixture"}




def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    plan=sub.add_parser("plan");plan.add_argument("--profile",choices=("web","design"),default="design")
    h=sub.add_parser("html");h.add_argument("path")
    t=sub.add_parser("task");t.add_argument("path");t.add_argument("--issue");t.add_argument("--approved",action="store_true")
    v=sub.add_parser("evidence");v.add_argument("path");v.add_argument("--expected-head-sha")
    a=p.parse_args()
    try:
        if a.command=="plan":result=quality_plan(a.profile)
        elif a.command=="html":
            result=inspect_html(context.confined_file(ROOT,a.path).read_text(encoding="utf-8"))
        elif a.command=="task":
            result=validate_design_task(json.loads(context.confined_file(ROOT,a.path).read_text(encoding="utf-8")),a.issue,a.approved)
        elif a.command=="evidence":
            result=verify_evidence(json.loads(context.confined_file(ROOT,a.path).read_text(encoding="utf-8")),expected_head_sha=a.expected_head_sha)
        print(json.dumps(result,indent=2))
        if a.command=="html" and not result["passed"]:raise SystemExit(1)
    except (QualityError,ValueError,OSError,context.ContextError) as ex:
        print("quality: "+str(ex),file=sys.stderr);raise SystemExit(1)
if __name__=="__main__":main()
