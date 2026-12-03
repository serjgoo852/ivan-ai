"""Tests for preflight and atomic installation of verified model files."""
import hashlib
import io
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from collections import namedtuple

from app.ivan_ai.model_assets import (
    ModelAssetSpec,
    check_model_storage,
    DownloadCancelled,
    ModelDownloadError,
    download_model_asset,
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

    def test_preflight_rejects_symlinked_ancestor(self):
        real_parent = self.root / "real-parent"
        real_parent.mkdir()
        managed = real_parent / "managed"
        managed.mkdir()
        linked_parent = self.root / "linked-parent"
        try:
            linked_parent.symlink_to(real_parent, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symlinks are unavailable on this runner.")
        with self.assertRaisesRegex(ValueError, "символической ссылкой"):
            check_model_storage(linked_parent / "managed", 1)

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



class FakeDownloadResponse(io.BytesIO):
    def __init__(self, payload, status=200, headers=None):
        super().__init__(payload)
        self.status = status
        self.headers = headers or {}

    def getcode(self):
        return self.status


class FakeOpener:
    def __init__(self, response):
        self.response = response
        self.request = None
        self.timeout = None

    def open(self, request, timeout):
        self.request = request
        self.timeout = timeout
        return self.response


class ModelAssetDownloadTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.payload = b"small model fixture"
        self.spec = ModelAssetSpec(
            "download-test.gguf",
            len(self.payload),
            hashlib.sha256(self.payload).hexdigest(),
            "Apache-2.0",
            "https://huggingface.co/example/model/resolve/main/download-test.gguf",
            ("huggingface.co", "cdn-lfs.huggingface.co"),
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_download_verifies_and_promotes_file_with_progress(self):
        response = FakeDownloadResponse(
            self.payload,
            headers={"Content-Length": str(len(self.payload))},
        )
        opener = FakeOpener(response)
        progress = []
        result = download_model_asset(
            self.spec, self.root, opener=opener, reserve_bytes=0,
            progress_callback=lambda current, total: progress.append((current, total)),
        )
        self.assertEqual(result.read_bytes(), self.payload)
        self.assertEqual(opener.request.full_url, self.spec.source_url)
        self.assertEqual(opener.request.get_header("Accept-encoding"), "identity")
        self.assertEqual(progress[-1], (len(self.payload), len(self.payload)))
        self.assertFalse((self.root / ".downloads" / (self.spec.filename + ".part")).exists())
        self.assertTrue(response.closed, "HTTP response must close after successful download")

    def test_status_attribute_does_not_require_getcode_method(self):
        class StatusOnlyResponse(FakeDownloadResponse):
            def getcode(self):
                raise AssertionError("getcode must not be evaluated when status is present")

        response = StatusOnlyResponse(
            self.payload,
            headers={"Content-Length": str(len(self.payload))},
        )
        result = download_model_asset(
            self.spec, self.root, opener=FakeOpener(response), reserve_bytes=0
        )
        self.assertEqual(result.read_bytes(), self.payload)
        self.assertTrue(response.closed)

    def test_download_resumes_partial_file_with_http_range(self):
        downloads = self.root / ".downloads"
        downloads.mkdir()
        staged = downloads / (self.spec.filename + ".part")
        split = 5
        staged.write_bytes(self.payload[:split])
        response = FakeDownloadResponse(
            self.payload[split:],
            status=206,
            headers={
                "Content-Range": "bytes {}-{}/{}".format(split, len(self.payload) - 1, len(self.payload)),
                "Content-Length": str(len(self.payload) - split),
            },
        )
        opener = FakeOpener(response)
        result = download_model_asset(self.spec, self.root, opener=opener, reserve_bytes=0)
        self.assertEqual(opener.request.get_header("Range"), "bytes={}-".format(split))
        self.assertEqual(result.read_bytes(), self.payload)

    def test_server_ignoring_range_restarts_partial_download(self):
        downloads = self.root / ".downloads"
        downloads.mkdir()
        staged = downloads / (self.spec.filename + ".part")
        staged.write_bytes(b"old partial")
        response = FakeDownloadResponse(
            self.payload,
            status=200,
            headers={"Content-Length": str(len(self.payload))},
        )
        result = download_model_asset(self.spec, self.root, opener=FakeOpener(response), reserve_bytes=0)
        self.assertEqual(result.read_bytes(), self.payload)

    def test_cancel_during_blocked_read_preserves_returned_chunk_and_closes_response(self):
        entered_read = threading.Event()
        release_read = threading.Event()

        class BlockingResponse(FakeDownloadResponse):
            def read(self, size=-1):
                entered_read.set()
                if not release_read.wait(5):
                    raise AssertionError("test did not release blocked response read")
                return super().read(size)

        response = BlockingResponse(
            self.payload,
            headers={"Content-Length": str(len(self.payload))},
        )
        cancel = threading.Event()
        errors = []

        def run_download():
            try:
                download_model_asset(
                    self.spec, self.root, opener=FakeOpener(response),
                    cancel_event=cancel, reserve_bytes=0,
                )
            except Exception as exc:
                errors.append(exc)

        worker = threading.Thread(target=run_download)
        worker.start()
        self.assertTrue(entered_read.wait(5), "download did not enter response.read()")
        cancel.set()
        self.assertTrue(worker.is_alive(), "cancellation must not pretend to interrupt an in-flight read")
        release_read.set()
        worker.join(5)
        self.assertFalse(worker.is_alive(), "download worker did not stop after read returned")
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], DownloadCancelled)
        staged = self.root / ".downloads" / (self.spec.filename + ".part")
        self.assertEqual(staged.read_bytes(), self.payload)
        self.assertFalse((self.root / self.spec.filename).exists())
        self.assertTrue(response.closed, "HTTP response must close after cancellation")

    def test_cancel_keeps_partial_data_for_resume(self):
        downloads = self.root / ".downloads"
        downloads.mkdir()
        staged = downloads / (self.spec.filename + ".part")
        staged.write_bytes(b"partial")
        response = FakeDownloadResponse(
            self.payload[len(b"partial"):],
            status=206,
            headers={
                "Content-Range": "bytes {}-{}/{}".format(
                    len(b"partial"), len(self.payload) - 1, len(self.payload)
                ),
                "Content-Length": str(len(self.payload) - len(b"partial")),
            },
        )
        cancel = type("Cancel", (), {"is_set": lambda self: True})()
        with self.assertRaises(DownloadCancelled):
            download_model_asset(self.spec, self.root, opener=FakeOpener(response), cancel_event=cancel, reserve_bytes=0)
        self.assertEqual(staged.read_bytes(), b"partial")
        self.assertFalse((self.root / self.spec.filename).exists())
        self.assertTrue(response.closed, "HTTP response must close after cancellation")

    def test_incomplete_download_keeps_partial_file(self):
        partial = self.payload[:4]
        response = FakeDownloadResponse(
            partial,
            status=200,
            headers={"Content-Length": str(len(self.payload))},
        )
        with self.assertRaises(ModelDownloadError):
            download_model_asset(self.spec, self.root, opener=FakeOpener(response), reserve_bytes=0)
        staged = self.root / ".downloads" / (self.spec.filename + ".part")
        self.assertEqual(staged.read_bytes(), partial)
        self.assertFalse((self.root / self.spec.filename).exists())
        self.assertTrue(response.closed, "HTTP response must close after incomplete transfer")

    def test_response_closes_when_stream_read_fails_and_partial_is_preserved(self):
        class BrokenResponse(FakeDownloadResponse):
            def read(self, size=-1):
                raise OSError("simulated connection reset")

        response = BrokenResponse(b"")
        with self.assertRaisesRegex(ModelDownloadError, "Соединение прервано"):
            download_model_asset(
                self.spec, self.root, opener=FakeOpener(response), reserve_bytes=0
            )
        staged = self.root / ".downloads" / (self.spec.filename + ".part")
        self.assertTrue(response.closed, "HTTP response must close after read failure")
        self.assertTrue(staged.exists())
        self.assertEqual(staged.read_bytes(), b"")
        self.assertFalse((self.root / self.spec.filename).exists())

    def test_response_closes_when_range_metadata_is_invalid(self):
        downloads = self.root / ".downloads"
        downloads.mkdir()
        staged = downloads / (self.spec.filename + ".part")
        staged.write_bytes(b"partial")
        response = FakeDownloadResponse(
            self.payload[7:],
            status=206,
            headers={"Content-Range": "bytes 0-1/2"},
        )
        with self.assertRaisesRegex(ModelDownloadError, "некорректный диапазон"):
            download_model_asset(
                self.spec, self.root, opener=FakeOpener(response), reserve_bytes=0
            )
        self.assertTrue(response.closed, "HTTP response must close after invalid range")
        self.assertEqual(staged.read_bytes(), b"partial")

    def test_bad_hash_removes_corrupt_partial_and_does_not_install(self):
        response = FakeDownloadResponse(
            b"x" * len(self.payload),
            headers={"Content-Length": str(len(self.payload))},
        )
        with self.assertRaisesRegex(ModelDownloadError, "SHA-256"):
            download_model_asset(self.spec, self.root, opener=FakeOpener(response), reserve_bytes=0)
        staged = self.root / ".downloads" / (self.spec.filename + ".part")
        self.assertFalse(staged.exists())
        self.assertFalse((self.root / self.spec.filename).exists())

    def test_downloader_rejects_symlinked_root_ancestor_before_creation(self):
        real_parent = self.root / "real-parent"
        real_parent.mkdir()
        linked_parent = self.root / "linked-parent"
        try:
            linked_parent.symlink_to(real_parent, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symlinks are unavailable on this runner.")
        managed = linked_parent / "new-managed"
        with self.assertRaisesRegex(ValueError, "символической ссылкой"):
            download_model_asset(
                self.spec, managed, opener=FakeOpener(FakeDownloadResponse(self.payload)),
                reserve_bytes=0,
            )
        self.assertFalse((real_parent / "new-managed").exists())

    def test_source_must_be_https_and_allowlisted(self):
        with self.assertRaises(ValueError):
            ModelAssetSpec(
                "unsafe.gguf", 4, "0" * 64, "Apache-2.0",
                "http://huggingface.co/model.gguf", ("huggingface.co",),
            )
        with self.assertRaises(ValueError):
            ModelAssetSpec(
                "unsafe.gguf", 4, "0" * 64, "Apache-2.0",
                "https://evil.example/model.gguf", ("huggingface.co",),
            )


    def test_install_rejects_symlink_staging_file(self):
        target = self.root / "real.part"
        target.write_bytes(self.payload)
        link = self.root / "linked.part"
        try:
            link.symlink_to(target)
        except OSError as exc:
            self.skipTest("Symlink creation is not permitted on this runner: {}".format(exc))
        with self.assertRaisesRegex(ValueError, "symbolic link"):
            install_verified_model(link, self.root, self.spec)

    def test_downloader_rejects_symlink_partial_file(self):
        downloads = self.root / ".downloads"
        downloads.mkdir()
        target = self.root / "outside.part"
        target.write_bytes(b"partial")
        link = downloads / (self.spec.filename + ".part")
        try:
            link.symlink_to(target)
        except OSError as exc:
            self.skipTest("Symlink creation is not permitted on this runner: {}".format(exc))
        with self.assertRaisesRegex(ModelDownloadError, "символической ссылкой"):
            download_model_asset(
                self.spec,
                self.root,
                opener=FakeOpener(FakeDownloadResponse(b"")),
                reserve_bytes=0,
            )

    def test_redirect_handler_rejects_untrusted_or_downgrade_redirect(self):
        from urllib.request import Request
        from app.ivan_ai.model_assets import _AllowlistedRedirectHandler
        handler = _AllowlistedRedirectHandler(("huggingface.co", "cdn-lfs.huggingface.co"))
        request = Request(self.spec.source_url)
        allowed = handler.redirect_request(
            request, None, 302, "Found", {}, "https://cdn-lfs.huggingface.co/file"
        )
        self.assertIsNotNone(allowed)
        with self.assertRaises(ModelDownloadError):
            handler.redirect_request(
                request, None, 302, "Found", {}, "https://evil.example/file"
            )
        with self.assertRaises(ModelDownloadError):
            handler.redirect_request(
                request, None, 302, "Found", {}, "http://huggingface.co/file"
            )



class PinnedModelManifestTests(unittest.TestCase):
    def test_candidate_metadata_matches_verified_files(self):
        from app.ivan_ai.model_manifest import MODEL_CANDIDATES
        self.assertEqual(
            MODEL_CANDIDATES["qwen3-0.6b-q4_0"].size_bytes,
            428970080,
        )
        self.assertEqual(
            MODEL_CANDIDATES["qwen3-0.6b-q4_0"].sha256,
            "da2572f16c06133561ce56accaa822216f2391ef4d37fba427801cd6736417d4",
        )
        self.assertEqual(
            MODEL_CANDIDATES["qwen3-1.7b-q4_k_m"].size_bytes,
            1282439264,
        )
        self.assertEqual(
            MODEL_CANDIDATES["qwen3-1.7b-q4_k_m"].sha256,
            "d2387ca2dbfee2ffabce7120d3770dadca0b293052bc2f0e138fdc940d9bc7b5",
        )
        self.assertEqual(
            MODEL_CANDIDATES["qwen3-4b-q4_k_m"].size_bytes,
            2497280256,
        )
        self.assertEqual(
            MODEL_CANDIDATES["qwen3-4b-q4_k_m"].sha256,
            "7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5",
        )
        for spec in MODEL_CANDIDATES.values():
            self.assertEqual(spec.license_id, "Apache-2.0")
            self.assertTrue(spec.source_url.startswith("https://huggingface.co/"))
            self.assertNotIn("/resolve/main/", spec.source_url)
            self.assertIn("huggingface.co", spec.allowed_hosts)
        self.assertIn("a41486f827d17edd055fe6b3b0ba3f8d427c0519", MODEL_CANDIDATES["qwen3-0.6b-q4_0"].source_url)
        self.assertIn("daeb8e2d528a760970442092f6bf1e55c3b659eb", MODEL_CANDIDATES["qwen3-1.7b-q4_k_m"].source_url)
        self.assertIn("a9a60d009fa7ff9606305047c2bf77ac25dbec49", MODEL_CANDIDATES["qwen3-4b-q4_k_m"].source_url)

    def test_hugging_face_redirect_hosts_are_explicit_and_https_only(self):
        from app.ivan_ai.model_manifest import HUGGING_FACE_DOWNLOAD_HOSTS
        self.assertEqual(
            HUGGING_FACE_DOWNLOAD_HOSTS,
            (
                "huggingface.co",
                "cas-server.xethub.hf.co",
                "cas-server.xethub-eu.hf.co",
                "transfer.xethub.hf.co",
                "transfer.xethub-eu.hf.co",
                "us.aws.cdn.hf.co",
                "us.gcp.cdn.hf.co",
                "cdn-lfs-us-1.hf.co",
                "cdn-lfs-eu-1.hf.co",
            ),
        )


if __name__ == "__main__":
    unittest.main()
