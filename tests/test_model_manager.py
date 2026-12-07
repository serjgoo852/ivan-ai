import hashlib
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from app.ivan_ai.model_assets import DownloadCancelled, ModelAssetSpec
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
        self.assertEqual(catalog["models"][0]["license_url"], "")
        self.assertEqual(catalog["models"][0]["recommended_context_size"], 8192)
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

    def test_second_download_is_rejected_while_first_worker_is_active(self):
        entered = threading.Event()
        release = threading.Event()

        def blocked_download(spec, root, *, cancel_event, progress_callback):
            entered.set()
            self.assertTrue(release.wait(5), "test did not release the download worker")
            if cancel_event.is_set():
                raise DownloadCancelled("cancelled by test")
            return root / spec.filename

        with patch("app.ivan_ai.model_manager.download_model_asset", side_effect=blocked_download):
            self.assertTrue(self.manager.start_download("test-model")["ok"])
            self.assertTrue(entered.wait(5), "download worker did not start")
            second = self.manager.start_download("test-model")
            self.assertFalse(second["ok"])
            self.assertIn("уже выполняется", second["error"])
            release.set()
            worker = self.manager._thread
            worker.join(5)
            self.assertFalse(worker.is_alive())
            self.assertEqual(self.manager.download_status()["state"], "complete")

    def test_cancel_signals_active_worker_and_preserves_cancelled_state(self):
        entered = threading.Event()
        release = threading.Event()

        def blocked_download(spec, root, *, cancel_event, progress_callback):
            entered.set()
            self.assertTrue(release.wait(5), "test did not release the download worker")
            if cancel_event.is_set():
                raise DownloadCancelled("cancelled by test")
            return root / spec.filename

        with patch("app.ivan_ai.model_manager.download_model_asset", side_effect=blocked_download):
            self.assertTrue(self.manager.start_download("test-model")["ok"])
            self.assertTrue(entered.wait(5), "download worker did not start")
            self.assertTrue(self.manager.cancel_download()["ok"])
            release.set()
            worker = self.manager._thread
            worker.join(5)
            self.assertFalse(worker.is_alive())
            status = self.manager.download_status()
            self.assertEqual(status["state"], "cancelled")
            self.assertIn("Частичный файл сохранён", status["message"])

    def test_download_can_restart_after_previous_worker_finishes(self):
        calls = []

        def completed_download(spec, root, *, cancel_event, progress_callback):
            calls.append(spec.filename)
            return root / spec.filename

        with patch("app.ivan_ai.model_manager.download_model_asset", side_effect=completed_download):
            self.assertTrue(self.manager.start_download("test-model")["ok"])
            first_worker = self.manager._thread
            first_worker.join(5)
            self.assertFalse(first_worker.is_alive())
            self.assertEqual(self.manager.download_status()["state"], "complete")

            self.assertTrue(self.manager.start_download("test-model")["ok"])
            second_worker = self.manager._thread
            second_worker.join(5)
            self.assertFalse(second_worker.is_alive())
            self.assertEqual(calls, [self.spec.filename, self.spec.filename])
            self.assertEqual(self.manager.download_status()["state"], "complete")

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


    def test_initialization_removes_only_known_retired_qwen_model_assets(self):
        retired = self.root / "Qwen3-4B-Q4_K_M.gguf"
        retired.write_bytes(b"retired model")
        retired_safetensors = self.root / "qwen3-other.safetensors"
        retired_safetensors.write_bytes(b"retired weights")
        unrelated = self.root / "notes.txt"
        unrelated.write_text("keep", encoding="utf-8")
        downloads = self.root / ".downloads"
        downloads.mkdir()
        partial = downloads / "Qwen3-4B-Q4_K_M.gguf.part"
        partial.write_bytes(b"partial")
        self.manager.selection_path.write_text(
            '{"model_id":"qwen3-4b-q4_k_m"}', encoding="utf-8"
        )

        manager = ModelManager(self.root)

        self.assertFalse(retired.exists())
        self.assertFalse(retired_safetensors.exists())
        self.assertTrue(unrelated.exists())
        self.assertFalse(partial.exists())
        self.assertFalse(manager.selection_path.exists())
        self.assertIsNone(manager.selected())

    def test_catalog_exposes_model_license_and_context_metadata(self):
        spec = ModelAssetSpec(
            filename="gemma-test.gguf",
            size_bytes=4,
            sha256="0" * 64,
            license_id="Gemma Terms of Use",
            license_url="https://gemma.ai/resources/terms/",
            use_policy_url="https://gemma.ai/resources/prohibited_use_policy/",
            recommended_context_size=16384,
            chat_template_family="gemma3",
        )
        with patch("app.ivan_ai.model_manager.MODEL_CANDIDATES", {"gemma-test": spec}):
            manager = ModelManager(self.root / "gemma-root")
            item = manager.catalog()["models"][0]
        self.assertEqual(item["license_url"], "https://gemma.ai/resources/terms/")
        self.assertEqual(item["use_policy_url"], "https://gemma.ai/resources/prohibited_use_policy/")
        self.assertEqual(item["recommended_context_size"], 16384)
        self.assertEqual(item["chat_template_family"], "gemma3")


if __name__ == "__main__":
    unittest.main()
