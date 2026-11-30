"""Persistent, validated preferences for future speech engines."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .data_paths import get_managed_data_root

VOICE_SETTINGS_FILENAME = "voice-settings.json"
VOICE_SETTINGS_VERSION = 1
SUPPORTED_SPEECH_LOCALES = frozenset({"ru", "en"})
DEFAULT_VOICE_SETTINGS: dict[str, Any] = {
    "version": VOICE_SETTINGS_VERSION,
    "auto_language": True,
    "engine_id": None,
    "profiles": {
        "ru": {"voice_id": None, "speed": 1.0, "preset": "natural"},
        "en": {"voice_id": None, "speed": 1.0, "preset": "natural"},
    },
}


def _settings_path(data_root: str | Path | None = None) -> Path:
    root = Path(data_root) if data_root is not None else get_managed_data_root()
    return root / VOICE_SETTINGS_FILENAME


def _validated_settings(payload: object) -> dict[str, Any]:
    """Normalize untrusted persisted data; never load arbitrary engine parameters."""
    result = json.loads(json.dumps(DEFAULT_VOICE_SETTINGS))
    if not isinstance(payload, dict) or payload.get("version") != VOICE_SETTINGS_VERSION:
        return result
    result["auto_language"] = payload.get("auto_language") is not False
    engine_id = payload.get("engine_id")
    if (
        isinstance(engine_id, str)
        and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", engine_id.strip())
        and ".." not in engine_id
    ):
        result["engine_id"] = engine_id.strip()
    profiles = payload.get("profiles")
    if not isinstance(profiles, dict):
        return result
    for locale in SUPPORTED_SPEECH_LOCALES:
        profile = profiles.get(locale)
        if not isinstance(profile, dict):
            continue
        voice_id = profile.get("voice_id")
        if isinstance(voice_id, str) and voice_id.strip() and len(voice_id) <= 120:
            result["profiles"][locale]["voice_id"] = voice_id.strip()
        speed = profile.get("speed")
        if isinstance(speed, (int, float)) and not isinstance(speed, bool) and 0.7 <= speed <= 1.3:
            result["profiles"][locale]["speed"] = round(float(speed), 2)
        preset = profile.get("preset")
        if preset in {"natural", "calm", "energetic"}:
            result["profiles"][locale]["preset"] = preset
    return result


def get_voice_settings(data_root: str | Path | None = None) -> dict[str, Any]:
    """Read settings safely, falling back to defaults for missing/corrupt files."""
    try:
        payload = json.loads(_settings_path(data_root).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        payload = None
    return _validated_settings(payload)


def set_voice_settings(settings: object, data_root: str | Path | None = None) -> dict[str, Any]:
    """Validate and atomically persist only the supported preference schema."""
    normalized = _validated_settings(settings)
    target = _settings_path(data_root)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".tmp")
    temporary.write_text(
        json.dumps(normalized, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(target)
    return normalized
