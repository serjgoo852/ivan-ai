"""Persistent UI locale selection, independent from response language."""
from __future__ import annotations

import json
from pathlib import Path

from .data_paths import get_managed_data_root

SUPPORTED_UI_LOCALES = frozenset({"ru", "en"})
DEFAULT_UI_LOCALE = "ru"
UI_LOCALE_FILENAME = "ui-locale.json"


def _locale_file(data_root: str | Path | None = None) -> Path:
    root = Path(data_root) if data_root is not None else get_managed_data_root()
    return root / UI_LOCALE_FILENAME


def get_ui_locale(data_root: str | Path | None = None) -> str:
    """Read the saved interface language; safely default to Russian."""
    try:
        payload = json.loads(_locale_file(data_root).read_text(encoding="utf-8"))
        locale = payload.get("locale") if isinstance(payload, dict) else None
    except (OSError, ValueError, TypeError):
        return DEFAULT_UI_LOCALE
    return locale if locale in SUPPORTED_UI_LOCALES else DEFAULT_UI_LOCALE


def set_ui_locale(locale: str, data_root: str | Path | None = None) -> str:
    """Persist a supported interface language atomically."""
    if not isinstance(locale, str):
        raise ValueError("Unsupported interface language")
    normalized = locale.strip().lower()
    if normalized not in SUPPORTED_UI_LOCALES:
        raise ValueError("Unsupported interface language")
    target = _locale_file(data_root)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".tmp")
    temporary.write_text(
        json.dumps({"locale": normalized}, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    temporary.replace(target)
    return normalized
