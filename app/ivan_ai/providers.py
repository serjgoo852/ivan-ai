"""Internal provider contracts for optional offline speech services.

Concrete engines are deliberately not selected here. The desktop app owns
these adapters; users never install or launch providers separately.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


class ProviderUnavailable(RuntimeError):
    """Raised when an optional provider is not installed or not ready."""


@dataclass(frozen=True)
class ProviderStatus:
    name: str
    available: bool
    detail: str = ""


@runtime_checkable
class SpeechSynthesizer(Protocol):
    def status(self) -> ProviderStatus: ...
    def speak(self, text: str) -> None: ...
    def stop(self) -> None: ...


@runtime_checkable
class SpeechRecognizer(Protocol):
    def status(self) -> ProviderStatus: ...
    def start(self) -> None: ...
    def stop(self) -> str: ...


class UnconfiguredSpeechProvider:
    """Safe placeholder until a licensed engine/model is selected."""

    def __init__(self, name: str, capability: str):
        self._name = name
        self._capability = capability

    def status(self) -> ProviderStatus:
        return ProviderStatus(
            name=self._name,
            available=False,
            detail=f"{self._capability} ещё не настроен",
        )

    def speak(self, text: str) -> None:
        raise ProviderUnavailable(self.status().detail)

    def start(self) -> None:
        raise ProviderUnavailable(self.status().detail)

    def stop(self) -> str:
        raise ProviderUnavailable(self.status().detail)
