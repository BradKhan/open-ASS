#!/usr/bin/env python3
"""Plan an opt-in, local-only mcpfs projection. Never mounts or executes."""
import argparse
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def plan(mountpoint, binary, root=ROOT):
    mountpoint = Path(mountpoint)
    binary = Path(binary)
    if not mountpoint.is_absolute() or not binary.is_absolute():
        raise ValueError("mountpoint and binary must be absolute paths")
    if mountpoint.resolve() != mountpoint or binary.resolve() != binary:
        raise ValueError("use canonical paths without symlinks or traversal")
    if not mountpoint.is_dir() or any(mountpoint.iterdir()):
        raise ValueError("mountpoint must be an existing empty directory")
    mode = mountpoint.stat()
    if not hasattr(os, "geteuid") or mode.st_uid != os.geteuid() or mode.st_mode & 0o077:
        raise ValueError("mountpoint must be owned by caller and private (0700)")
    lock = json.loads((root / "integrations/mcpfs.lock.json").read_text())
    server = root.resolve() / "scripts/mcp_server.py"
    checks = {
        "linux": sys.platform.startswith("linux"),
        "fuse_device": Path("/dev/fuse").exists(),
        "fuse_access": os.access("/dev/fuse", os.R_OK | os.W_OK),
        "fusermount3": bool(shutil.which("fusermount3")),
        "bash": bool(shutil.which("bash")),
        "binary_executable": binary.is_file() and os.access(binary, os.X_OK),
        "local_server": server.is_file(),
    }
    return {
        "status": "experimental-unverified",
        "source": lock["source"],
        "revision": lock["revision"],
        "preflight_passed": all(checks.values()),
        "checks": checks,
        "binary_provenance_verified": False,
        "mount_argv": [str(binary), "mount", "stdio://", str(mountpoint),
                       "--", sys.executable, str(server)],
        "unmount_argv": ["fusermount3", "-u", "--", str(mountpoint)],
        "fallback": ["native MCP stdio", "Open ASS CLI", "authorized repository file reads"],
        "execution_performed": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["plan"])
    parser.add_argument("--mountpoint", required=True)
    parser.add_argument("--binary", required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(plan(args.mountpoint, args.binary), indent=2))
    except (OSError, ValueError) as exc:
        parser.exit(2, str(exc) + "\n")


if __name__ == "__main__":
    main()
