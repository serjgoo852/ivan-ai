"""Safe, offline primitives for installing verified model files.

Network fetching and user consent belong to the future UI workflow. This module
only preflights storage and atomically promotes a staged file after its exact
size and SHA-256 have been verified.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import re
import shutil


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_FILENAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_WINDOWS_RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
_DEFAULT_FREE_SPACE_RESERVE = 512 * 1024 * 1024


@dataclass(frozen=True)
class ModelAssetSpec:
    """Immutable metadata required to identify one downloadable model file."""

    filename: str
    size_bytes: int
    sha256: str
    license_id: str

    def __post_init__(self) -> None:
        if (
            not self.filename
            or self.filename in {".", ".."}
            or Path(self.filename).name != self.filename
            or not _FILENAME_RE.fullmatch(self.filename)
            or self.filename.endswith(".")
            or self.filename.split(".", 1)[0].upper() in _WINDOWS_RESERVED_NAMES
        ):
            raise ValueError("filename must be a single safe cross-platform file name")
        if isinstance(self.size_bytes, bool) or not isinstance(self.size_bytes, int) or self.size_bytes <= 0:
            raise ValueError("size_bytes must be a positive integer")
        if not isinstance(self.sha256, str) or not _SHA256_RE.fullmatch(self.sha256.lower()):
            raise ValueError("sha256 must contain exactly 64 hexadecimal characters")
        if not isinstance(self.license_id, str) or not self.license_id.strip():
            raise ValueError("license_id is required")


def check_model_storage(
    managed_root: str | Path,
    required_bytes: int,
    *,
    reserve_bytes: int = _DEFAULT_FREE_SPACE_RESERVE,
) -> int:
    """Return free bytes or raise before starting a download."""
    root = Path(managed_root).expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError("Managed model directory does not exist")
    if required_bytes <= 0 or reserve_bytes < 0:
        raise ValueError("Invalid storage requirement")
    free_bytes = shutil.disk_usage(root).free
    if free_bytes < required_bytes + reserve_bytes:
        raise OSError(
            f"Недостаточно места: нужно {required_bytes + reserve_bytes} байт, "
            f"доступно {free_bytes} байт."
        )
    return free_bytes


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_model_file(path: str | Path, spec: ModelAssetSpec) -> None:
    candidate = Path(path)
    if not candidate.is_file():
        raise FileNotFoundError("Staged model file was not found")
    actual_size = candidate.stat().st_size
    if actual_size != spec.size_bytes:
        raise ValueError(
            f"Размер модели не совпадает: ожидалось {spec.size_bytes}, получено {actual_size}."
        )
    if sha256_file(candidate) != spec.sha256.lower():
        raise ValueError("Контрольная сумма модели не совпадает.")


def install_verified_model(
    staged_file: str | Path,
    managed_root: str | Path,
    spec: ModelAssetSpec,
) -> Path:
    """Atomically move a verified staged model into its final managed location.

    The staging file must be on the same managed filesystem so os.replace is
    atomic. Existing final files are never silently overwritten.
    """
    root = Path(managed_root).expanduser().resolve()
    source = Path(staged_file).expanduser().resolve()
    destination = (root / spec.filename).resolve()
    if not root.is_dir():
        raise FileNotFoundError("Managed model directory does not exist")
    if not source.is_relative_to(root) or source == destination:
        raise ValueError("Staged model must be a separate file inside managed storage")
    if not destination.is_relative_to(root):
        raise ValueError("Model destination must stay inside managed storage")
    if destination.exists():
        raise FileExistsError("A model file already exists; explicit replacement is required")
    verify_model_file(source, spec)
    os.replace(source, destination)
    try:
        with destination.open("rb") as stream:
            os.fsync(stream.fileno())
    except OSError:
        # The atomic rename already succeeded; the file remains verifiable.
        pass
    return destination
