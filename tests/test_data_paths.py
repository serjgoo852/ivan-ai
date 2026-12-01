"""Tests for stable per-user storage paths."""
import tempfile
import unittest
from pathlib import Path

from app.ivan_ai.data_paths import get_managed_data_root


class ManagedDataRootTests(unittest.TestCase):
    def test_windows_uses_local_appdata_not_application_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            local = Path(folder) / "Local"
            result = get_managed_data_root(
                environ={"LOCALAPPDATA": str(local)},
                platform_name="Windows",
                home=Path(folder) / "home",
            )
            self.assertEqual(result, local / "IvanAI")
            self.assertTrue(result.is_dir())

    def test_windows_falls_back_to_userprofile_local_appdata(self):
        with tempfile.TemporaryDirectory() as folder:
            result = get_managed_data_root(
                environ={"USERPROFILE": folder},
                platform_name="Windows",
                create=False,
            )
            self.assertEqual(result, Path(folder) / "AppData" / "Local" / "IvanAI")
            self.assertFalse(result.exists())

    def test_xdg_data_home_is_used_when_absolute(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder) / "data"
            result = get_managed_data_root(
                environ={"XDG_DATA_HOME": str(base)},
                platform_name="Linux",
                home=folder,
            )
            self.assertEqual(result, base / "IvanAI")

    def test_relative_xdg_data_home_is_ignored(self):
        with tempfile.TemporaryDirectory() as folder:
            result = get_managed_data_root(
                environ={"XDG_DATA_HOME": "relative/path"},
                platform_name="Linux",
                home=folder,
                create=False,
            )
            self.assertEqual(result, Path(folder) / ".local" / "share" / "IvanAI")

    def test_rejects_directory_traversal_in_app_name(self):
        with self.assertRaises(ValueError):
            get_managed_data_root("../outside", platform_name="Linux", create=False)

    def test_managed_root_rejects_symlinked_ancestor_before_creation(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            real_parent = root / "real-parent"
            real_parent.mkdir()
            linked_parent = root / "linked-parent"
            try:
                linked_parent.symlink_to(real_parent, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("directory symlinks are unavailable on this runner")
            with self.assertRaisesRegex(ValueError, "символической ссылкой"):
                get_managed_data_root(
                    environ={"XDG_DATA_HOME": str(linked_parent / "data")},
                    platform_name="Linux",
                )
            self.assertFalse((real_parent / "data" / "IvanAI").exists())

    def test_managed_root_rejects_symlink_parent_traversal_before_creation(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            real_parent = root / "real-parent"
            target = real_parent / "subdir"
            target.mkdir(parents=True)
            linked_parent = root / "linked-parent"
            try:
                linked_parent.symlink_to(target, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("directory symlinks are unavailable on this runner")
            traversal = linked_parent / ".." / "managed"
            with self.assertRaisesRegex(ValueError, "parent-directory traversal"):
                get_managed_data_root(
                    environ={"XDG_DATA_HOME": str(traversal)},
                    platform_name="Linux",
                )
            self.assertFalse((real_parent / "managed" / "IvanAI").exists())


if __name__ == "__main__":
    unittest.main()
