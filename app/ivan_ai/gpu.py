"""Safe, optional Windows DXGI adapter probe.

The native executable is bundled by the application packager. Missing or
failed probes produce unknown GPU data; this module never downloads binaries.
"""
from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class GpuAdapter:
    name: str
    vendor_id: int
    device_id: int
    dedicated_video_memory_bytes: int
    dedicated_system_memory_bytes: int
    shared_system_memory_bytes: int
    software: bool
    local_memory_budget_bytes: int | None = None
    local_memory_usage_bytes: int | None = None
    non_local_memory_budget_bytes: int | None = None
    non_local_memory_usage_bytes: int | None = None


def _valid_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def parse_dxgi_output(output: str) -> tuple[GpuAdapter, ...] | None:
    """Parse and validate the probe's JSON contract; reject partial records."""
    try:
        payload = json.loads(output)
        records = payload["adapters"]
        if not isinstance(records, list):
            return None
        adapters = []
        for record in records:
            if not isinstance(record, dict):
                return None
            name = record.get("name")
            software = record.get("software")
            numeric = (
                record.get("vendor_id"), record.get("device_id"),
                record.get("dedicated_video_memory_bytes"),
                record.get("dedicated_system_memory_bytes"),
                record.get("shared_system_memory_bytes"),
            )
            if not isinstance(name, str) or not name.strip():
                return None
            if not isinstance(software, bool) or not all(_valid_int(v) for v in numeric):
                return None
            optional_memory = (
                record.get("local_memory_budget_bytes"),
                record.get("local_memory_usage_bytes"),
                record.get("non_local_memory_budget_bytes"),
                record.get("non_local_memory_usage_bytes"),
            )
            if not all(value is None or _valid_int(value) for value in optional_memory):
                return None
            adapters.append(GpuAdapter(name.strip(), *numeric, software, *optional_memory))
        return tuple(adapters)
    except (KeyError, TypeError, ValueError, json.JSONDecodeError):
        return None


def detect_gpu_adapters(app_root: str | Path, *, timeout_seconds: float = 3.0) -> tuple[GpuAdapter, ...] | None:
    """Run only the fixed bundled helper, without a shell or network access."""
    if os.name != "nt":
        return None
    executable = Path(app_root) / "tools" / "gpu_probe" / "gpu_probe.exe"
    if not executable.is_file():
        return None
    try:
        result = subprocess.run(
            [str(executable)], cwd=str(executable.parent), shell=False,
            check=False, capture_output=True, text=True, encoding="utf-8",
            errors="strict", timeout=timeout_seconds,
            stdin=subprocess.DEVNULL,
        )
        if result.returncode != 0:
            return None
        return parse_dxgi_output(result.stdout)
    except (OSError, UnicodeError, subprocess.SubprocessError, ValueError):
        return None
