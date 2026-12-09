"""Internal provider contracts for optional offline speech services.

Concrete engines are deliberately not selected here. The desktop app owns
these adapters; users never install or launch providers separately.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable

from .data_paths import reject_reparse_point
from .speech_capabilities import SpeechEngineCapabilities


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

    def capabilities(self) -> SpeechEngineCapabilities:
        """Return no advertised features until a real engine is configured."""
        return SpeechEngineCapabilities.unavailable(self._name, self._capability)

    def speak(self, text: str) -> None:
        raise ProviderUnavailable(self.status().detail)

    def start(self) -> None:
        raise ProviderUnavailable(self.status().detail)

    def stop(self) -> str:
        raise ProviderUnavailable(self.status().detail)


class ChatProviderError(RuntimeError):
    """A safe, user-displayable chat provider error."""


def _normalize_gemma3_messages(messages: list[dict[str, str]]) -> list[dict[str, str]]:
    """Render a valid Gemma 3 dialogue: one leading system block and alternating turns."""
    system_parts: list[str] = []
    turns: list[dict[str, str]] = []
    for item in messages:
        role = item.get("role")
        content = item.get("content")
        if not isinstance(content, str):
            continue
        if role == "system":
            if content.strip():
                system_parts.append(content.strip())
            continue
        if role not in ("user", "assistant"):
            continue
        if turns and turns[-1]["role"] == role:
            turns[-1]["content"] += "\n\n" + content
        else:
            turns.append({"role": role, "content": content})
    if not turns or turns[-1]["role"] != "user":
        raise ChatProviderError("Gemma 3 requires a final user turn.")
    if turns[0]["role"] != "user":
        raise ChatProviderError("Gemma 3 conversation must begin with a user turn.")
    if system_parts:
        return [{"role": "system", "content": "\n\n".join(system_parts)}, *turns]
    return turns


def _merge_adjacent_gemma3_turns(messages: list[dict[str, str]]) -> list[dict[str, str]]:
    """Coalesce selected same-role turns so Gemma always receives alternating roles."""
    merged: list[dict[str, str]] = []
    for item in messages:
        if merged and merged[-1]["role"] == item["role"]:
            merged[-1]["content"] += "\n\n" + item["content"]
        else:
            merged.append(dict(item))
    return merged


class OpenAICompatibleChatProvider:
    """Small OpenAI-compatible chat adapter configured only through environment.

    Supported variables:
      IVAN_AI_BASE_URL (for example https://api.example/v1 or
                        http://127.0.0.1:11434/v1)
      IVAN_AI_MODEL
      IVAN_AI_API_KEY (optional for local servers)
    Secrets are never written to project files or returned to the UI.
    """

    def __init__(
        self,
        environ=None,
        timeout: float = 45.0,
        temperature: float = 0.7,
        context_size: int | None = None,
        max_output_tokens: int = 512,
        chat_template_family: str = "generic",
        seed: int | None = None,
        top_k: int | None = None,
        top_p: float | None = None,
        min_p: float | None = None,
        repeat_penalty: float | None = None,
    ):
        import os
        self._environ = os.environ if environ is None else environ
        self._timeout = timeout
        self._temperature = float(temperature)
        self._context_size = context_size
        self._max_output_tokens = int(max_output_tokens)
        self._chat_template_family = chat_template_family
        self._seed = seed
        self._top_k = None if top_k is None else int(top_k)
        self._top_p = None if top_p is None else float(top_p)
        self._min_p = None if min_p is None else float(min_p)
        self._repeat_penalty = None if repeat_penalty is None else float(repeat_penalty)
        self._last_request_diagnostics = None
        self._last_response_diagnostics = None
        if not 0.0 <= self._temperature <= 2.0:
            raise ValueError("temperature must be between 0.0 and 2.0")
        if self._top_k is not None and self._top_k < 1:
            raise ValueError("top_k must be a positive integer")
        if self._top_p is not None and not 0.0 <= self._top_p <= 1.0:
            raise ValueError("top_p must be between 0.0 and 1.0")
        if self._min_p is not None and not 0.0 <= self._min_p <= 1.0:
            raise ValueError("min_p must be between 0.0 and 1.0")
        if self._repeat_penalty is not None and self._repeat_penalty <= 0.0:
            raise ValueError("repeat_penalty must be greater than 0.0")
        if context_size is not None:
            if context_size < 512 or context_size > 40960:
                raise ValueError("context_size must be between 512 and 40960")
            if self._max_output_tokens < 1 or self._max_output_tokens > context_size:
                raise ValueError("max_output_tokens must be positive and no greater than context_size")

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
        normalized_messages = []
        for item in messages:
            role = item.get("role")
            content = item.get("content")
            if role not in ("system", "user", "assistant") or not isinstance(content, str):
                continue
            if self._context_size is not None and len(content) > 12000:
                raise ChatProviderError(
                    "Сообщение превышает безопасный предел 12 000 символов. "
                    "Оно не было обрезано; сократите его и повторите запрос."
                )
            normalized_messages.append({
                "role": role,
                "content": content if self._context_size is not None else content[:12000],
            })

        if self._chat_template_family == "gemma3":
            normalized_messages = _normalize_gemma3_messages(normalized_messages)
        system_messages = [
            item for item in normalized_messages if item["role"] == "system"
        ]
        conversation_messages = [
            item for item in normalized_messages if item["role"] != "system"
        ]
        user_positions = [
            index for index, item in enumerate(conversation_messages)
            if item["role"] == "user"
        ]
        if not user_positions or not conversation_messages or conversation_messages[-1]["role"] != "user":
            raise ChatProviderError("Не найдено последнее сообщение пользователя.")
        anchor_position = user_positions[0]
        latest_position = user_positions[-1]
        anchor_message = conversation_messages[anchor_position]
        latest_message = conversation_messages[latest_position]

        if self._context_size is None:
            # Preserve established behavior for remote providers; token-aware
            # pruning is deliberately restricted to the managed local server.
            if len(system_messages) > 23:
                system_messages = [system_messages[0], *system_messages[-22:]]
            conversation_budget = max(0, 24 - len(system_messages))
            recent_messages = (
                conversation_messages[-conversation_budget:]
                if conversation_budget else []
            )
            if anchor_message not in recent_messages and conversation_budget > 1:
                recent_messages = [
                    anchor_message,
                    *conversation_messages[-(conversation_budget - 1):],
                ]
        else:
            # User turns are the source of facts and corrections. Preserve all of
            # them when they fit; spend the 24-message allowance on the newest
            # assistant replies only after every user turn is represented.
            # Explicit user requests to remember/save information are durable
            # conversation anchors. They must survive both the 24-message
            # selection window and token-budget pruning; otherwise a later
            # recall question can be sent without the fact it refers to.
            memory_request_pattern = re.compile(
                r"(?iu)(?:\bзапомни(?:те)?\b|\bсохрани(?:те)?\b|"
                r"\bне\s+забудь\b|\bremember\b|\bmemorize\b|"
                r"\bsave\s+(?:this|that|the following)\b)"
            )
            memory_positions = {
                index for index, item in enumerate(conversation_messages)
                if item["role"] == "user"
                and memory_request_pattern.search(item["content"])
            }
            memory_reply_positions = {
                index + 1 for index in memory_positions
                if index + 1 < len(conversation_messages)
                and conversation_messages[index + 1]["role"] == "assistant"
            }
            mandatory_positions = {
                anchor_position, latest_position,
                *memory_positions, *memory_reply_positions
            }
            conversation_budget = 24 - len(system_messages)
            if conversation_budget < len(mandatory_positions):
                raise ChatProviderError(
                    "Первое сообщение, запрос на запоминание и последнее сообщение "
                    "не помещаются в окно истории. Запрос не отправлен."
                )
            if self._chat_template_family == "gemma3":
                # Keep complete user/assistant turns together. Selecting every user
                # message first and dropping old assistant replies creates one huge
                # merged user prompt; Gemma then tries to answer the entire backlog.
                # Preserve the first exchange and explicit memory exchanges, then
                # fill the remaining window with the newest complete exchanges.
                mandatory_pair_starts = set()
                if (
                    len(conversation_messages) > 1
                    and conversation_messages[1]["role"] == "assistant"
                ):
                    mandatory_pair_starts.add(0)
                for index in memory_positions:
                    if (
                        index + 1 < len(conversation_messages)
                        and conversation_messages[index + 1]["role"] == "assistant"
                    ):
                        mandatory_pair_starts.add(index)

                minimum_messages = 2 * len(mandatory_pair_starts) + 1
                if minimum_messages > conversation_budget:
                    raise ChatProviderError(
                        "Первое сообщение, запросы на запоминание и последнее сообщение "
                        "не помещаются в окно истории. Запрос не отправлен."
                    )

                selected_pair_starts = set(mandatory_pair_starts)
                pair_starts = range(len(conversation_messages) - 3, -1, -2)
                for start in pair_starts:
                    if start in selected_pair_starts:
                        continue
                    if 2 * (len(selected_pair_starts) + 1) + 1 > conversation_budget:
                        break
                    selected_pair_starts.add(start)

                recent_messages = []
                for start in sorted(selected_pair_starts):
                    recent_messages.extend(conversation_messages[start:start + 2])
                recent_messages.append(latest_message)
            else:
                user_positions = [
                    index for index, item in enumerate(conversation_messages)
                    if item["role"] == "user"
                ]
                # Preserve the established non-Gemma history policy.
                selected_positions = set(mandatory_positions)
                for index in reversed(user_positions):
                    if len(selected_positions) >= conversation_budget:
                        break
                    selected_positions.add(index)
                for index in range(len(conversation_messages) - 1, -1, -1):
                    if len(selected_positions) >= conversation_budget:
                        break
                    if conversation_messages[index]["role"] == "assistant":
                        selected_positions.add(index)
                recent_messages = [
                    item for index, item in enumerate(conversation_messages)
                    if index in selected_positions
                ]
        clean_messages = [*system_messages, *recent_messages]

        headers = {"Content-Type": "application/json"}
        api_key = self._environ.get("IVAN_AI_API_KEY", "").strip()
        if api_key:
            headers["Authorization"] = "Bearer " + api_key
        base_url = self._environ["IVAN_AI_BASE_URL"].strip().rstrip("/")

        def build_payload(selected_messages, max_tokens=None):
            body = {
                "model": config["model"],
                "messages": selected_messages,
                "temperature": self._temperature,
            }
            if self._top_k is not None:
                body["top_k"] = self._top_k
            if self._top_p is not None:
                body["top_p"] = self._top_p
            if self._min_p is not None:
                body["min_p"] = self._min_p
            if self._repeat_penalty is not None:
                body["repeat_penalty"] = self._repeat_penalty
            if self._context_size is not None:
                body["max_tokens"] = min(
                    self._max_output_tokens,
                    max_tokens if max_tokens is not None else self._max_output_tokens,
                )
                # Normal chat leaves sampling stochastic, matching llama.cpp's
                # default random seed. Diagnostics may opt into a fixed seed.
                if self._seed is not None:
                    body["seed"] = int(self._seed)
            return json.dumps(body).encode("utf-8")

        def count_local_prompt(payload_bytes):
            count_request = Request(
                base_url + "/chat/completions/input_tokens",
                data=payload_bytes,
                headers=headers,
                method="POST",
            )
            try:
                with urlopen(count_request, timeout=self._timeout) as response:
                    count_result = json.loads(response.read().decode("utf-8"))
                input_tokens = count_result.get("input_tokens")
                if (
                    not isinstance(input_tokens, int)
                    or isinstance(input_tokens, bool)
                    or input_tokens < 0
                ):
                    raise ValueError("invalid input_tokens field")
                return input_tokens
            except (HTTPError, URLError, TimeoutError, OSError, ValueError, TypeError, AttributeError, json.JSONDecodeError, UnicodeDecodeError):
                raise ChatProviderError(
                    "Не удалось безопасно проверить размер запроса к локальной модели. "
                    "Запрос не отправлен; проверьте локальный движок и повторите попытку."
                ) from None

        if self._context_size is not None:
            # When the configured generation ceiling equals the context window,
            # reserve the actual prompt first and cap generation to the remaining
            # context. The configured 4096 remains an upper bound, not a promise
            # that 4096 output tokens fit after a non-empty prompt.
            output_ceiling_fills_context = self._max_output_tokens == self._context_size
            input_budget = (
                self._context_size - 1
                if output_ceiling_fills_context
                else self._context_size - self._max_output_tokens
            )
            while True:
                payload = build_payload(clean_messages)
                input_tokens = count_local_prompt(payload)
                if input_tokens <= input_budget:
                    if output_ceiling_fills_context:
                        available_output_tokens = self._context_size - input_tokens
                        payload = build_payload(
                            clean_messages,
                            max_tokens=available_output_tokens,
                        )
                    break

                conversation_only = clean_messages[len(system_messages):]
                if self._chat_template_family == "gemma3":
                    # Gemma pruning removes complete optional pairs below. Keep the
                    # original memory_positions from the unpruned conversation so
                    # their contents remain stable as earlier pairs are removed.
                    mandatory_indexes = {0, len(conversation_only) - 1}
                else:
                    protected_messages = [anchor_message, latest_message]
                    protected_messages.extend(
                        conversation_messages[index]
                        for index in memory_positions | memory_reply_positions
                    )
                    mandatory_indexes = {
                        index for index, item in enumerate(conversation_only)
                        if any(item is protected for protected in protected_messages)
                    }
                if self._chat_template_family == "gemma3":
                    # The selected Gemma history is a sequence of complete
                    # user/assistant pairs followed by the current user message.
                    # Prune the oldest optional pair atomically; never leave its
                    # user prompt detached from its answer or merge unrelated tasks.
                    protected_user_contents = {
                        anchor_message["content"],
                        *(
                            conversation_messages[index]["content"]
                            for index in memory_positions
                        ),
                    }
                    removable_pair_start = next(
                        (
                            index for index in range(0, len(conversation_only) - 1, 2)
                            if conversation_only[index]["content"] not in protected_user_contents
                        ),
                        None,
                    )
                    if removable_pair_start is None:
                        raise ChatProviderError(
                            "Системные инструкции, исходные факты и последнее сообщение "
                            "не помещаются в контекст локальной модели. "
                            "Ничего не было обрезано и запрос не отправлен. "
                            "Сократите последнее сообщение или начните новый диалог."
                        )
                    remove_indexes = {removable_pair_start, removable_pair_start + 1}
                else:
                    # For other provider families, retain the established pruning
                    # policy and its existing role/turn handling.
                    removable_index = next(
                        (
                            index for index, item in enumerate(conversation_only)
                            if item["role"] == "assistant"
                            and index not in mandatory_indexes
                        ),
                        None,
                    )
                    if removable_index is None:
                        removable_index = next(
                            (
                                index for index, item in enumerate(conversation_only)
                                if item["role"] == "user"
                                and index not in mandatory_indexes
                            ),
                            None,
                        )
                    if removable_index is None:
                        raise ChatProviderError(
                            "Системные инструкции, исходные факты и последнее сообщение "
                            "не помещаются в контекст локальной модели. "
                            "Ничего не было обрезано и запрос не отправлен. "
                            "Сократите последнее сообщение или начните новый диалог."
                        )
                    remove_indexes = {removable_index}
                    if conversation_only[removable_index]["role"] == "user":
                        next_index = removable_index + 1
                        if (
                            next_index < len(conversation_only)
                            and conversation_only[next_index]["role"] == "assistant"
                            and next_index not in mandatory_indexes
                        ):
                            remove_indexes.add(next_index)

                remaining_conversation = [
                    item for index, item in enumerate(conversation_only)
                    if index not in remove_indexes
                ]
                clean_messages = [*system_messages, *remaining_conversation]

        payload = build_payload(clean_messages)
        if self._context_size is not None:
            # Keep a secret-free snapshot of the exact post-pruning request so a
            # failed real-model regression can be diagnosed from its CI artifact.
            self._last_request_diagnostics = {
                "input_tokens": input_tokens,
                "input_budget": input_budget,
                "context_size": self._context_size,
                "max_output_tokens": self._max_output_tokens,
                "messages": [dict(item) for item in clean_messages],
            }
        request = Request(
            base_url + "/chat/completions",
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
        except TimeoutError:
            raise ChatProviderError(
                "ИИ-сервер не завершил ответ за установленное время ожидания. "
                "Запрос не считается завершённым; повторите попытку позже."
            ) from None
        except URLError as exc:
            if isinstance(getattr(exc, "reason", None), TimeoutError):
                raise ChatProviderError(
                    "ИИ-сервер не завершил ответ за установленное время ожидания. "
                    "Запрос не считается завершённым; повторите попытку позже."
                ) from None
            raise ChatProviderError(
                "Не удалось связаться с ИИ-сервером. Проверьте адрес и подключение."
            ) from None
        except OSError:
            raise ChatProviderError(
                "Не удалось связаться с ИИ-сервером. Проверьте адрес и подключение."
            ) from None
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise ChatProviderError("ИИ-сервер вернул некорректный ответ.") from None
        try:
            choice = result["choices"][0]
            answer = choice["message"]["content"]
            finish_reason = choice.get("finish_reason")
        except (KeyError, IndexError, TypeError, AttributeError):
            raise ChatProviderError("Ответ сервера не содержит текста сообщения.") from None
        usage = result.get("usage")
        self._last_response_diagnostics = {
            "finish_reason": finish_reason,
            "usage": usage if isinstance(usage, dict) else None,
            "timings": result.get("timings") if isinstance(result.get("timings"), dict) else None,
        }
        if finish_reason == "length":
            raise ChatProviderError(
                "Модель остановила генерацию по техническому лимиту токенов до завершения ответа. "
                "Увеличьте лимит вывода или попросите более короткий ответ."
            )
        if not isinstance(answer, str) or not answer.strip():
            raise ChatProviderError("ИИ-сервер вернул пустой ответ.")
        return answer.strip()


class LocalLlamaServerProvider:
    """Owns a loopback-only llama-server process and its chat lifecycle.

    The runtime must live below runtime_root and the model below managed_root. The model SHA-256 is
    checked before launch. The server is started lazily on the first request;
    callers should invoke close() when the desktop window is closed.
    """

    def __init__(
        self,
        runtime_exe,
        model_path,
        managed_root,
        model_sha256: str,
        context_size: int = 2048,
        max_output_tokens: int | None = None,
        startup_timeout: float = 180.0,
        process_factory=None,
        urlopen_fn=None,
        sleep_fn=None,
        port_factory=None,
        runtime_root=None,
        chat_template_family: str = "generic",
        temperature: float = 0.8,
        seed: int | None = None,
        top_k: int = 64,
        top_p: float = 0.95,
        min_p: float = 0.0,
        repeat_penalty: float = 1.0,
    ):
        import subprocess
        import time
        import urllib.request

        managed_root_input = Path(managed_root)
        model_path_input = Path(model_path)
        runtime_root_input = Path(runtime_root if runtime_root is not None else managed_root)
        runtime_exe_input = Path(runtime_exe)
        # Validate every original lexical path before resolve() can erase a
        # symlink/junction ancestor or a parent-directory traversal component.
        reject_reparse_point(managed_root_input)
        reject_reparse_point(model_path_input)
        reject_reparse_point(runtime_root_input)
        reject_reparse_point(runtime_exe_input)
        self._managed_root = managed_root_input.resolve()
        self._runtime_root = runtime_root_input.resolve()
        self._runtime_exe = self._managed_path(runtime_exe_input, self._runtime_root)
        self._model_path = self._managed_path(model_path_input, self._managed_root)
        self._model_sha256 = model_sha256.lower()
        if len(self._model_sha256) != 64 or any(c not in "0123456789abcdef" for c in self._model_sha256):
            raise ValueError("A valid model SHA-256 is required")
        if context_size < 512 or context_size > 40960:
            raise ValueError("context_size must be between 512 and 40960")
        if max_output_tokens is None:
            max_output_tokens = min(4096, context_size // 2)
        if max_output_tokens < 1 or max_output_tokens > context_size:
            raise ValueError("max_output_tokens must be positive and no greater than context_size")
        self._context_size = context_size
        self._max_output_tokens = int(max_output_tokens)
        if chat_template_family not in ("generic", "gemma3"):
            raise ValueError("Unsupported local model chat-template family")
        self._chat_template_family = chat_template_family
        self._temperature = float(temperature)
        if not 0.0 <= self._temperature <= 2.0:
            raise ValueError("temperature must be between 0.0 and 2.0")
        self._top_k = int(top_k)
        self._top_p = float(top_p)
        self._min_p = float(min_p)
        self._repeat_penalty = float(repeat_penalty)
        if self._top_k < 1:
            raise ValueError("top_k must be a positive integer")
        if not 0.0 <= self._top_p <= 1.0:
            raise ValueError("top_p must be between 0.0 and 1.0")
        if not 0.0 <= self._min_p <= 1.0:
            raise ValueError("min_p must be between 0.0 and 1.0")
        if self._repeat_penalty <= 0.0:
            raise ValueError("repeat_penalty must be greater than 0.0")
        self._seed = seed
        self._startup_timeout = startup_timeout
        self._process_factory = process_factory or subprocess.Popen
        self._urlopen = urlopen_fn or urllib.request.urlopen
        self._sleep = sleep_fn or time.sleep
        self._port_factory = port_factory or self._find_free_loopback_port
        self._process = None
        self._base_url = None
        self._api_key = None
        self._chat_provider = None
        self._lock = __import__("threading").RLock()

    @staticmethod
    def _managed_path(path, managed_root):
        from pathlib import Path
        root = Path(managed_root).resolve()
        candidate = Path(path).resolve()
        if not candidate.is_relative_to(root):
            raise ValueError("Asset path must stay inside its trusted root directory")
        return candidate

    @staticmethod
    def _find_free_loopback_port():
        import socket
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.bind(("127.0.0.1", 0))
            return listener.getsockname()[1]

    def _verify_model(self):
        import hashlib
        # Paths may have been replaced after provider construction. Recheck the
        # resolved roots and assets immediately before touching files or launch.
        try:
            for path in (
                self._runtime_root,
                self._managed_root,
                self._runtime_exe,
                self._model_path,
            ):
                reject_reparse_point(path)
        except (OSError, ValueError):
            raise ChatProviderError(
                "Пути локального движка или модели изменились либо стали небезопасными. Запуск отменён."
            ) from None
        if not self._runtime_exe.is_file():
            raise ChatProviderError("Локальный движок llama-server не найден.")
        if not self._model_path.is_file():
            raise ChatProviderError("Файл локальной модели не найден.")
        digest = hashlib.sha256()
        with self._model_path.open("rb") as model:
            for chunk in iter(lambda: model.read(1024 * 1024), b""):
                digest.update(chunk)
        if digest.hexdigest() != self._model_sha256:
            raise ChatProviderError("Контрольная сумма локальной модели не совпадает. Запуск отменён.")

    def _create_server_process(self, options):
        """Launch external runtime without inheriting PyInstaller's DLL directory."""
        import sys

        if sys.platform != "win32" or not getattr(sys, "frozen", False):
            return self._process_factory(**options)

        import ctypes

        try:
            set_dll_directory = ctypes.windll.kernel32.SetDllDirectoryW
        except (AttributeError, OSError) as exc:
            raise OSError("Unable to access the Windows DLL search-path API") from exc

        if not set_dll_directory(None):
            raise OSError("Unable to clear the inherited PyInstaller DLL directory")

        process = None
        launch_error = None
        try:
            process = self._process_factory(**options)
        except BaseException as exc:
            launch_error = exc

        try:
            bundle_dir = getattr(sys, "_MEIPASS", None)
            if not bundle_dir or not set_dll_directory(str(bundle_dir)):
                raise OSError("Unable to restore the PyInstaller DLL directory")
        except BaseException as restore_error:
            if process is not None:
                # Take ownership before attempting cleanup. If both termination
                # strategies fail, _start_locked must retain this handle so a
                # later close() can retry instead of orphaning the child.
                self._process = process
                stopped = False
                try:
                    process.terminate()
                    process.wait(timeout=5)
                    stopped = True
                except Exception:
                    try:
                        process.kill()
                        process.wait(timeout=5)
                        stopped = True
                    except Exception:
                        pass
                if stopped:
                    self._process = None
                else:
                    try:
                        if process.poll() is not None:
                            self._process = None
                    except Exception:
                        # An uncertain process state is still owned by Ivan.
                        self._process = process
            if launch_error is not None:
                raise launch_error
            raise OSError("Unable to restore the application DLL search path") from restore_error

        if launch_error is not None:
            raise launch_error
        return process

    def _start_locked(self):
        import os
        import secrets
        import subprocess
        import time
        from urllib.error import URLError
        from urllib.request import Request

        if self._process is not None and self._process.poll() is None:
            if self._chat_provider is not None:
                return
            raise ChatProviderError(
                "Локальный движок ИИ ещё не готов к запросам. Закройте его и повторите попытку."
            )
        self._verify_model()
        port = int(self._port_factory())
        if not 1 <= port <= 65535:
            raise ChatProviderError("Не удалось выбрать локальный порт.")
        self._api_key = secrets.token_urlsafe(32)
        self._base_url = f"http://127.0.0.1:{port}"
        command = [
            str(self._runtime_exe), "--model", str(self._model_path),
            "--host", "127.0.0.1", "--port", str(port),
            "--api-key", self._api_key, "--ctx-size", str(self._context_size),
            "--parallel", "1", "--n-gpu-layers", "0", "--reasoning", "auto",
        ]
        options = {
            "args": command,
            "shell": False,
            "cwd": str(self._managed_root),
            "stdin": subprocess.DEVNULL,
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
        }
        output_streams = []
        if hasattr(subprocess, "CREATE_NO_WINDOW"):
            options["creationflags"] = subprocess.CREATE_NO_WINDOW
        try:
            if os.environ.get("IVAN_AI_CI_CAPTURE_SERVER_OUTPUT", "").strip() == "1":
                # Opt-in only for hosted CI diagnostics. Normal desktop launches keep
                # stdout/stderr detached and never open a technical console.
                stdout_stream = (self._managed_root / "local-server-stdout.log").open("wb")
                output_streams.append(stdout_stream)
                stderr_stream = (self._managed_root / "local-server-stderr.log").open("wb")
                output_streams.append(stderr_stream)
                options["stdout"] = stdout_stream
                options["stderr"] = stderr_stream
            self._process = self._create_server_process(options)
        except OSError:
            # A spawned child may still be alive when DLL-path restoration and
            # both cleanup attempts fail. Preserve ownership for close() retry.
            process = self._process
            if process is not None:
                try:
                    if process.poll() is not None:
                        self._process = None
                except Exception:
                    pass
            self._chat_provider = None
            self._base_url = None
            self._api_key = None
            raise ChatProviderError("Не удалось запустить локальный движок ИИ.") from None
        finally:
            for stream in output_streams:
                try:
                    stream.close()
                except OSError:
                    pass

        deadline = time.monotonic() + self._startup_timeout
        while time.monotonic() < deadline:
            if self._process.poll() is not None:
                self._process = None
                raise ChatProviderError("Локальный движок ИИ завершился во время запуска.")
            try:
                request = Request(self._base_url + "/health")
                with self._urlopen(request, timeout=2) as response:
                    if getattr(response, "status", 200) == 200:
                        env = {
                            "IVAN_AI_BASE_URL": self._base_url + "/v1",
                            "IVAN_AI_MODEL": "local-model",
                            "IVAN_AI_API_KEY": self._api_key,
                        }
                        self._chat_provider = OpenAICompatibleChatProvider(
                            environ=env,
                            # A complete local CPU answer can take many minutes.
                            # Allow a generous 45-minute window without truncating generation.
                            timeout=2700.0,
                            temperature=self._temperature,
                            context_size=self._context_size,
                            max_output_tokens=self._max_output_tokens,
                            chat_template_family=self._chat_template_family,
                            seed=self._seed,
                            top_k=self._top_k,
                            top_p=self._top_p,
                            min_p=self._min_p,
                            repeat_penalty=self._repeat_penalty,
                        )
                        return
            except Exception:
                pass
            self._sleep(0.5)
        startup_error = ChatProviderError(
            "Локальный движок ИИ не запустился за отведённое время."
        )
        try:
            self.close()
        except Exception as cleanup_error:
            # Cleanup is secondary: never replace the actionable startup
            # failure with a shutdown exception. close() retains ownership
            # when the child may still be alive, allowing a later retry.
            startup_error.add_note(
                f"Дополнительно не удалось остановить процесс после тайм-аута: "
                f"{cleanup_error!r}"
            )
        raise startup_error

    def complete(self, messages: list[dict[str, str]]) -> str:
        # Keep shutdown from terminating the child while an HTTP request is
        # still using it. The RLock also protects lazy startup and serializes
        # requests against close(); close() waits for the active completion.
        with self._lock:
            self._start_locked()
            provider = self._chat_provider
            return provider.complete(messages)

    def close(self):
        with self._lock:
            process = self._process
            if process is None:
                self._chat_provider = None
                self._base_url = None
                self._api_key = None
                return
            if process.poll() is not None:
                self._process = None
                self._chat_provider = None
                self._base_url = None
                self._api_key = None
                return
            try:
                process.terminate()
                process.wait(timeout=10)
            except Exception:
                try:
                    process.kill()
                    process.wait(timeout=5)
                except Exception:
                    # Keep the process handle so a later close attempt can retry.
                    if process.poll() is None:
                        raise ChatProviderError(
                            "Не удалось гарантированно остановить локальный движок ИИ."
                        ) from None
            if process.poll() is None:
                # Do not discard ownership until the OS confirms process exit.
                raise ChatProviderError(
                    "Не удалось гарантированно остановить локальный движок ИИ."
                )
            self._process = None
            self._chat_provider = None
            self._base_url = None
            self._api_key = None

    def configuration(self) -> dict[str, object]:
        return {
            "configured": self._runtime_exe.is_file() and self._model_path.is_file(),
            "base_url_set": True,
            "model_set": True,
            "api_key_set": True,
            "model": self._model_path.name,
            "local": True,
        }

    def status(self) -> ProviderStatus:
        with self._lock:
            running = self._process is not None and self._process.poll() is None
            ready = running and self._chat_provider is not None
            if ready:
                detail = "Локальная модель запущена"
            elif running:
                detail = "Локальный движок запущен, но ещё не готов"
            else:
                detail = "Локальная модель ещё не запущена"
            return ProviderStatus(
                name="llama.cpp",
                available=ready,
                detail=detail,
            )
