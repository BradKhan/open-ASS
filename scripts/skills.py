#!/usr/bin/env python3
"""Pinned Agent Skill registry and inert source-bundle installer for Open ASS.

Installs reviewed instructions, references, data and runtime source from exact Git commits.
Every file is Git-blob and SHA-256 verified, written non-executable, and never run at install time.
Existing or modified skill folders are not overwritten.
"""
import argparse
import base64
import fnmatch
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
import urllib.parse
import urllib.request
from urllib.error import HTTPError, URLError
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
CATALOG = "integrations/skills.lock.json"
ALLOWED_EXT = {".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".mjs", ".js", ".cjs", ".py", ".css", ".scss", ".html", ".csv", ".svg", ".glsl", ".vert", ".frag", ".xml", ".ts", ".tsx", ".jsx", ".sh", ".cmd", ".ini", ".sql", ".graphql", ".gql", ".mdx", ".rst", ".png", ".jpg", ".jpeg", ".webp"}
ALLOWED_NAMES = {"impeccable", "VERSION"}
LICENSE_NAMES = {"LICENSE", "LICENSE.txt", "LICENSE.md", "COPYING", "COPYING.txt",
                 "COPYING.md", "NOTICE", "NOTICE.txt", "NOTICE.md"}
MAX_FILES = 2200
MAX_FILE = 8_000_000
MAX_SKILL = 48_000_000
BINARY_EXT = {".png", ".jpg", ".jpeg", ".webp"}
MAX_TREE = 100_000_000
SHA = re.compile(r"^[0-9a-f]{40}$")
IDENTIFIER = re.compile(r"^[a-z][a-z0-9-]{1,70}$")
REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


class SkillError(ValueError):
    pass


def check_path(name):
    if not isinstance(name, str) or not name or "\x00" in name or "\\" in name:
        raise SkillError("unsafe path")
    parts = name.split("/")
    if any(part in ("", ".", "..") for part in parts) or name.startswith("/"):
        raise SkillError("path escape: " + name)
    return PurePosixPath(name)


def load(root=ROOT):
    data = json.loads((root / CATALOG).read_text(encoding="utf-8"))
    validate(data)
    return data


def check_pattern(pattern):
    if not isinstance(pattern, str) or not pattern or pattern.startswith("/") or "\\" in pattern or "\x00" in pattern:
        raise SkillError("unsafe bundle include pattern")
    if any(part in ("", ".", "..") for part in pattern.split("/")):
        raise SkillError("unsafe bundle include pattern: " + pattern)
    return pattern


def validate(data):
    if not isinstance(data, dict) or data.get("version") != 1:
        raise SkillError("unknown skill catalog version")
    entries, profiles = data.get("skills"), data.get("profiles")
    if not isinstance(entries, list) or not entries:
        raise SkillError("empty skill catalog")
    if not isinstance(profiles, dict) or not profiles:
        raise SkillError("missing skill profiles")
    ids = set()
    for record in entries:
        if not isinstance(record, dict) or not {"id", "source", "revision", "directory", "license", "description"} <= record.keys():
            raise SkillError("invalid skill record")
        sid = record["id"]
        if not isinstance(sid, str) or not IDENTIFIER.fullmatch(sid) or sid in ids:
            raise SkillError("duplicate or invalid skill ID")
        ids.add(sid)
        if (not isinstance(record.get("source"), str) or not REPO.fullmatch(record["source"])
                or not isinstance(record.get("revision"), str) or not SHA.fullmatch(record["revision"])):
            raise SkillError("skill source must have a repository and full commit SHA: " + sid)
        if not isinstance(record.get("directory"), str):
            raise SkillError("invalid skill directory: " + sid)
        if record["directory"] != ".":
            check_path(record["directory"])
        if not isinstance(record["description"], str) or not record["description"].strip():
            raise SkillError("missing skill description")
        if not isinstance(record["license"], str) or not record["license"].strip():
            raise SkillError("missing license information")
        bundle = record.get("bundle")
        if bundle is not None:
            if not isinstance(bundle, dict) or set(bundle) != {"sources"}:
                raise SkillError("bundle must contain only an explicit sources list: " + sid)
            sources = bundle.get("sources")
            if not isinstance(sources, list) or not sources:
                raise SkillError("bundle sources missing: " + sid)
            has_root_entrypoint = False
            for source in sources:
                if not isinstance(source, dict) or set(source) - {"directory", "include", "destination"} or not {"directory", "include"} <= source.keys():
                    raise SkillError("invalid bundle source: " + sid)
                directory = source["directory"]
                if directory != ".":
                    check_path(directory)
                destination = source.get("destination", ".")
                if destination not in ("", "."):
                    check_path(destination)
                patterns = source["include"]
                if not isinstance(patterns, list) or not patterns or any(not isinstance(p, str) for p in patterns) or len(patterns) != len(set(patterns)):
                    raise SkillError("bundle include patterns missing or duplicated: " + sid)
                for pattern in patterns:
                    check_pattern(pattern)
                    if pattern == "SKILL.md" and destination in ("", "."):
                        has_root_entrypoint = True
            if not has_root_entrypoint:
                raise SkillError("bundle must explicitly place SKILL.md at its root: " + sid)
    for name, included in profiles.items():
        if not IDENTIFIER.fullmatch(name) or not isinstance(included, list) or not included:
            raise SkillError("invalid profile")
        if (any(not isinstance(item, str) for item in included)
                or len(included) != len(set(included)) or any(item not in ids for item in included)):
            raise SkillError("unknown or duplicate skill in profile: " + name)
    return True


def selected(catalog, profiles=(), skills=()):
    names = set(skills)
    for profile in profiles:
        if profile not in catalog["profiles"]:
            raise SkillError("unknown profile: " + profile)
        names.update(catalog["profiles"][profile])
    if not names:
        raise SkillError("select at least one profile or skill")
    records = {rec["id"]: rec for rec in catalog["skills"]}
    for name in names:
        if name not in records:
            raise SkillError("unknown skill: " + name)
    return [records[name] for name in sorted(names)]


def fetch_bytes(url, limit):
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in ("api.github.com", "raw.githubusercontent.com", "github.com"):
        raise SkillError("unapproved download host")
    headers = {"User-Agent": "open-ass-pinned-skills/1", "Accept": "application/vnd.github+json"}
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if parsed.hostname == "api.github.com" and token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, headers=headers)
    class StrictRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, request, fp, code, msg, headers, newurl):
            destination = urllib.parse.urlparse(newurl)
            if destination.scheme != "https" or destination.hostname not in ("api.github.com", "raw.githubusercontent.com", "github.com"):
                raise SkillError("unsafe download redirect")
            redirected = super().redirect_request(request, fp, code, msg, headers, newurl)
            if redirected is not None and destination.hostname != "api.github.com":
                redirected.remove_header("Authorization")
                redirected.unredirected_hdrs.pop("Authorization", None)
            return redirected
    opener = urllib.request.build_opener(StrictRedirect)
    try:
        with opener.open(req, timeout=25) as res:
            data = res.read(limit + 1)
    except HTTPError as exc:
        raise SkillError("HTTP " + str(exc.code) + " fetching pinned source: " + url) from exc
    except URLError as exc:
        raise SkillError("network error fetching pinned source: " + url + " (" + str(exc.reason) + ")") from exc
    if len(data) > limit:
        raise SkillError("download exceeds size limit")
    return data


def blob_sha(content):
    return hashlib.sha1(b"blob " + str(len(content)).encode() + b"\0" + content).hexdigest()


def github_url(record):
    return "https://api.github.com/repos/" + record["source"] + "/git/trees/" + record["revision"] + "?recursive=1"


def raw_url(record, path):
    pieces = [urllib.parse.quote(x, safe="") for x in path.split("/")]
    return "https://raw.githubusercontent.com/" + record["source"] + "/" + record["revision"] + "/" + "/".join(pieces)


def github_raw_url(record, path):
    pieces = [urllib.parse.quote(x, safe="") for x in path.split("/")]
    return "https://github.com/" + record["source"] + "/raw/" + record["revision"] + "/" + "/".join(pieces)


def blob_url(record, expected):
    return "https://api.github.com/repos/" + record["source"] + "/git/blobs/" + expected


def fetch_pinned_blob(record, path, expected, limit, fetch):
    """Fetch a pinned blob with two raw hosts before the rate-limited Git object API."""
    try:
        payload = fetch(raw_url(record, path), limit)
    except SkillError as raw_error:
        if "HTTP 404" not in str(raw_error):
            raise
        try:
            payload = fetch(github_raw_url(record, path), limit)
        except SkillError as mirror_error:
            if "HTTP 404" not in str(mirror_error):
                raise
            response = fetch(blob_url(record, expected), (limit * 2) + 4096)
            try:
                envelope = json.loads(response)
            except (ValueError, TypeError) as decode_error:
                raise SkillError("Git blob API returned invalid JSON: " + path) from decode_error
            if (not isinstance(envelope, dict) or envelope.get("sha") != expected
                    or envelope.get("encoding") != "base64"
                    or not isinstance(envelope.get("content"), str)):
                raise SkillError("Git blob API returned unexpected provenance: " + path)
            try:
                payload = base64.b64decode("".join(envelope["content"].split()), validate=True)
            except (ValueError, TypeError) as decode_error:
                raise SkillError("Git blob API returned invalid base64 content: " + path) from decode_error
    if len(payload) > limit:
        raise SkillError("download exceeds size limit: " + path)
    if blob_sha(payload) != expected:
        raise SkillError("download failed Git blob verification: " + path)
    return payload


def remote_files(record, fetch, cache):
    """Resolve an explicit, pinned bundle into a bounded list of non-executable text and media files.

    Upstream executable-mode files are installed as ordinary 0644 data. Nothing
    in this function or install() executes a downloaded file.
    """
    source_key = (record["source"], record["revision"])
    if source_key not in cache:
        tree = json.loads(fetch(github_url(record), MAX_TREE))
        if tree.get("truncated") or not isinstance(tree.get("tree"), list):
            raise SkillError("missing or truncated upstream tree: " + record["source"])
        cache[source_key] = tree["tree"]

    bundle = record.get("bundle")
    found = []
    destinations = set()

    def add_entry(path, relative, entry, allow_runtime):
        check_path(relative)
        if entry.get("type") != "blob":
            raise SkillError("bundle selected a non-regular upstream entry: " + path)
        mode = entry.get("mode")
        if mode not in (("100644", "100755") if allow_runtime else ("100644",)):
            raise SkillError("bundle selected a symlink, submodule or unsupported mode: " + path)
        suffix = Path(relative).suffix.lower()
        basename = Path(relative).name
        is_license = basename in LICENSE_NAMES
        if suffix not in ALLOWED_EXT and basename not in ALLOWED_NAMES and not is_license:
            raise SkillError("bundle selected an unapproved file type: " + path)
        expected = entry.get("sha", "")
        if not SHA.fullmatch(str(expected)):
            raise SkillError("upstream blob lacks a Git SHA: " + path)
        size = entry.get("size")
        if not isinstance(size, int) or size < 0 or size > MAX_FILE:
            raise SkillError("upstream file exceeds size limit: " + path)
        if relative in destinations:
            raise SkillError("bundle destination collision: " + relative)
        destinations.add(relative)
        found.append((path, relative, expected, size, mode))

    if bundle:
        for source in bundle["sources"]:
            directory = source["directory"]
            prefix = "" if directory == "." else directory.rstrip("/") + "/"
            destination = source.get("destination", ".")
            destination_prefix = "" if destination in ("", ".") else destination.rstrip("/") + "/"
            for entry in cache[source_key]:
                path = entry.get("path", "")
                if not isinstance(path, str) or not path.startswith(prefix):
                    continue
                relative_source = path[len(prefix):]
                if not relative_source:
                    continue
                if not any(fnmatch.fnmatchcase(relative_source, pattern) for pattern in source["include"]):
                    continue
                if entry.get("type") == "tree":
                    continue
                add_entry(path, destination_prefix + relative_source, entry, True)
        if not any(destination == "SKILL.md" for _, destination, _, _, _ in found):
            raise SkillError("bundle entrypoint missing at bundle root: " + record["id"])
    else:
        prefix = "" if record["directory"] == "." else record["directory"].rstrip("/") + "/"
        for entry in cache[source_key]:
            path = entry.get("path", "")
            if not isinstance(path, str) or not path.startswith(prefix):
                continue
            relative = path[len(prefix):]
            if not relative or ("/" in relative and record["directory"] == "."):
                continue
            first = relative.split("/", 1)[0]
            is_license = "/" not in relative and relative in LICENSE_NAMES
            if relative != "SKILL.md" and not is_license and (
                "/" not in relative or first not in ("reference", "references", "rules", "agents", "examples")
            ):
                continue
            if entry.get("type") != "blob":
                continue
            add_entry(path, relative, entry, False)
        if not any(destination == "SKILL.md" for _, destination, _, _, _ in found):
            raise SkillError("skill entrypoint missing: " + record["id"])

    if len(found) > MAX_FILES or sum(item[3] for item in found) > MAX_SKILL:
        raise SkillError("skill bundle exceeds size limits: " + record["id"])
    return sorted(found, key=lambda item: item[1])


def inspect_skill(content, skill_id):
    """Validate portable Agent Skills entrypoint metadata, not arbitrary YAML."""
    try:
        doc = content.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SkillError("SKILL.md is not UTF-8") from exc
    if not doc.startswith("---\n"):
        raise SkillError("missing skill metadata: " + skill_id)
    closing = re.search(r"(?m)^---\s*$", doc[4:])
    if not closing:
        raise SkillError("unclosed YAML frontmatter: " + skill_id)
    header = doc[4:4 + closing.start()]
    body = doc[4 + closing.end():]
    if not body.strip():
        raise SkillError("empty skill instructions: " + skill_id)
    names = re.findall(r"^name:\s*['\"]?([a-z][a-z0-9-]*)['\"]?\s*$", header, re.M)
    if names != [skill_id] or len(skill_id) > 64 or skill_id.endswith("-"):
        raise SkillError("invalid upstream skill name: " + skill_id)
    descriptions = re.findall(r"^description:\s*(.*)$", header, re.M)
    if len(descriptions) != 1:
        raise SkillError("description missing or repeated in " + skill_id)
    description = descriptions[0].strip().strip("'\"")
    if description in ("|", ">", "|-", ">-", "|+", ">+"):
        line = header.splitlines()
        index = next(i for i, item in enumerate(line) if item.startswith("description:"))
        continuation = []
        for item in line[index + 1:]:
            if not item.startswith((" ", "\t")):
                break
            continuation.append(item.strip())
        description = " ".join(continuation)
    if not description or len(description) > 1024:
        raise SkillError("invalid skill description length: " + skill_id)
    return True


def project_path(root, relative, label):
    original = Path(root)
    if original.is_symlink():
        raise SkillError(label + " project root is a symlink")
    root = original.resolve()
    path = Path(relative)
    if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
        raise SkillError(label + " path must be confined to the project")
    target = root
    for part in path.parts:
        target = target / part
        if target.is_symlink():
            raise SkillError(label + " directory escapes repository or is a symlink: " + str(target))
    if not target.resolve().is_relative_to(root):
        raise SkillError(label + " path escapes the project")
    return target


def resolve_project_root(value):
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    current = Path(candidate.anchor)
    for part in candidate.parts[1:]:
        current = current / part
        if current.is_symlink():
            raise SkillError("project root contains a symlink: " + str(current))
    try:
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise SkillError("project root does not exist: " + str(candidate)) from exc
    if not resolved.is_dir():
        raise SkillError("project root must be a directory")
    result = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"], cwd=resolved,
        capture_output=True, text=True, check=False
    )
    if result.returncode or Path(result.stdout.strip()).resolve() != resolved:
        raise SkillError("project root must be the top level of a Git working tree")
    return resolved


def source_map_matches(bundle, source_path, destination_path):
    """Confirm an installed path is produced by an explicit pinned bundle mapping."""
    for source in bundle.get("sources", []):
        directory = source["directory"]
        prefix = "" if directory == "." else directory.rstrip("/") + "/"
        if not source_path.startswith(prefix):
            continue
        relative_source = source_path[len(prefix):]
        if not relative_source:
            continue
        if not any(fnmatch.fnmatchcase(relative_source, pattern) for pattern in source["include"]):
            continue
        destination = source.get("destination", ".")
        destination_prefix = "" if destination in ("", ".") else destination.rstrip("/") + "/"
        if destination_prefix + relative_source == destination_path:
            return True
    return False


def audit(root=ROOT, catalog_root=None):
    """Audit target-project installations against the framework's pinned catalog."""
    root = Path(root).resolve()
    manifest = load(catalog_root if catalog_root is not None else root)
    current = {rec["id"]: rec for rec in manifest["skills"]}
    base = project_path(root, ".agents/skills", "skill audit")
    results = []
    if not base.exists():
        return results
    for folder in sorted(base.iterdir()):
        if not folder.is_dir():
            continue
        stamp = folder / ".open-ass-source.json"
        if not stamp.exists():
            continue  # First-party skills are not managed or overwritten by the installer.
        record = json.loads(stamp.read_text(encoding="utf-8"))
        if record.get("id") != folder.name or not SHA.fullmatch(str(record.get("revision", ""))):
            raise SkillError("invalid installed skill provenance: " + folder.name)
        matching = current.get(folder.name)
        if matching is None or any(record.get(field) != matching[field] for field in ("source", "revision", "directory")):
            raise SkillError("installed skill does not match pinned catalog: " + folder.name)
        bundle = matching.get("bundle")
        bundle_digest = hashlib.sha256(json.dumps(bundle, sort_keys=True).encode()).hexdigest() if bundle else None
        if record.get("bundle_sha256") != bundle_digest:
            raise SkillError("installed bundle scope does not match pinned catalog: " + folder.name)
        files = record.get("files")
        source_files = record.get("source_files")
        git_blobs = record.get("git_blobs")
        source_modes = record.get("source_modes")
        if not isinstance(files, dict) or "SKILL.md" not in files:
            raise SkillError("invalid installed skill file registry: " + folder.name)
        if bundle is not None or any(x is not None for x in (source_files, git_blobs, source_modes)):
            for mapping in (source_files, git_blobs, source_modes):
                if not isinstance(mapping, dict) or set(mapping) != set(files):
                    raise SkillError("installed source provenance is incomplete: " + folder.name)
            if any(not SHA.fullmatch(str(x)) for x in git_blobs.values()):
                raise SkillError("installed Git blob provenance is invalid: " + folder.name)
            if any(x not in ("100644", "100755") for x in source_modes.values()):
                raise SkillError("installed source mode provenance is invalid: " + folder.name)
            if bundle is not None:
                for local_path, upstream_path in source_files.items():
                    check_path(upstream_path)
                    if not source_map_matches(bundle, upstream_path, local_path):
                        raise SkillError("installed source map drift: " + folder.name + "/" + local_path)
        else:
            # Legacy instruction-only installs remain auditable by local SHA-256,
            # but are not accepted as complete bundles for a newly pinned bundle.
            source_files = git_blobs = source_modes = None
        actual = set()
        for actual_file in folder.rglob("*"):
            if actual_file.is_symlink():
                raise SkillError("symlink inside installed skill: " + str(actual_file))
            if actual_file.is_file():
                actual.add(actual_file.relative_to(folder).as_posix())
        if actual != set(files) | {".open-ass-source.json"}:
            raise SkillError("untracked or missing file inside managed skill: " + folder.name)
        for path, digest in files.items():
            check_path(path)
            target = (folder / path).resolve()
            if not target.is_relative_to(folder.resolve()) or not target.is_file():
                raise SkillError("installed file missing or unsafe: " + folder.name + "/" + path)
            if target.stat().st_mode & 0o111:
                raise SkillError("installed skill data must not be executable: " + folder.name + "/" + path)
            payload = target.read_bytes()
            if hashlib.sha256(payload).hexdigest() != digest:
                raise SkillError("installed skill modified: " + folder.name + "/" + path)
            if git_blobs is not None and blob_sha(payload) != git_blobs[path]:
                raise SkillError("installed upstream Git blob no longer matches: " + folder.name + "/" + path)
        results.append(folder.name)
    return results


def install(records, root=ROOT, fetch=fetch_bytes, catalog_root=None):
    """Install framework-pinned skills into a separate target project."""
    root = Path(root).resolve()
    dest = project_path(root, ".agents/skills", "skill install")
    dest.mkdir(parents=True, exist_ok=True)
    installed = set(audit(root, catalog_root=catalog_root))
    adopt = set()
    for rec in records:
        target = dest / rec["id"]
        if target.exists() and rec["id"] not in installed:
            if target.is_symlink() or not target.is_dir():
                raise SkillError("existing unmanaged skill path: " + rec["id"])
            adopt.add(rec["id"])
        if rec["id"] in installed:
            raise SkillError("skill already installed; remove manually to change pinned version: " + rec["id"])
    cache = {}
    with tempfile.TemporaryDirectory(prefix=".open-ass-stage-", dir=dest) as temp:
        staging = Path(temp)
        for rec in records:
            rows = remote_files(rec, fetch, cache)
            folder = staging / rec["id"]
            folder.mkdir()
            hashes, source_files, git_blobs, source_modes = {}, {}, {}, {}
            def download(row):
                source, relative, expected, size, mode = row
                payload = fetch_pinned_blob(rec, source, expected, MAX_FILE, fetch)
                if len(payload) != size:
                    raise SkillError("download failed size verification: " + source)
                if Path(relative).suffix.lower() not in BINARY_EXT:
                    try:
                        decoded = payload.decode("utf-8")
                    except UnicodeDecodeError as exc:
                        raise SkillError("selected runtime asset is not UTF-8 text: " + source) from exc
                    if "\x00" in decoded:
                        raise SkillError("selected runtime asset contains binary NUL bytes: " + source)
                if relative == "SKILL.md":
                    inspect_skill(payload, rec["id"])
                return row, payload

            # Bounded parallel downloads keep large, fully pinned source bundles practical.
            with ThreadPoolExecutor(max_workers=4) as executor:
                futures = [executor.submit(download, row) for row in rows]
                try:
                    for future in as_completed(futures):
                        (source, relative, expected, size, mode), payload = future.result()
                        path = folder / relative
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_bytes(payload)
                        path.chmod(0o644)  # Upstream executable mode is provenance only, never installed as executable.
                        hashes[relative] = hashlib.sha256(payload).hexdigest()
                        source_files[relative] = source
                        git_blobs[relative] = expected
                        source_modes[relative] = mode
                except Exception:
                    for future in futures:
                        future.cancel()
                    raise
            bundle = rec.get("bundle")
            bundle_digest = hashlib.sha256(json.dumps(bundle, sort_keys=True).encode()).hexdigest() if bundle else None
            stamp = {
                "id": rec["id"], "source": rec["source"], "revision": rec["revision"],
                "directory": rec["directory"], "license": rec["license"], "files": hashes,
                "source_files": source_files, "git_blobs": git_blobs, "source_modes": source_modes,
                "bundle_sha256": bundle_digest,
                "mode": "pinned source, reference, data and media bundle; files installed non-executable; no install-time execution"
            }
            (folder / ".open-ass-source.json").write_text(json.dumps(stamp, indent=2) + "\n", encoding="utf-8")
        # Adopt a pre-existing first-party skill only when every file exactly
        # matches the fetched pinned source. Modified or extra files are never replaced.
        adoption_stamps = {}
        for rec in records:
            if rec["id"] not in adopt:
                continue
            target = dest / rec["id"]
            actual = {}
            for item in target.rglob("*"):
                if item.is_symlink():
                    raise SkillError("symlink inside unmanaged skill: " + str(item))
                if item.is_file():
                    if item.stat().st_mode & 0o111:
                        raise SkillError("unmanaged skill data must not be executable: " + rec["id"] + "/" + item.relative_to(target).as_posix())
                    actual[item.relative_to(target).as_posix()] = item.read_bytes()
            staged = staging / rec["id"]
            expected = {
                item.relative_to(staged).as_posix(): item.read_bytes()
                for item in staged.rglob("*")
                if item.is_file() and item.name != ".open-ass-source.json"
            }
            if actual != expected:
                raise SkillError("existing unmanaged skill differs from pinned source: " + rec["id"])
            adoption_stamps[rec["id"]] = (staged / ".open-ass-source.json").read_bytes()

        # All downloads and all adoption checks complete before managed skills appear.
        for rec in records:
            target = dest / rec["id"]
            if rec["id"] in adopt:
                stamp = target / ".open-ass-source.json"
                if stamp.exists():
                    raise SkillError("unmanaged skill already contains a provenance receipt: " + rec["id"])
                stamp.write_bytes(adoption_stamps[rec["id"]])
                stamp.chmod(0o644)
                shutil.rmtree(staging / rec["id"])
            else:
                (staging / rec["id"]).rename(target)
    return [rec["id"] for rec in records]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    check_parser = sub.add_parser("check")
    check_parser.add_argument("--project-root", type=Path, default=None)
    audit_parser = sub.add_parser("audit")
    audit_parser.add_argument("--project-root", type=Path, default=None)
    for op in ("plan", "install"):
        p = sub.add_parser(op)
        p.add_argument("--profile", action="append", default=[])
        p.add_argument("--skill", action="append", default=[])
        if op == "install":
            p.add_argument("--project-root", type=Path, default=None)
    args = parser.parse_args()
    try:
        catalog = load()
        target = resolve_project_root(args.project_root) if getattr(args, "project_root", None) is not None else ROOT
        if args.cmd == "list":
            for profile, names in catalog["profiles"].items():
                print(profile + ": " + ", ".join(names))
        elif args.cmd == "check":
            names = audit(target, catalog_root=ROOT)
            print("Catalog valid; " + str(len(names)) + " managed installed skill(s) verified")
        elif args.cmd == "audit":
            print("Verified installed skills: " + ", ".join(audit(target, catalog_root=ROOT)))
        elif args.cmd == "plan":
            for rec in selected(catalog, args.profile, args.skill):
                print(rec["id"] + " <- " + rec["source"] + "@" + rec["revision"][:12] + "/" + rec["directory"])
        elif args.cmd == "install":
            names = install(selected(catalog, args.profile, args.skill), target, catalog_root=ROOT)
            print("Installed pinned skill bundles as non-executable data; runtime dependencies remain separate: " + ", ".join(names))
    except (SkillError, OSError, KeyError, TypeError, ValueError, json.JSONDecodeError, HTTPError, URLError) as exc:
        print("skills: " + str(exc), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
