"""Safe, offline primitives for installing verified model files.

Network fetching and user consent belong to the future UI workflow. This module
only preflights storage and atomically promotes a staged file after its exact
size and SHA-256 have been verified.
"""
from __future__ import annotations

from dataclasses import dataclass
from http.client import HTTPException
import hashlib
import os
from pathlib import Path
import re
import shutil
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .data_paths import reject_reparse_point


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
    source_url: str = ""
    allowed_hosts: tuple[str, ...] = ()
    license_url: str = ""
    use_policy_url: str = ""
    recommended_context_size: int = 8192
    chat_template_family: str = "generic"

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
        if isinstance(self.recommended_context_size, bool) or not isinstance(self.recommended_context_size, int) or not 512 <= self.recommended_context_size <= 40960:
            raise ValueError("recommended_context_size must be between 512 and 40960")
        if self.chat_template_family not in ("generic", "gemma3"):
            raise ValueError("chat_template_family must be a supported template family")
        for license_link in (self.license_url, self.use_policy_url):
            if license_link:
                parsed_license = urlsplit(license_link)
                if parsed_license.scheme != "https" or not parsed_license.hostname or parsed_license.username is not None or parsed_license.password is not None:
                    raise ValueError("license URLs must be absolute HTTPS URLs")
        if self.source_url or self.allowed_hosts:
            parsed = urlsplit(self.source_url)
            hosts = {host.lower() for host in self.allowed_hosts}
            if (
                parsed.scheme != "https"
                or not parsed.hostname
                or parsed.username is not None
                or parsed.password is not None
                or parsed.port not in (None, 443)
                or parsed.hostname.lower() not in hosts
            ):
                raise ValueError("source_url must be HTTPS and use an explicitly allowed host")


def check_model_storage(
    managed_root: str | Path,
    required_bytes: int,
    *,
    reserve_bytes: int = _DEFAULT_FREE_SPACE_RESERVE,
) -> int:
    """Return free bytes or raise before starting a download."""
    root_input = Path(managed_root).expanduser()
    reject_reparse_point(root_input)
    root = root_input.resolve()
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
    root_input = Path(managed_root).expanduser()
    reject_reparse_point(root_input)
    root = root_input.resolve()
    source_input = Path(staged_file).expanduser()
    if source_input.is_symlink():
        raise ValueError("Staged model file must not be a symbolic link")
    reject_reparse_point(source_input.parent)
    reject_reparse_point(source_input)
    source = source_input.resolve()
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
    reject_reparse_point(root)
    reject_reparse_point(source)
    reject_reparse_point(destination)
    os.replace(source, destination)
    try:
        with destination.open("rb") as stream:
            os.fsync(stream.fileno())
    except OSError:
        # The atomic rename already succeeded; the file remains verifiable.
        pass
    return destination

class DownloadCancelled(RuntimeError):
    """Raised when a user cancels a model download; the partial file is retained."""


class ModelDownloadError(RuntimeError):
    """A safe, user-displayable model download failure."""


class _AllowlistedRedirectHandler(HTTPRedirectHandler):
    def __init__(self, allowed_hosts: tuple[str, ...]):
        super().__init__()
        self._allowed_hosts = {host.lower() for host in allowed_hosts}

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed = urlsplit(newurl)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.port not in (None, 443)
            or parsed.hostname.lower() not in self._allowed_hosts
        ):
            raise ModelDownloadError("Сервер загрузки перенаправил запрос на недоверенный адрес.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download_model_asset(
    spec: ModelAssetSpec,
    managed_root: str | Path,
    *,
    cancel_event=None,
    progress_callback: Callable[[int, int], None] | None = None,
    opener=None,
    timeout: float = 30.0,
    reserve_bytes: int = _DEFAULT_FREE_SPACE_RESERVE,
) -> Path:
    """Download an allowlisted HTTPS model with resume and verified promotion.

    This function performs no consent UI; the caller must invoke it only after
    the user explicitly accepts the model, license, size, and destination.
    Interrupted downloads remain as a .part file and can be resumed later.
    """
    if not spec.source_url or not spec.allowed_hosts:
        raise ValueError("A fixed HTTPS source URL and host allowlist are required")
    root_input = Path(managed_root).expanduser()
    reject_reparse_point(root_input)
    root = root_input.resolve()
    root.mkdir(parents=True, exist_ok=True)
    reject_reparse_point(root)
    check_model_storage(root, spec.size_bytes, reserve_bytes=reserve_bytes)

    downloads_dir = root / ".downloads"
    reject_reparse_point(downloads_dir)
    downloads_dir.mkdir(parents=True, exist_ok=True)
    reject_reparse_point(downloads_dir)
    downloads_root = downloads_dir.resolve()
    if not downloads_root.is_relative_to(root):
        raise ValueError("Download staging directory must stay inside managed storage")
    staged_input = downloads_root / (spec.filename + ".part")
    if staged_input.is_symlink():
        raise ModelDownloadError("Файл частичной загрузки не должен быть символической ссылкой.")
    reject_reparse_point(staged_input.parent)
    reject_reparse_point(staged_input)
    staged = staged_input.resolve()
    if not staged.is_relative_to(root):
        raise ValueError("Staged model path must stay inside managed storage")
    destination = (root / spec.filename).resolve()
    reject_reparse_point(destination)
    if not destination.is_relative_to(root):
        raise ValueError("Model destination must stay inside managed storage")
    if destination.exists():
        raise FileExistsError("A model file already exists; explicit replacement is required")

    offset = staged.stat().st_size if staged.is_file() else 0
    if offset > spec.size_bytes:
        staged.unlink(missing_ok=True)
        raise ModelDownloadError("Частичный файл больше ожидаемого размера; загрузка сброшена.")
    if offset == spec.size_bytes:
        try:
            verify_model_file(staged, spec)
        except (OSError, ValueError):
            staged.unlink(missing_ok=True)
            raise ModelDownloadError("Готовый частичный файл не прошёл проверку; загрузите модель заново.") from None
        return install_verified_model(staged, root, spec)

    parsed = urlsplit(spec.source_url)
    if (
        parsed.scheme != "https"
        or parsed.port not in (None, 443)
        or parsed.hostname.lower() not in {h.lower() for h in spec.allowed_hosts}
    ):
        raise ValueError("Model source is not in the HTTPS host allowlist")
    request = Request(spec.source_url, headers={"Accept-Encoding": "identity"})
    if offset:
        request.add_header("Range", "bytes={}-".format(offset))
    active_opener = opener or build_opener(_AllowlistedRedirectHandler(spec.allowed_hosts))

    try:
        response = active_opener.open(request, timeout=timeout)
    except HTTPError as exc:
        raise ModelDownloadError("Сервер загрузки вернул HTTP {}.".format(exc.code)) from None
    except (URLError, TimeoutError, OSError):
        raise ModelDownloadError("Не удалось подключиться к источнику модели. Частичная загрузка сохранена.") from None

    with response:
        # Avoid an eagerly evaluated getattr default: some valid response
        # adapters expose .status but intentionally do not implement getcode().
        status = getattr(response, "status", None)
        if status is None:
            status = response.getcode()
        if status == 206:
            content_range = response.headers.get("Content-Range", "")
            match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", content_range.strip())
            if (
                not match
                or int(match.group(1)) != offset
                or int(match.group(2)) != spec.size_bytes - 1
                or int(match.group(3)) != spec.size_bytes
            ):
                raise ModelDownloadError("Источник вернул некорректный диапазон данных для продолжения загрузки.")
            mode = "ab" if offset else "wb"
        elif status == 200:
            offset = 0
            mode = "wb"
        else:
            raise ModelDownloadError("Источник модели вернул неожиданный HTTP статус {}.".format(status))

        content_length = response.headers.get("Content-Length")
        if content_length is not None:
            try:
                declared_length = int(content_length)
            except ValueError:
                raise ModelDownloadError("Источник модели сообщил некорректный размер ответа.") from None
            if declared_length != spec.size_bytes - offset:
                raise ModelDownloadError("Размер ответа источника не совпадает с манифестом модели.")

        downloaded = offset
        with staged.open(mode) as stream:
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    stream.flush()
                    os.fsync(stream.fileno())
                    raise DownloadCancelled("Загрузка модели отменена; частичный файл сохранён.")
                try:
                    chunk = response.read(1024 * 1024)
                except (OSError, HTTPException):
                    stream.flush()
                    os.fsync(stream.fileno())
                    raise ModelDownloadError("Соединение прервано; частичная загрузка сохранена.") from None
                if not chunk:
                    break
                downloaded += len(chunk)
                if downloaded > spec.size_bytes:
                    stream.close()
                    staged.unlink(missing_ok=True)
                    raise ModelDownloadError("Источник передал больше данных, чем указано в манифесте.")
                stream.write(chunk)
                if progress_callback is not None:
                    progress_callback(downloaded, spec.size_bytes)
            stream.flush()
            os.fsync(stream.fileno())

    if downloaded != spec.size_bytes:
        raise ModelDownloadError(
            "Загрузка неполная: получено {} из {} байт. Частичный файл сохранён для продолжения.".format(
                downloaded, spec.size_bytes
            )
        )
    try:
        verify_model_file(staged, spec)
    except (OSError, ValueError):
        staged.unlink(missing_ok=True)
        raise ModelDownloadError("Загруженная модель не прошла проверку размера или SHA-256.") from None
    return install_verified_model(staged, root, spec)
