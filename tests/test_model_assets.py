"""Tests for preflight and atomic installation of verified model files."""
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from collections import namedtuple

from app.ivan_ai.model_assets import (
    ModelAssetSpec,
    check_model_storage,
    install_verified_model,
    verify_model_file,
)


class ModelAssetSpecTests(unittest.TestCase):
    def test_rejects_unsafe_filename(self):
        for filename in ("../model.gguf", "folder/model.gguf", "..", "", "CON", "LPT1.txt", "bad:name.gguf", "trailing."):
            with self.subTest(filename=filename):
                with self.assertRaises(ValueError):
                    ModelAssetSpec(filename, 4, "0" * 64, "Apache-2.0")

    def test_rejects_invalid_size_hash_and_missing_license(self):
        with self.assertRaises(ValueError):
            ModelAssetSpec("model.gguf", 0, "0" * 64, "Apache-2.0")
        with self.assertRaises(ValueError):
            ModelAssetSpec("model.gguf", True, "0" * 64, "Apache-2.0")
        with self.assertRaises(ValueError):
            ModelAssetSpec("model.gguf", 4, "bad", "Apache-2.0")
        with self.assertRaises(ValueError):
            ModelAssetSpec("model.gguf", 4, "0" * 64, " ")


class ModelAssetInstallTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.payload = b"verified test model bytes"
        self.spec = ModelAssetSpec(
            "qwen-test.gguf",
            len(self.payload),
            hashlib.sha256(self.payload).hexdigest(),
            "Apache-2.0",
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_preflight_checks_download_size_plus_reserve(self):
        Usage = namedtuple("Usage", "total used free")
        with patch("app.ivan_ai.model_assets.shutil.disk_usage", return_value=Usage(1000, 100, 800)):
            self.assertEqual(check_model_storage(self.root, 500, reserve_bytes=200), 800)
            with self.assertRaisesRegex(OSError, "Недостаточно места"):
                check_model_storage(self.root, 601, reserve_bytes=200)

    def test_preflight_rejects_invalid_requirements(self):
        with self.assertRaises(ValueError):
            check_model_storage(self.root, 0)
        with self.assertRaises(ValueError):
            check_model_storage(self.root, 100, reserve_bytes=-1)

    def test_valid_file_is_atomically_promoted(self):
        staged = self.root / "downloads" / "qwen-test.gguf.part"
        staged.parent.mkdir()
        staged.write_bytes(self.payload)
        result = install_verified_model(staged, self.root, self.spec)
        self.assertEqual(result.name, "qwen-test.gguf")
        self.assertEqual(result.parent, self.root.resolve())
        self.assertEqual(result.read_bytes(), self.payload)
        self.assertFalse(staged.exists())

    def test_wrong_size_is_not_installed(self):
        staged = self.root / "model.part"
        staged.write_bytes(b"short")
        with self.assertRaisesRegex(ValueError, "Размер модели"):
            install_verified_model(staged, self.root, self.spec)
        self.assertFalse((self.root / self.spec.filename).exists())
        self.assertTrue(staged.exists())

    def test_wrong_hash_is_not_installed(self):
        staged = self.root / "model.part"
        staged.write_bytes(b"x" * len(self.payload))
        with self.assertRaisesRegex(ValueError, "Контрольная сумма"):
            verify_model_file(staged, self.spec)
        with self.assertRaisesRegex(ValueError, "Контрольная сумма"):
            install_verified_model(staged, self.root, self.spec)
        self.assertFalse((self.root / self.spec.filename).exists())

    def test_existing_model_is_never_silently_overwritten(self):
        staged = self.root / "model.part"
        staged.write_bytes(self.payload)
        destination = self.root / self.spec.filename
        destination.write_bytes(b"previous")
        with self.assertRaises(FileExistsError):
            install_verified_model(staged, self.root, self.spec)
        self.assertEqual(destination.read_bytes(), b"previous")

    def test_staged_file_must_be_inside_managed_root(self):
        with tempfile.TemporaryDirectory() as outside:
            staged = Path(outside) / "model.part"
            staged.write_bytes(self.payload)
            with self.assertRaisesRegex(ValueError, "inside managed storage"):
                install_verified_model(staged, self.root, self.spec)

    def test_staged_file_cannot_be_the_final_destination(self):
        destination = self.root / self.spec.filename
        destination.write_bytes(self.payload)
        with self.assertRaisesRegex(ValueError, "separate file"):
            install_verified_model(destination, self.root, self.spec)


if __name__ == "__main__":
    unittest.main()
