"""Hardware capability snapshot and conservative local-model profile selection.

Detection is deliberately read-only and dependency-free. Unknown GPU/CPU feature
information is represented as unknown, never guessed. This module does not
download, install, or launch a model.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import ceil
import os
import platform
import shutil
from pathlib import Path

from .gpu import GpuAdapter, detect_gpu_adapters


@dataclass(frozen=True)
class HardwareProfile:
    os_name: str
    os_version: str
    architecture: str
    cpu_cores: int | None
    ram_total_mb: int | None
    ram_available_mb: int | None
    disk_free_mb: int | None
    cpu_features: frozenset[str] | None = None
    gpu_name: str | None = None
    gpu_vram_mb: int | None = None
    gpu_adapters: tuple[GpuAdapter, ...] | None = None


@dataclass(frozen=True)
class ModelProfile:
    name: str
    min_ram_mb: int
    min_disk_mb: int
    architectures: frozenset[str]
    required_cpu_features: frozenset[str] = frozenset()
    min_available_ram_mb: int | None = None
    recommended: bool = False
    quality_rank: int = 0
    # Optional explicit CPU-RAM estimate. Values must come from measured or
    # documented model/runtime metadata; unknown values are never inferred.
    weights_ram_mb: int | None = None
    runtime_overhead_ram_mb: int = 0
    context_tokens: int | None = None
    parallel_sequences: int = 1
    kv_cache_bytes_per_token: int | None = None

    def __post_init__(self) -> None:
        estimate_fields = (
            self.weights_ram_mb, self.context_tokens, self.kv_cache_bytes_per_token
        )
        if any(value is not None for value in estimate_fields) and not all(
            value is not None for value in estimate_fields
        ):
            raise ValueError(
                "RAM estimate requires weights, context tokens, and KV bytes per token."
            )
        if self.runtime_overhead_ram_mb < 0:
            raise ValueError("Runtime RAM overhead cannot be negative.")
        if self.parallel_sequences < 1:
            raise ValueError("Parallel sequences must be at least one.")
        if any(value is not None and value < 0 for value in estimate_fields):
            raise ValueError("RAM estimate values cannot be negative.")

    @property
    def estimated_ram_mb(self) -> int | None:
        """Conservative CPU-RAM estimate, excluding the caller's safety reserve."""
        if self.weights_ram_mb is None:
            return None
        # context_tokens is the context length per active sequence.
        kv_cache_bytes = (
            self.context_tokens * self.parallel_sequences * self.kv_cache_bytes_per_token
        )
        kv_cache_mb = ceil(kv_cache_bytes / (1024 * 1024))
        return self.weights_ram_mb + self.runtime_overhead_ram_mb + kv_cache_mb


@dataclass(frozen=True)
class Selection:
    profile: ModelProfile | None
    reason: str


def _windows_memory_mb() -> tuple[int | None, int | None]:
    if os.name != "nt":
        return None, None
    try:
        import ctypes

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        status = MEMORYSTATUSEX()
        status.dwLength = ctypes.sizeof(status)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return None, None
        return status.ullTotalPhys // (1024 * 1024), status.ullAvailPhys // (1024 * 1024)
    except (AttributeError, OSError, TypeError, ValueError):
        return None, None


def _windows_cpu_features() -> frozenset[str] | None:
    """Return instruction sets exposed by Windows, or None if detection fails."""
    if os.name != "nt":
        return None
    # Documented PF_* constants for IsProcessorFeaturePresent.
    feature_ids = {
        "sse2": 10, "sse3": 13, "ssse3": 36, "sse4.1": 37,
        "sse4.2": 38, "avx": 39, "avx2": 40, "avx512f": 41,
    }
    try:
        import ctypes
        check = ctypes.windll.kernel32.IsProcessorFeaturePresent
        check.argtypes = [ctypes.c_ulong]
        check.restype = ctypes.c_int
        return frozenset(
            name for name, feature_id in feature_ids.items() if check(feature_id)
        )
    except (AttributeError, OSError, TypeError, ValueError):
        return None


def normalize_architecture(machine: str) -> str:
    value = machine.strip().lower()
    if value in {"amd64", "x86_64", "x64"}:
        return "x64"
    if value in {"arm64", "aarch64"}:
        return "arm64"
    if value in {"x86", "i386", "i486", "i586", "i686"}:
        return "x86"
    return "unknown"


def _native_machine() -> str:
    """Return OS-native architecture, including for 32-bit Python on 64-bit Windows."""
    if os.name == "nt":
        # Under WOW64, platform.machine() may describe the 32-bit process.
        native = os.environ.get("PROCESSOR_ARCHITEW6432")
        if native:
            return native
        process_arch = os.environ.get("PROCESSOR_ARCHITECTURE")
        if process_arch:
            return process_arch
    return platform.machine()


def detect_hardware(data_dir: str | Path | None = None, app_root: str | Path | None = None) -> HardwareProfile:
    """Collect a local, best-effort snapshot without external dependencies."""
    total, available = _windows_memory_mb()
    root = Path(app_root) if app_root is not None else Path(__file__).resolve().parents[2]
    adapters = detect_gpu_adapters(root)
    physical_adapters = tuple(item for item in adapters or () if not item.software)
    primary_gpu = physical_adapters[0] if physical_adapters else None
    disk_free = None
    try:
        target = Path(data_dir) if data_dir else Path.home()
        disk_free = shutil.disk_usage(target).free // (1024 * 1024)
    except (OSError, RuntimeError):
        pass
    return HardwareProfile(
        os_name=platform.system() or "unknown",
        os_version=platform.version() or platform.release() or "unknown",
        architecture=normalize_architecture(_native_machine()),
        cpu_features=_windows_cpu_features(),
        cpu_cores=os.cpu_count(),
        ram_total_mb=total,
        ram_available_mb=available,
        disk_free_mb=disk_free,
        gpu_name=primary_gpu.name if primary_gpu else None,
        gpu_vram_mb=(primary_gpu.dedicated_video_memory_bytes // (1024 * 1024)) if primary_gpu else None,
        gpu_adapters=adapters,
    )


def select_model_profile(
    hardware: HardwareProfile,
    candidates: list[ModelProfile],
    *,
    reserve_ram_mb: int = 2048,
    reserve_disk_mb: int = 1024,
) -> Selection:
    """Choose the strongest eligible profile; never infer missing capabilities."""
    if reserve_ram_mb < 0 or reserve_disk_mb < 0:
        raise ValueError("Resource reserves cannot be negative.")
    if hardware.architecture == "unknown":
        return Selection(None, "Не удалось определить архитектуру процессора.")
    if hardware.ram_total_mb is None or hardware.disk_free_mb is None:
        return Selection(None, "Недостаточно данных о памяти или свободном месте.")
    if hardware.ram_available_mb is None:
        return Selection(None, "Не удалось определить доступную оперативную память.")

    eligible: list[ModelProfile] = []
    for candidate in candidates:
        if hardware.architecture not in candidate.architectures:
            continue
        estimated_ram = candidate.estimated_ram_mb
        # The legacy minimum remains a hard floor. When an explicit estimate
        # exists, require both total and currently available RAM to cover the
        # estimate plus the OS/UI safety reserve.
        required_total_ram = max(
            candidate.min_ram_mb,
            estimated_ram + reserve_ram_mb if estimated_ram is not None else 0,
        )
        required_available_ram = max(
            candidate.min_available_ram_mb or 0,
            estimated_ram + reserve_ram_mb if estimated_ram is not None else reserve_ram_mb,
        )
        if hardware.ram_total_mb < required_total_ram:
            continue
        if hardware.ram_available_mb < required_available_ram:
            continue
        if hardware.disk_free_mb < candidate.min_disk_mb + reserve_disk_mb:
            continue
        if candidate.required_cpu_features:
            if hardware.cpu_features is None:
                continue
            if not candidate.required_cpu_features.issubset(hardware.cpu_features):
                continue
        eligible.append(candidate)

    if not eligible:
        return Selection(
            None,
            "Для этого компьютера не найден безопасный профиль локальной модели. "
            "Облачный режим автоматически включён не будет.",
        )
    eligible.sort(
        key=lambda item: (
            item.recommended,
            item.quality_rank,
            item.recommended,
        ),
        reverse=True,
    )
    return Selection(eligible[0], "Найден совместимый локальный профиль.")
