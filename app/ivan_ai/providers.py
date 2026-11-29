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


class ChatProviderError(RuntimeError):
    """A safe, user-displayable chat provider error."""


class OpenAICompatibleChatProvider:
    """Small OpenAI-compatible chat adapter configured only through environment.

    Supported variables:
      IVAN_AI_BASE_URL (for example https://api.example/v1 or
                        http://127.0.0.1:11434/v1)
      IVAN_AI_MODEL
      IVAN_AI_API_KEY (optional for local servers)
    Secrets are never written to project files or returned to the UI.
    """

    def __init__(self, environ=None, timeout: float = 45.0):
        import os
        self._environ = os.environ if environ is None else environ
        self._timeout = timeout

    def configuration(self) -> dict[str, object]:
        base_url = self._environ.get("IVAN_AI_BASE_URL", "").strip().rstrip("/")
        model = self._environ.get("IVAN_AI_MODEL", "").strip()
        return {
            "configured": bool(base_url and model),
            "base_url_set": bool(base_url),
            "model_set": bool(model),
            "api_key_set": bool(self._environ.get("IVAN_AI_API_KEY", "").strip()),
            "model": model if model else "",
        }

    def complete(self, messages: list[dict[str, str]]) -> str:
        import json
        from urllib.error import HTTPError, URLError
        from urllib.request import Request, urlopen

        config = self.configuration()
        if not config["configured"]:
            raise ChatProviderError(
                "ИИ ещё не настроен. Нужны адрес совместимого сервера и название модели."
            )
        clean_messages = []
        for item in messages[-24:]:
            role = item.get("role")
            content = item.get("content")
            if role not in ("system", "user", "assistant") or not isinstance(content, str):
                continue
            clean_messages.append({"role": role, "content": content[:12000]})
        if not clean_messages or clean_messages[-1]["role"] != "user":
            raise ChatProviderError("Не найдено последнее сообщение пользователя.")
        payload = json.dumps({
            "model": config["model"],
            "messages": clean_messages,
            "temperature": 0.7,
        }).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        api_key = self._environ.get("IVAN_AI_API_KEY", "").strip()
        if api_key:
            headers["Authorization"] = "Bearer " + api_key
        request = Request(
            self._environ["IVAN_AI_BASE_URL"].strip().rstrip("/") + "/chat/completions",
            data=payload,
            headers=headers,
            method="POST",
        )
        try:
            with urlopen(request, timeout=self._timeout) as response:
                result = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            if exc.code in (401, 403):
                raise ChatProviderError("Сервер отклонил ключ доступа. Проверьте настройки провайдера.") from None
            if exc.code == 429:
                raise ChatProviderError("Провайдер временно ограничил запросы. Попробуйте позже.") from None
            raise ChatProviderError(f"Ошибка ИИ-сервера: HTTP {exc.code}.") from None
        except (URLError, TimeoutError, OSError):
            raise ChatProviderError("Не удалось связаться с ИИ-сервером. Проверьте адрес и подключение.") from None
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise ChatProviderError("ИИ-сервер вернул некорректный ответ.") from None
        try:
            answer = result["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise ChatProviderError("Ответ сервера не содержит текста сообщения.") from None
        if not isinstance(answer, str) or not answer.strip():
            raise ChatProviderError("ИИ-сервер вернул пустой ответ.")
        return answer.strip()
