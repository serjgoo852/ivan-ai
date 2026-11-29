import unittest
from unittest.mock import patch
from types import SimpleNamespace
import sys
from pathlib import Path

from app.ivan_ai.hardware import (
    HardwareProfile,
    ModelProfile,
    normalize_architecture,
    _native_machine,
    _windows_cpu_features,
    detect_hardware,
    select_model_profile,
)


class ArchitectureTests(unittest.TestCase):
    def test_normalizes_common_architecture_names(self):
        self.assertEqual(normalize_architecture("AMD64"), "x64")
        self.assertEqual(normalize_architecture("x86_64"), "x64")
        self.assertEqual(normalize_architecture("AArch64"), "arm64")
        self.assertEqual(normalize_architecture("i686"), "x86")
        self.assertEqual(normalize_architecture("mystery"), "unknown")


class NativeArchitectureTests(unittest.TestCase):
    def test_wow64_uses_native_architecture_environment_variable(self):
        with patch("app.ivan_ai.hardware.os.name", "nt"), patch.dict(
            "app.ivan_ai.hardware.os.environ",
            {"PROCESSOR_ARCHITECTURE": "x86", "PROCESSOR_ARCHITEW6432": "AMD64"},
            clear=True,
        ), patch("app.ivan_ai.hardware.platform.machine", return_value="x86"):
            self.assertEqual(_native_machine(), "AMD64")

    def test_windows_uses_process_architecture_when_not_running_under_wow64(self):
        with patch("app.ivan_ai.hardware.os.name", "nt"), patch.dict(
            "app.ivan_ai.hardware.os.environ",
            {"PROCESSOR_ARCHITECTURE": "ARM64"}, clear=True,
        ), patch("app.ivan_ai.hardware.platform.machine", return_value="x86"):
            self.assertEqual(_native_machine(), "ARM64")

    def test_non_windows_uses_platform_machine(self):
        with patch("app.ivan_ai.hardware.os.name", "posix"), patch(
            "app.ivan_ai.hardware.platform.machine", return_value="aarch64"
        ):
            self.assertEqual(_native_machine(), "aarch64")


class CpuFeatureDetectionTests(unittest.TestCase):
    def test_windows_returns_only_features_reported_by_os(self):
        class FakeFunction:
            argtypes = None
            restype = None

            def __call__(self, feature_id):
                return feature_id in {10, 39, 40}

        fake_ctypes = SimpleNamespace(
            c_ulong=int, c_int=int,
            windll=SimpleNamespace(
                kernel32=SimpleNamespace(IsProcessorFeaturePresent=FakeFunction())
            ),
        )
        with patch("app.ivan_ai.hardware.os.name", "nt"), patch.dict(
            sys.modules, {"ctypes": fake_ctypes}
        ):
            self.assertEqual(
                _windows_cpu_features(), frozenset({"sse2", "avx", "avx2"})
            )

    def test_non_windows_reports_features_as_unknown(self):
        with patch("app.ivan_ai.hardware.os.name", "posix"):
            self.assertIsNone(_windows_cpu_features())


class ModelSelectionTests(unittest.TestCase):
    def setUp(self):
        self.small = ModelProfile(
            "small-cpu", min_ram_mb=4096, min_disk_mb=1000,
            architectures=frozenset({"x64"}),
        )
        self.large = ModelProfile(
            "large-cpu", min_ram_mb=8192, min_disk_mb=3000,
            architectures=frozenset({"x64"}),
            recommended=True, quality_rank=1,
        )

    def hardware(self, **overrides):
        values = dict(
            os_name="Windows", os_version="10", architecture="x64",
            cpu_cores=4, ram_total_mb=16384, ram_available_mb=10000,
            disk_free_mb=20000, cpu_features=frozenset(),
        )
        values.update(overrides)
        return HardwareProfile(**values)

    def test_selects_largest_profile_that_fits_safe_budgets(self):
        result = select_model_profile(self.hardware(), [self.small, self.large])
        self.assertEqual(result.profile, self.large)

    def test_falls_back_to_small_profile_when_large_does_not_fit(self):
        hw = self.hardware(ram_total_mb=6144, ram_available_mb=3500)
        result = select_model_profile(hw, [self.small, self.large])
        self.assertEqual(result.profile, self.small)

    def test_explicit_quality_rank_beats_larger_resource_footprint(self):
        efficient = ModelProfile(
            "better-fit", 4096, 1000, frozenset({"x64"}), quality_rank=3
        )
        oversized = ModelProfile(
            "bigger-not-better", 8192, 5000, frozenset({"x64"}), quality_rank=1
        )
        result = select_model_profile(self.hardware(), [oversized, efficient])
        self.assertEqual(result.profile, efficient)

    def test_context_kv_cache_and_runtime_are_included_in_ram_estimate(self):
        candidate = ModelProfile(
            "measured-small", min_ram_mb=4096, min_disk_mb=1000,
            architectures=frozenset({"x64"}),
            weights_ram_mb=4096, runtime_overhead_ram_mb=512,
            context_tokens=4096, kv_cache_bytes_per_token=65536,
        )
        # 4096 MB weights + 512 MB runtime + 256 MB KV cache.
        self.assertEqual(candidate.estimated_ram_mb, 4864)
        result = select_model_profile(
            self.hardware(ram_available_mb=7000), [candidate], reserve_ram_mb=2048
        )
        self.assertEqual(result.profile, candidate)

    def test_context_kv_cache_estimate_scales_with_parallel_sequences(self):
        candidate = ModelProfile(
            "two-sequence-profile", min_ram_mb=4096, min_disk_mb=1000,
            architectures=frozenset({"x64"}),
            weights_ram_mb=4096, runtime_overhead_ram_mb=512,
            context_tokens=4096, parallel_sequences=2,
            kv_cache_bytes_per_token=65536,
        )
        # Two active sequences double the 256 MiB single-sequence KV cache.
        self.assertEqual(candidate.estimated_ram_mb, 5120)

    def test_rejects_zero_parallel_sequences(self):
        with self.assertRaises(ValueError):
            ModelProfile(
                "invalid-parallel", min_ram_mb=4096, min_disk_mb=1000,
                architectures=frozenset({"x64"}),
                weights_ram_mb=4096, context_tokens=4096,
                parallel_sequences=0, kv_cache_bytes_per_token=1024,
            )

    def test_context_aware_profile_is_rejected_when_available_ram_is_insufficient(self):
        candidate = ModelProfile(
            "measured-small", min_ram_mb=4096, min_disk_mb=1000,
            architectures=frozenset({"x64"}),
            weights_ram_mb=4096, runtime_overhead_ram_mb=512,
            context_tokens=4096, kv_cache_bytes_per_token=65536,
        )
        result = select_model_profile(
            self.hardware(ram_available_mb=6911), [candidate], reserve_ram_mb=2048
        )
        self.assertIsNone(result.profile)

    def test_context_aware_profile_requires_total_ram_for_estimate_and_reserve(self):
        candidate = ModelProfile(
            "measured-small", min_ram_mb=4096, min_disk_mb=1000,
            architectures=frozenset({"x64"}),
            weights_ram_mb=4096, runtime_overhead_ram_mb=512,
            context_tokens=4096, kv_cache_bytes_per_token=65536,
        )
        result = select_model_profile(
            self.hardware(ram_total_mb=6911, ram_available_mb=7000),
            [candidate], reserve_ram_mb=2048,
        )
        self.assertIsNone(result.profile)

    def test_rejects_partial_model_ram_estimate_metadata(self):
        with self.assertRaises(ValueError):
            ModelProfile(
                "incomplete", min_ram_mb=4096, min_disk_mb=1000,
                architectures=frozenset({"x64"}), weights_ram_mb=4096,
            )

    def test_rejects_negative_model_ram_estimate_metadata(self):
        with self.assertRaises(ValueError):
            ModelProfile(
                "invalid", min_ram_mb=4096, min_disk_mb=1000,
                architectures=frozenset({"x64"}), weights_ram_mb=-1,
                context_tokens=4096, kv_cache_bytes_per_token=1024,
            )

    def test_rejects_negative_resource_reserves(self):
        with self.assertRaises(ValueError):
            select_model_profile(self.hardware(), [self.small], reserve_ram_mb=-1)

    def test_rejects_unknown_cpu_features_for_feature_specific_build(self):
        avx = ModelProfile(
            "avx2", 4096, 1000, frozenset({"x64"}),
            required_cpu_features=frozenset({"avx2"}),
        )
        result = select_model_profile(
            self.hardware(cpu_features=None), [avx, self.small]
        )
        self.assertEqual(result.profile, self.small)

    def test_rejects_unsupported_architecture(self):
        result = select_model_profile(
            self.hardware(architecture="arm64"), [self.small]
        )
        self.assertIsNone(result.profile)

    def test_refuses_to_guess_when_memory_is_unknown(self):
        result = select_model_profile(
            self.hardware(ram_available_mb=None), [self.small]
        )
        self.assertIsNone(result.profile)

    def test_requires_extra_ram_and_disk_reserve(self):
        hw = self.hardware(ram_available_mb=2047, disk_free_mb=2023)
        result = select_model_profile(hw, [self.small])
        self.assertIsNone(result.profile)

    def test_never_selects_when_no_profile_fits(self):
        result = select_model_profile(
            self.hardware(ram_total_mb=2048), [self.small]
        )
        self.assertIsNone(result.profile)
        self.assertIn("Облачный режим", result.reason)


class HardwareGpuIntegrationTests(unittest.TestCase):
    def test_detect_hardware_uses_first_physical_adapter_and_keeps_all_adapters(self):
        from app.ivan_ai.gpu import GpuAdapter

        adapters = (
            GpuAdapter("Microsoft Basic Render Driver", 0, 0, 0, 0, 4096, True),
            GpuAdapter("NVIDIA Test GPU", 4318, 1234, 2 * 1024**3, 0, 8 * 1024**3, False),
            GpuAdapter("AMD Test GPU", 4098, 5678, 4 * 1024**3, 0, 8 * 1024**3, False),
        )
        with patch("app.ivan_ai.hardware._windows_memory_mb", return_value=(16384, 8192)), patch(
            "app.ivan_ai.hardware.detect_gpu_adapters", return_value=adapters
        ) as probe, patch(
            "app.ivan_ai.hardware._windows_cpu_features", return_value=frozenset({"sse2"})
        ), patch("app.ivan_ai.hardware.shutil.disk_usage", return_value=SimpleNamespace(free=20 * 1024**3)):
            profile = detect_hardware(app_root=Path("bundle-root"))

        probe.assert_called_once_with(Path("bundle-root"))
        self.assertEqual(profile.gpu_name, "NVIDIA Test GPU")
        self.assertEqual(profile.gpu_vram_mb, 2048)
        self.assertEqual(profile.gpu_adapters, adapters)

    def test_software_adapter_alone_is_not_reported_as_physical_gpu(self):
        from app.ivan_ai.gpu import GpuAdapter

        adapters = (GpuAdapter("Microsoft Basic Render Driver", 0, 0, 0, 0, 4096, True),)
        with patch("app.ivan_ai.hardware._windows_memory_mb", return_value=(8192, 4096)), patch(
            "app.ivan_ai.hardware.detect_gpu_adapters", return_value=adapters
        ), patch("app.ivan_ai.hardware._windows_cpu_features", return_value=frozenset()), patch(
            "app.ivan_ai.hardware.shutil.disk_usage", return_value=SimpleNamespace(free=10 * 1024**3)
        ):
            profile = detect_hardware()

        self.assertIsNone(profile.gpu_name)
        self.assertIsNone(profile.gpu_vram_mb)
        self.assertEqual(profile.gpu_adapters, adapters)


if __name__ == "__main__":
    unittest.main()
