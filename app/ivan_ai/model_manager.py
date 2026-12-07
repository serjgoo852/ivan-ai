"""Consent-driven local model management for the Ivan desktop bridge."""
from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from .data_paths import get_managed_data_root, reject_reparse_point
from .model_assets import DownloadCancelled, ModelDownloadError, download_model_asset, sha256_file
from .model_manifest import MODEL_CANDIDATES

class ModelManager:
    def __init__(self, root: str | Path | None = None):
        self.root = Path(root) if root is not None else get_managed_data_root()
        reject_reparse_point(self.root)
        self.root.mkdir(parents=True, exist_ok=True)
        reject_reparse_point(self.root)
        self._remove_retired_model_assets()
        self._lock = threading.RLock()
        self._cancel = threading.Event()
        self._thread: threading.Thread | None = None
        self._status: dict[str, Any] = {"state": "idle", "model_id": None, "downloaded": 0, "total": 0, "message": "Загрузка не запускалась."}

    def _remove_retired_model_assets(self) -> None:
        """Remove Qwen model artifacts from managed storage and stale selection state."""
        model_suffixes = (
            ".gguf", ".gguf.part", ".safetensors", ".safetensors.part",
            ".bin", ".bin.part", ".pt", ".pt.part", ".pth", ".pth.part",
        )
        for directory in (self.root, self.root / ".downloads"):
            try:
                reject_reparse_point(directory)
                if not directory.is_dir():
                    continue
                for candidate in directory.iterdir():
                    if not candidate.name.casefold().startswith("qwen"):
                        continue
                    if not candidate.name.casefold().endswith(model_suffixes):
                        continue
                    try:
                        reject_reparse_point(candidate)
                        if candidate.is_file():
                            candidate.unlink()
                    except (OSError, ValueError):
                        # Never follow or delete a reparse point during cleanup.
                        continue
            except (OSError, ValueError):
                continue
        for selection in (self.selection_path, self.selection_path.with_suffix(".tmp")):
            try:
                reject_reparse_point(selection)
                if selection.is_file():
                    value = json.loads(selection.read_text(encoding="utf-8"))
                    model_id = value.get("model_id") if isinstance(value, dict) else None
                    if isinstance(model_id, str) and model_id.casefold().startswith("qwen"):
                        selection.unlink()
            except (OSError, ValueError, AttributeError):
                # Corrupt or unsafe selection state is handled by normal validation.
                pass

    def _validate_managed_path(self, *paths: Path) -> None:
        reject_reparse_point(self.root)
        for path in paths:
            reject_reparse_point(path)

    @property
    def selection_path(self) -> Path:
        return self.root / "selected-model.json"

    def selected(self) -> str | None:
        try:
            self._validate_managed_path(self.selection_path)
            value = json.loads(self.selection_path.read_text(encoding="utf-8"))
            model_id = value.get("model_id")
            return model_id if model_id in MODEL_CANDIDATES else None
        except (OSError, ValueError, AttributeError):
            return None

    def catalog(self) -> dict[str, Any]:
        selected = self.selected()
        entries = []
        for model_id, spec in MODEL_CANDIDATES.items():
            path = self.root / spec.filename
            self._validate_managed_path(path)
            installed = path.is_file() and path.stat().st_size == spec.size_bytes
            entries.append({
                "id": model_id, "name": spec.filename,
                "size_bytes": spec.size_bytes, "license": spec.license_id,
                "license_url": spec.license_url,
                "use_policy_url": spec.use_policy_url,
                "recommended_context_size": spec.recommended_context_size,
                "chat_template_family": spec.chat_template_family,
                "source": "Hugging Face",
                "installed": bool(installed), "selected": model_id == selected,
            })
        return {"models": entries, "selected": selected, "download": self.download_status()}

    def download_status(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._status)

    def start_download(self, model_id: str) -> dict[str, Any]:
        if model_id not in MODEL_CANDIDATES:
            return {"ok": False, "error": "Неизвестная модель."}
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return {"ok": False, "error": "Другая загрузка уже выполняется."}
            self._cancel = threading.Event()
            self._status = {"state": "downloading", "model_id": model_id, "downloaded": 0, "total": MODEL_CANDIDATES[model_id].size_bytes, "message": "Подготовка загрузки…"}
            self._thread = threading.Thread(target=self._download_worker, args=(model_id,), daemon=True, name="ivan-model-download")
            self._thread.start()
        return {"ok": True}

    def _download_worker(self, model_id: str) -> None:
        spec = MODEL_CANDIDATES[model_id]
        try:
            def progress(done: int, total: int) -> None:
                with self._lock:
                    self._status.update(downloaded=done, total=total, message="Загрузка модели…")
            path = download_model_asset(spec, self.root, cancel_event=self._cancel, progress_callback=progress)
            with self._lock:
                self._status.update(state="complete", downloaded=spec.size_bytes, total=spec.size_bytes, message="Модель загружена и проверена SHA-256.", path=str(path))
        except DownloadCancelled:
            with self._lock:
                self._status.update(state="cancelled", message="Загрузка остановлена. Частичный файл сохранён для продолжения.")
        except (OSError, ValueError, ModelDownloadError, FileExistsError) as exc:
            with self._lock:
                self._status.update(state="error", message=str(exc))
        except Exception:
            with self._lock:
                self._status.update(state="error", message="Неожиданная ошибка загрузки. Подробности не содержат секретов.")

    def cancel_download(self) -> dict[str, Any]:
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                return {"ok": False, "error": "Активной загрузки нет."}
            self._cancel.set()
            return {"ok": True}

    def select(self, model_id: str | None) -> dict[str, Any]:
        if model_id is None:
            try:
                self._validate_managed_path(self.selection_path)
                self.selection_path.unlink(missing_ok=True)
            except (OSError, ValueError):
                return {"ok": False, "error": "Отказ: путь хранилища модели недоступен или небезопасен."}
            return {"ok": True, "restart_required": True}
        spec = MODEL_CANDIDATES.get(model_id)
        if spec is None:
            return {"ok": False, "error": "Неизвестная модель."}
        path = self.root / spec.filename
        temporary = self.selection_path.with_suffix(".tmp")
        try:
            self._validate_managed_path(path, self.selection_path, temporary)
            if not path.is_file() or path.stat().st_size != spec.size_bytes or sha256_file(path) != spec.sha256:
                return {"ok": False, "error": "Модель не установлена или не прошла проверку SHA-256."}
            self._validate_managed_path(path, self.selection_path, temporary)
            temporary.write_text(json.dumps({"model_id": model_id}, ensure_ascii=False), encoding="utf-8")
            self._validate_managed_path(path, self.selection_path, temporary)
            temporary.replace(self.selection_path)
        except (OSError, ValueError):
            return {"ok": False, "error": "Отказ: путь хранилища модели недоступен или небезопасен."}
        return {"ok": True, "restart_required": True}

    def remove(self, model_id: str) -> dict[str, Any]:
        spec = MODEL_CANDIDATES.get(model_id)
        if spec is None:
            return {"ok": False, "error": "Неизвестная модель."}
        if self.selected() == model_id:
            return {"ok": False, "error": "Сначала отключите выбранную модель, затем удалите её."}
        path = self.root / spec.filename
        try:
            self._validate_managed_path(path)
            if path.is_symlink():
                return {"ok": False, "error": "Отказ: файл модели является символической ссылкой."}
            path.unlink(missing_ok=True)
        except (OSError, ValueError):
            return {"ok": False, "error": "Отказ: путь хранилища модели недоступен или небезопасен."}
        return {"ok": True}
