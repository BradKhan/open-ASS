#!/usr/bin/env python3
"""Responsive Chromium + axe evidence capture bound to an exact Git revision.

This captures a supplied local HTML file or an already-running application URL.
It never starts or executes the application itself.
"""
import argparse
import http.server
import hashlib
import json
import re
import struct
import subprocess
import sys
import threading
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PNG = b"\x89PNG\r\n\x1a\n"
DEFAULT_VIEWPORTS = (320, 390, 768, 1024, 1440)
VIEWPORT_HEIGHTS = {320: 844, 390: 844, 768: 1024, 1024: 768, 1440: 900}


def safe_url(value):
    try:
        parts = urllib.parse.urlsplit(value)
        if parts.scheme == "file":
            return "file://<local-file>"
        host = parts.hostname or ""
        if parts.port:
            host += ":" + str(parts.port)
        return urllib.parse.urlunsplit((parts.scheme, host, parts.path, "", ""))
    except (ValueError, TypeError):
        return "<unavailable>"


class BrowserError(ValueError):
    pass


def png_dimensions(raw):
    if not raw.startswith(PNG) or len(raw) < 24:
        raise BrowserError("browser did not produce a valid PNG screenshot")
    return struct.unpack(">II", raw[16:24])


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def safe_project_root(value):
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    current = Path(candidate.anchor)
    for part in candidate.parts[1:]:
        current = current / part
        if current.is_symlink():
            raise BrowserError("project root contains a symlink: " + str(current))
    try:
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise BrowserError("project root does not exist: " + str(candidate)) from exc
    if not resolved.is_dir():
        raise BrowserError("project root must be a directory")
    return resolved


def resolve_project_root(value=None):
    root = safe_project_root(value if value is not None else Path.cwd())
    result = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"], cwd=root,
        capture_output=True, text=True, check=False
    )
    if result.returncode or Path(result.stdout.strip()).resolve() != root:
        raise BrowserError("project root must be the top level of a Git working tree")
    return root


def confined_path(value, root=ROOT):
    root = safe_project_root(root)
    path = Path(value)
    if path.is_absolute():
        try:
            relative = path.relative_to(root)
        except ValueError as exc:
            raise BrowserError("path must be inside the selected project") from exc
    else:
        relative = path
    if any(part in ("", ".", "..") for part in relative.parts):
        raise BrowserError("unsafe project-relative path")
    candidate = root
    for part in relative.parts:
        candidate = candidate / part
        if candidate.is_symlink():
            raise BrowserError("refusing symlinked project path: " + str(candidate))
    resolved = candidate.resolve()
    if not resolved.is_relative_to(root):
        raise BrowserError("path escapes the selected project")
    return resolved


def _local_server(html, root=ROOT):
    try:
        resolved = confined_path(html, root)
    except BrowserError as exc:
        raise BrowserError("local HTML source must be inside the repository's selected project: " + str(exc)) from exc
    if not resolved.is_file():
        raise BrowserError("missing local HTML source")
    payload = resolved.read_bytes()
    filename = resolved.name

    class SingleFileHandler(http.server.BaseHTTPRequestHandler):
        def _respond(self, include_body):
            requested = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path)
            if requested != "/" + filename:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            if include_body:
                self.wfile.write(payload)

        def do_GET(self):
            self._respond(True)

        def do_HEAD(self):
            self._respond(False)

        def log_message(self, format_string, *args):
            return

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), SingleFileHandler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    target = "http://127.0.0.1:" + str(server.server_port) + "/" + urllib.parse.quote(resolved.name)
    return server, thread, target


def probe(source, axe, out, head_sha, viewports=DEFAULT_VIEWPORTS, task_id="manual", root=ROOT):
    root = resolve_project_root(root)
    if not re.fullmatch(r"[a-f0-9]{40}", str(head_sha)):
        raise BrowserError("requires exact Git revision")
    current = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=False)
    if current.returncode or current.stdout.strip() != head_sha:
        raise BrowserError("capture SHA must equal the current checked-out Git HEAD")
    if not isinstance(viewports, (tuple, list)) or tuple(viewports) != DEFAULT_VIEWPORTS:
        raise BrowserError("required viewports are 320, 390, 768, 1024 and 1440")
    axe = confined_path(axe, root)
    if not axe.is_file():
        raise BrowserError("missing pinned local axe-core script")
    if not isinstance(task_id, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,80}", task_id):
        raise BrowserError("invalid task ID")
    raw_source = str(source)
    local_html = None
    parsed_source = urllib.parse.urlsplit(raw_source)
    if parsed_source.scheme:
        if parsed_source.scheme not in ("http", "https") or not parsed_source.hostname:
            raise BrowserError("preview URL must use HTTP or HTTPS and include a hostname")
        if parsed_source.username or parsed_source.password:
            raise BrowserError("preview URL must not embed credentials")
        try:
            parsed_source.port
        except ValueError as exc:
            raise BrowserError("preview URL has an invalid port") from exc
        target = raw_source
    else:
        local_html = confined_path(raw_source, root)
        target = None
    out = confined_path(out, root)
    out.mkdir(parents=True, exist_ok=True)
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise BrowserError("run openass design install-runtime") from exc

    server = thread = None
    if local_html is not None:
        server, thread, target = _local_server(local_html, root=root)

    console_errors, page_errors, failed_requests, failed_responses = [], [], [], []
    checks, screenshots, violations, passes, incomplete = [], [], [], [], []
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(
                viewport={"width": 320, "height": VIEWPORT_HEIGHTS[320]},
                device_scale_factor=1, reduced_motion="no-preference"
            )
            page = context.new_page()
            page.on("console", lambda message: console_errors.append(message.text[:1000])
                    if message.type == "error" else None)
            page.on("pageerror", lambda error: page_errors.append(str(error)[:1000]))
            page.on("requestfailed", lambda request: failed_requests.append({
                "url": safe_url(request.url), "failure": (request.failure or "")[:300]
            }))
            page.on("response", lambda response: failed_responses.append({
                "url": safe_url(response.url), "status": response.status
            }) if response.status >= 400 else None)
            try:
                page.goto(target, wait_until="networkidle", timeout=60000)
                page.add_script_tag(path=str(axe.resolve()))
                page.evaluate("document.fonts.ready.then(() => true)")
                for width in DEFAULT_VIEWPORTS:
                    height = VIEWPORT_HEIGHTS[width]
                    page.set_viewport_size({"width": width, "height": height})
                    page.evaluate("window.scrollTo(0, 0)")
                    page.wait_for_timeout(250)
                    # Trigger lazy-loaded media, then wait for image decode and fonts.
                    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    page.wait_for_timeout(300)
                    page.evaluate("""async () => {
                      await document.fonts.ready;
                      await Promise.all([...document.images].map(i => i.decode().catch(() => null)));
                    }""")
                    page.evaluate("window.scrollTo(0, 0)")
                    page.wait_for_timeout(100)
                    metrics = page.evaluate("""() => {
                      const doc = document.documentElement, body = document.body;
                      const images = [...document.images].map(i => ({
                        src: i.currentSrc || i.src, complete: i.complete,
                        naturalWidth: i.naturalWidth, naturalHeight: i.naturalHeight
                      }));
                      const fonts = [...document.fonts].map(f => ({
                        family: f.family, weight: f.weight, style: f.style, status: f.status
                      }));
                      const documentWidth = Math.max(doc.scrollWidth, body ? body.scrollWidth : 0);
                      return {
                        title: document.title,
                        h1_count: document.querySelectorAll('h1').length,
                        viewport: window.innerWidth,
                        viewport_height: window.innerHeight,
                        document_width: documentWidth,
                        horizontal_overflow: documentWidth > window.innerWidth + 1,
                        broken_images: images.filter(i => !i.complete || i.naturalWidth === 0).length,
                        images,
                        font_errors: fonts.filter(f => f.status === 'error').length,
                        font_status: document.fonts.status,
                        fonts,
                        document_height: Math.max(doc.scrollHeight, body ? body.scrollHeight : 0)
                      };
                    }""")
                    metrics["viewport"] = width
                    metrics["viewport_height"] = height
                    metrics["console_error_count"] = len(console_errors)
                    metrics["page_error_count"] = len(page_errors)
                    metrics["failed_request_count"] = len(failed_requests)
                    checks.append(metrics)
                    axe_result = page.evaluate("""async () => {
                      const r = await axe.run(document, {runOnly: {type: 'tag', values: [
                        'wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa'
                      ]}});
                      return {
                        violations: r.violations.map(v => ({
                          id: v.id, impact: v.impact, help: v.help,
                          helpUrl: v.helpUrl, nodes: v.nodes.length
                        })),
                        passes: r.passes.map(v => v.id),
                        incomplete: r.incomplete.map(v => v.id)
                      };
                    }""")
                    violations.extend(dict(item, viewport=width) for item in axe_result["violations"])
                    passes.extend(dict(id=item, viewport=width) for item in axe_result["passes"])
                    incomplete.extend(dict(id=item, viewport=width) for item in axe_result["incomplete"])
                    image_name = f"viewport-{width}.png"
                    image_path = out / image_name
                    page.screenshot(path=str(image_path), full_page=True, animations="disabled")
                    raw = image_path.read_bytes()
                    image_width, image_height = png_dimensions(raw)
                    if image_width != width or image_height < height:
                        raise BrowserError("captured screenshot dimensions differ from requested viewport")
                    screenshots.append({
                        "kind": "screenshot", "viewport": width, "width": image_width,
                        "height": image_height, "viewport_height": height,
                        "path": image_path.relative_to(root).as_posix(),
                        "sha256": hashlib.sha256(raw).hexdigest()
                    })
                page.emulate_media(reduced_motion="reduce")
                page.set_viewport_size({"width": 1440, "height": VIEWPORT_HEIGHTS[1440]})
                page.wait_for_timeout(150)
                reduced = page.evaluate("""() => ({
                  reduced_motion: matchMedia('(prefers-reduced-motion: reduce)').matches,
                  title: document.title,
                  animations: [...document.getAnimations()].filter(a => a.playState === 'running').length
                })""")
            finally:
                browser.close()
    finally:
        if server is not None:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    blockers = [v for v in violations if v.get("impact") in ("critical", "serious")]
    browser_passed = bool(checks) and all(
        x.get("title") and x.get("h1_count") == 1
        and x.get("horizontal_overflow") is False and x.get("broken_images") == 0
        and x.get("font_errors") == 0
        for x in checks
    ) and not page_errors and not failed_requests and not failed_responses
    browser_report = {
        "passed": browser_passed, "target": safe_url(target), "checks": checks,
        "console_errors": console_errors, "page_errors": page_errors,
        "failed_requests": failed_requests, "failed_responses": failed_responses, "reduced_motion": reduced,
        "notes": "Console errors are reported for review. Page errors, failed requests, failed responses, overflow, broken images and font errors block."
    }
    accessibility_report = {
        "violations": violations, "passes": passes, "incomplete": incomplete,
        "blockers": len(blockers), "viewport_coverage": list(DEFAULT_VIEWPORTS),
        "standard": "WCAG 2.2 AA axe-core tags"
    }
    browser_path, axe_path = out / "browser.json", out / "accessibility.json"
    write_json(browser_path, browser_report)
    write_json(axe_path, accessibility_report)
    artifacts = [
        {"kind": "browser", "path": browser_path.relative_to(root).as_posix(),
         "sha256": hashlib.sha256(browser_path.read_bytes()).hexdigest()},
        {"kind": "accessibility", "path": axe_path.relative_to(root).as_posix(),
         "sha256": hashlib.sha256(axe_path.read_bytes()).hexdigest()},
        *screenshots
    ]
    test_exit = 0 if browser_passed and not blockers else 1
    manifest = {
        "version": 1, "task_id": task_id, "head_sha": head_sha, "test_exit": test_exit,
        "source_url": safe_url(target), "viewports": list(DEFAULT_VIEWPORTS), "artifacts": artifacts,
        "review": {
            "reviewed": False, "reviewer": "", "reviewed_sha": "",
            "verdict": "pending", "reference_match": "not-reviewed",
            "notes": "Browser capture does not constitute visual or independent review."
        }
    }
    manifest_path = out / "manifest.json"
    write_json(manifest_path, manifest)
    return {"browser": browser_report, "accessibility": accessibility_report,
            "manifest": manifest_path.relative_to(root).as_posix()}




def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project-root", type=Path, default=None)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--html", type=Path)
    source.add_argument("--url")
    p.add_argument("--axe-js", type=Path, required=True)
    p.add_argument("--out", type=Path, default=None)
    p.add_argument("--head-sha", required=True)
    p.add_argument("--task-id", default="manual")
    p.add_argument("--viewports", default="320,390,768,1024,1440")
    a = p.parse_args()
    try:
        viewports = tuple(int(x) for x in a.viewports.split(","))
        if viewports != DEFAULT_VIEWPORTS:
            raise BrowserError("required viewports are 320,390,768,1024,1440")
        target_root = resolve_project_root(a.project_root)
        report = probe(
            a.html if a.html else a.url, a.axe_js,
            a.out if a.out is not None else target_root / ".openass/quality",
            a.head_sha, viewports=viewports, task_id=a.task_id, root=target_root
        )
        print(json.dumps(report, indent=2))
        if not report["browser"]["passed"] or report["accessibility"]["blockers"]:
            raise SystemExit(1)
    except (BrowserError, ValueError, OSError) as exc:
        print("browser-probe: " + str(exc), file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
