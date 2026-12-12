import tempfile
import unittest
from pathlib import Path

from scripts import mcpfs_adapter


class MCPFSAdapterTests(unittest.TestCase):
    def test_plan_is_local_and_does_not_execute(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory).resolve()
            mount = base / "mount"
            mount.mkdir(mode=0o700)
            result = mcpfs_adapter.plan(mount, base / "not-installed")
            self.assertFalse(result["execution_performed"])
            self.assertFalse(result["preflight_passed"])
            self.assertFalse(result["binary_provenance_verified"])
            self.assertEqual(result["mount_argv"][1:4], ["mount", "stdio://", str(mount)])
            self.assertTrue(result["mount_argv"][-1].endswith("/scripts/mcp_server.py"))
            self.assertEqual(list(mount.iterdir()), [])

    def test_reject_nonempty_public_relative_and_symlink_mounts(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory).resolve()
            mount = base / "mount"
            mount.mkdir(mode=0o700)
            binary = base / "binary"
            with self.assertRaises(ValueError):
                mcpfs_adapter.plan("relative", binary)
            mount.chmod(0o755)
            with self.assertRaises(ValueError):
                mcpfs_adapter.plan(mount, binary)
            mount.chmod(0o700)
            alias = base / "alias"
            alias.symlink_to(mount, target_is_directory=True)
            with self.assertRaises(ValueError):
                mcpfs_adapter.plan(alias, binary)
            (mount / "occupied").touch()
            with self.assertRaises(ValueError):
                mcpfs_adapter.plan(mount, binary)
