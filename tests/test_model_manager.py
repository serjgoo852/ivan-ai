import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.ivan_ai.model_assets import ModelAssetSpec
from app.ivan_ai.model_manager import ModelManager


class ModelManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.payload = b"small test model"
        self.spec = ModelAssetSpec(
            filename="test-model.gguf",
            size_bytes=len(self.payload),
            sha256=hashlib.sha256(self.payload).hexdigest(),
            license_id="Apache-2.0",
        )
        self.patch = patch("app.ivan_ai.model_manager.MODEL_CANDIDATES", {"test-model": self.spec})
        self.patch.start()
        self.manager = ModelManager(self.root)

    def tearDown(self):
        self.patch.stop()
        self.temp.cleanup()

    def test_catalog_lists_candidates_without_downloading(self):
        catalog = self.manager.catalog()
        self.assertEqual([item["id"] for item in catalog["models"]], ["test-model"])
        self.assertFalse(catalog["models"][0]["installed"])
        self.assertFalse((self.root / self.spec.filename).exists())

    def test_select_requires_exact_file_size_and_hash(self):
        self.assertFalse(self.manager.select("test-model")["ok"])
        target = self.root / self.spec.filename
        target.write_bytes(self.payload + b"bad")
        self.assertFalse(self.manager.select("test-model")["ok"])
        target.write_bytes(self.payload)
        result = self.manager.select("test-model")
        self.assertTrue(result["ok"])
        self.assertTrue(result["restart_required"])
        self.assertEqual(self.manager.selected(), "test-model")

    def test_selected_model_cannot_be_removed_until_deselected(self):
        (self.root / self.spec.filename).write_bytes(self.payload)
        self.assertTrue(self.manager.select("test-model")["ok"])
        self.assertFalse(self.manager.remove("test-model")["ok"])
        self.assertTrue(self.manager.select(None)["ok"])
        self.assertTrue(self.manager.remove("test-model")["ok"])
        self.assertFalse((self.root / self.spec.filename).exists())

    def test_unknown_model_ids_are_rejected(self):
        self.assertFalse(self.manager.start_download("../unsafe")["ok"])
        self.assertFalse(self.manager.select("../unsafe")["ok"])
        self.assertFalse(self.manager.remove("../unsafe")["ok"])

    def test_remove_rejects_managed_ancestor_replaced_after_initialization(self):
        parent = self.root / "parent"
        parent.mkdir()
        managed = parent / "managed"
        manager = ModelManager(managed)
        moved_parent = self.root / "moved-parent"
        parent.rename(moved_parent)
        outside = self.root / "outside"
        outside.mkdir()
        try:
            parent.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symlinks are unavailable on this runner.")
        result = manager.remove("test-model")
        self.assertFalse(result["ok"])
        self.assertEqual(list(outside.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
