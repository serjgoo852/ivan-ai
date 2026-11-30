"""Validated, UI-safe capability descriptions for speech engines."""
from __future__ import annotations

from dataclasses import dataclass
import math
import re
from typing import Any

_LOCALE_RE = re.compile(r"^[a-z]{2,3}(?:-[A-Z]{2})?$")
_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$")


def _identifier(value: str, field: str) -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value) or ".." in value:
        raise ValueError(f"{field} must be a safe identifier")
    return value


def _locale(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("locale must be a string")
    parts = value.replace("_", "-").split("-")
    if len(parts) not in (1, 2) or any(not part for part in parts):
        raise ValueError("locale must be a language code such as ru or en-US")
    normalized = parts[0].lower() + (("-" + parts[1].upper()) if len(parts) == 2 else "")
    if not _LOCALE_RE.fullmatch(normalized):
        raise ValueError("locale must be a language code such as ru or en-US")
    return normalized


@dataclass(frozen=True)
class SpeechVoiceOption:
    voice_id: str
    display_name: str

    def __post_init__(self):
        _identifier(self.voice_id, "voice_id")
        if not isinstance(self.display_name, str) or not self.display_name.strip() or len(self.display_name) > 100:
            raise ValueError("display_name must contain 1-100 characters")

    def to_dict(self) -> dict[str, str]:
        return {"voice_id": self.voice_id, "display_name": self.display_name}


@dataclass(frozen=True)
class SpeechLanguageCapability:
    locale: str
    voices: tuple[SpeechVoiceOption, ...] = ()

    def __post_init__(self):
        object.__setattr__(self, "locale", _locale(self.locale))
        if not isinstance(self.voices, tuple) or any(not isinstance(v, SpeechVoiceOption) for v in self.voices):
            raise ValueError("voices must be a tuple of SpeechVoiceOption values")
        ids = [voice.voice_id for voice in self.voices]
        if len(ids) != len(set(ids)):
            raise ValueError("voice identifiers must be unique within a language")

    def to_dict(self) -> dict[str, Any]:
        return {"locale": self.locale, "voices": [voice.to_dict() for voice in self.voices]}


@dataclass(frozen=True)
class SpeechNumericControl:
    control_id: str
    display_name: str
    minimum: float
    maximum: float
    default: float
    step: float = 0.1
    unit: str = ""

    def __post_init__(self):
        _identifier(self.control_id, "control_id")
        if not isinstance(self.display_name, str) or not self.display_name.strip() or len(self.display_name) > 100:
            raise ValueError("display_name must contain 1-100 characters")
        values = (self.minimum, self.maximum, self.default, self.step)
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in values):
            raise ValueError("numeric control bounds must be finite numbers")
        if self.minimum >= self.maximum or self.step <= 0 or not self.minimum <= self.default <= self.maximum:
            raise ValueError("numeric control range/default/step is invalid")
        if not isinstance(self.unit, str) or len(self.unit) > 20:
            raise ValueError("unit must be a short string")

    def to_dict(self) -> dict[str, Any]:
        return {
            "control_id": self.control_id, "display_name": self.display_name,
            "minimum": self.minimum, "maximum": self.maximum, "default": self.default,
            "step": self.step, "unit": self.unit,
        }


@dataclass(frozen=True)
class SpeechEngineCapabilities:
    engine_id: str
    display_name: str
    available: bool
    languages: tuple[SpeechLanguageCapability, ...] = ()
    numeric_controls: tuple[SpeechNumericControl, ...] = ()
    presets: tuple[str, ...] = ()
    supports_streaming: bool = False
    supports_sample_generation: bool = False
    engine_version: str = ""

    def __post_init__(self):
        _identifier(self.engine_id, "engine_id")
        if not isinstance(self.display_name, str) or not self.display_name.strip() or len(self.display_name) > 100:
            raise ValueError("display_name must contain 1-100 characters")
        if not isinstance(self.available, bool):
            raise ValueError("available must be boolean")
        if not isinstance(self.languages, tuple) or any(not isinstance(v, SpeechLanguageCapability) for v in self.languages):
            raise ValueError("languages must be a tuple of SpeechLanguageCapability values")
        locales = [language.locale for language in self.languages]
        if len(locales) != len(set(locales)):
            raise ValueError("language locales must be unique")
        if not isinstance(self.numeric_controls, tuple) or any(not isinstance(v, SpeechNumericControl) for v in self.numeric_controls):
            raise ValueError("numeric_controls must be a tuple of SpeechNumericControl values")
        control_ids = [control.control_id for control in self.numeric_controls]
        if len(control_ids) != len(set(control_ids)):
            raise ValueError("numeric control identifiers must be unique")
        if not isinstance(self.presets, tuple) or any(not isinstance(v, str) or not _ID_RE.fullmatch(v) for v in self.presets):
            raise ValueError("presets must be a tuple of safe identifiers")
        if len(self.presets) != len(set(self.presets)):
            raise ValueError("presets must be unique")
        if not isinstance(self.supports_streaming, bool) or not isinstance(self.supports_sample_generation, bool):
            raise ValueError("feature flags must be boolean")
        if not isinstance(self.engine_version, str) or len(self.engine_version) > 50:
            raise ValueError("engine_version must be a short string")
        if not self.available and (self.languages or self.numeric_controls or self.presets or self.supports_streaming or self.supports_sample_generation):
            raise ValueError("unavailable engines cannot advertise active capabilities")

    @classmethod
    def unavailable(cls, engine_id: str, display_name: str) -> "SpeechEngineCapabilities":
        return cls(engine_id=engine_id, display_name=display_name, available=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "engine_id": self.engine_id, "display_name": self.display_name,
            "available": self.available, "engine_version": self.engine_version,
            "languages": [language.to_dict() for language in self.languages],
            "numeric_controls": [control.to_dict() for control in self.numeric_controls],
            "presets": list(self.presets), "supports_streaming": self.supports_streaming,
            "supports_sample_generation": self.supports_sample_generation,
        }
