"""Real llama-server integration smoke test for the pinned Windows CI workflow."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# GitHub Windows runners may default to cp1252; Russian model output must remain printable.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

from app.ivan_ai.providers import ChatProviderError, LocalLlamaServerProvider  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runtime", required=True, type=Path)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--managed-root", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument(
        "--transcript",
        type=Path,
        default=Path("provider-conversation-smoke.json"),
    )
    args = parser.parse_args()
    diagnostics_path = args.transcript.with_name("ivan-bridge-diagnostics.log")
    os.environ["IVAN_AI_DIAGNOSTICS_FILE"] = str(diagnostics_path.resolve())
    os.environ["IVAN_AI_CI_VERBOSE_DIAGNOSTICS"] = "1"
    os.environ["IVAN_AI_CI_CAPTURE_SERVER_OUTPUT"] = "1"

    provider = LocalLlamaServerProvider(
        runtime_exe=args.runtime,
        model_path=args.model,
        managed_root=args.managed_root,
        model_sha256=args.sha256,
        context_size=2048,
        startup_timeout=240,
    )
    transcript: list[dict[str, object]] = []
    try:
        arithmetic_messages = [
            {"role": "user", "content": "Ответь строго одним числом: сколько будет 6 умножить на 7?"}
        ]
        arithmetic_answer = provider.complete(arithmetic_messages)
        if "42" not in arithmetic_answer:
            raise RuntimeError(
                f"Local provider returned an unexpected arithmetic answer: {arithmetic_answer!r}"
            )
        transcript.append({
            "case": "arithmetic",
            "messages": arithmetic_messages,
            "assistant": arithmetic_answer,
        })
        if not provider.status().available:
            raise RuntimeError("Provider did not report a running local server after completion")
        print("PASS: LocalLlamaServerProvider started llama-server and completed an authenticated local chat request.")
        print(f"Arithmetic response: {arithmetic_answer}")

        # Compare system-prompt and conversation-history variants at deterministic sampling.
        # This is diagnostic only: production chat code is not modified here.
        from urllib.request import Request, urlopen
        import re
        from app.ivan_ai.main import IvanBridge

        user_prompt = "Ответь только числом: сколько будет 17 + 25?"
        full_system = (
            "Reply in the language used in the user's latest message, "
            "unless the user explicitly requests another language. "
            "The application interface language is independent and must "
            "not determine the reply language. Never change application "
            "language settings because of a message."
        )
        greeting_history = [
            {"role": "user", "content": "Привет. Ответь кратко."},
            {"role": "assistant", "content": "Здравствуйте."},
        ]
        variants = {
            "no_system": [{"role": "user", "content": user_prompt}],
            "russian_language_only": [
                {"role": "system", "content": "Отвечай по-русски."},
                {"role": "user", "content": user_prompt},
            ],
            "short_system": [
                {"role": "system", "content": "Отвечай на языке пользователя. Выполняй его инструкции."},
                {"role": "user", "content": user_prompt},
            ],
            "full_gui_system": [
                {"role": "system", "content": full_system},
                {"role": "user", "content": user_prompt},
            ],
            "history_greeting_no_system": greeting_history + [
                {"role": "user", "content": user_prompt},
            ],
            "history_neutral_no_system": [
                {"role": "user", "content": "Назови основной цвет чистого снега."},
                {"role": "assistant", "content": "Белый."},
                {"role": "user", "content": user_prompt},
            ],
            "history_math_no_system": [
                {"role": "user", "content": "Сколько будет 2 + 2?"},
                {"role": "assistant", "content": "4."},
                {"role": "user", "content": user_prompt},
            ],
            "history_user_only": [
                {"role": "user", "content": "Привет."},
                {"role": "user", "content": user_prompt},
            ],
            "history_system_first": [
                {"role": "system", "content": full_system},
            ] + greeting_history + [{"role": "user", "content": user_prompt}],
            "history_system_after_assistant": greeting_history + [
                {"role": "system", "content": full_system},
                {"role": "user", "content": user_prompt},
            ],
            "russian_system_with_assistant_history": [
                {"role": "system", "content": "Отвечай по-русски."},
            ] + greeting_history + [{"role": "user", "content": user_prompt}],
            "no_system_with_assistant_history_removed": [
                {"role": "user", "content": user_prompt},
            ],
            "russian_system_with_assistant_history_removed": [
                {"role": "system", "content": "Отвечай по-русски."},
                {"role": "user", "content": user_prompt},
            ],
            "full_system_without_assistant_history": [
                {"role": "system", "content": full_system},
                {"role": "user", "content": "Привет. Ответь кратко."},
                {"role": "user", "content": user_prompt},
            ],
            "russian_system_without_assistant_history": [
                {"role": "system", "content": "Отвечай по-русски."},
                {"role": "user", "content": "Привет. Ответь кратко."},
                {"role": "user", "content": user_prompt},
            ],
            "russian_system_with_assistant_history_alt": [
                {"role": "system", "content": "Отвечай по-русски."},
                {"role": "user", "content": "Назови основной цвет чистого снега."},
                {"role": "assistant", "content": "Белый."},
                {"role": "user", "content": user_prompt},
            ],
            "russian_system_with_assistant_math_history": [
                {"role": "system", "content": "Отвечай по-русски."},
                {"role": "user", "content": "Сколько будет 2 + 2?"},
                {"role": "assistant", "content": "4."},
                {"role": "user", "content": user_prompt},
            ],
            "english_system_english_task": [
                {"role": "system", "content": "Answer in English."},
                {"role": "user", "content": "What is 17 + 25? Reply with only the number."},
            ],
            "english_system_with_history": [
                {"role": "system", "content": "Answer in English."},
                {"role": "user", "content": "What is the capital of France?"},
                {"role": "assistant", "content": "Paris."},
                {"role": "user", "content": "What is 17 + 25? Reply with only the number."},
            ],
        }
        passed_variants = []
        for variant_name, variant_messages in variants.items():
            answers = []
            for repetition in range(1, 4):
                payload = json.dumps({
                    "model": "local-model",
                    "messages": variant_messages,
                    "temperature": 0.0,
                    "max_tokens": 48,
                }).encode("utf-8")
                request = Request(
                    provider._base_url + "/v1/chat/completions",
                    data=payload,
                    headers={
                        "Content-Type": "application/json",
                        "Authorization": "Bearer " + provider._api_key,
                    },
                    method="POST",
                )
                with urlopen(request, timeout=120) as response:
                    result = json.loads(response.read().decode("utf-8"))
                answer = str(result["choices"][0]["message"]["content"]).strip()
                passed = bool(re.search(r"(?<!\d)42(?!\d)", answer))
                answers.append(passed)
                transcript.append({
                    "case": "gui_system_prompt_and_history_probe",
                    "variant": variant_name,
                    "repetition": repetition,
                    "messages": variant_messages,
                    "temperature": 0.0,
                    "assistant": answer,
                    "expected_42": passed,
                })
                print(
                    f"Prompt/history probe variant={variant_name}, run={repetition}: "
                    f"{'PASS' if passed else 'MISMATCH'}; answer={answer!r}"
                )
            if all(answers):
                passed_variants.append(variant_name)

        # Exercise the actual production bridge message preparation, without changing it.
        bridge_cases = {
            "ivan_bridge_current_prompt_no_history": (
                [{"role": "user", "content": user_prompt}], None
            ),
            "ivan_bridge_current_prompt_with_history": (
                greeting_history + [{"role": "user", "content": user_prompt}], None
            ),
            "ivan_bridge_concise_russian_prompt_with_history": (
                greeting_history + [{"role": "user", "content": user_prompt}],
                "Отвечай по-русски.",
            ),
            "ivan_bridge_concise_english_prompt_with_history": (
                [
                    {"role": "user", "content": "What is the capital of France?"},
                    {"role": "assistant", "content": "Paris."},
                    {"role": "user", "content": "What is 17 + 25? Reply with only the number."},
                ],
                "Answer in English.",
            ),
        }
        for case_name, (case_messages, system_prompt) in bridge_cases.items():
            answers = []
            bridge = IvanBridge(chat_provider=provider, system_prompt=system_prompt)
            for repetition in range(1, 4):
                result = bridge.chat(case_messages)
                answer = str(result.get("answer", result.get("error", ""))).strip()
                passed = bool(result.get("ok")) and bool(
                    re.search(r"(?<!\d)42(?!\d)", answer)
                )
                answers.append(passed)
                transcript.append({
                    "case": "ivan_bridge_real_chat_path",
                    "variant": case_name,
                    "repetition": repetition,
                    "messages": case_messages,
                    "system_prompt": bridge._system_prompt_for_message(case_messages[-1]["content"]),
                    "assistant": answer,
                    "expected_42": passed,
                })
                print(
                    f"IvanBridge probe variant={case_name}, run={repetition}: "
                    f"{'PASS' if passed else 'MISMATCH'}; answer={answer!r}"
                )
            if all(answers):
                passed_variants.append(case_name)

        required_bridge_variants = {
            "ivan_bridge_current_prompt_no_history",
            "ivan_bridge_current_prompt_with_history",
            "ivan_bridge_concise_russian_prompt_with_history",
            "ivan_bridge_concise_english_prompt_with_history",
        }
        missing_bridge_variants = sorted(required_bridge_variants - set(passed_variants))
        if missing_bridge_variants:
            raise RuntimeError(
                "Required IvanBridge arithmetic regression variants failed: "
                + ", ".join(missing_bridge_variants)
            )

        # Regression gate for the actual default production prompt through IvanBridge.
        # Three deterministic repeats prevent a one-off lucky answer from passing.
        default_prompt_bridge = IvanBridge(chat_provider=provider)
        default_prompt_answers = []
        for repetition in range(1, 4):
            result = default_prompt_bridge.chat([
                {"role": "user", "content": user_prompt},
            ])
            answer = str(result.get("answer", result.get("error", ""))).strip()
            passed = bool(result.get("ok")) and bool(
                re.search(r"(?<!\d)42(?!\d)", answer)
            )
            default_prompt_answers.append(passed)
            transcript.append({
                "case": "ivan_bridge_default_production_prompt_arithmetic",
                "repetition": repetition,
                "system_prompt": default_prompt_bridge._system_prompt_for_message(user_prompt),
                "messages": [{"role": "user", "content": user_prompt}],
                "assistant": answer,
                "expected_42": passed,
            })
            print(
                f"IvanBridge default-prompt arithmetic run={repetition}: "
                f"{'PASS' if passed else 'MISMATCH'}; answer={answer!r}"
            )
            if not passed:
                raise RuntimeError(
                    "Default IvanBridge production prompt failed arithmetic "
                    f"regression run {repetition}: {answer!r}"
                )

        # Diagnostic A/B: measure whether an explicit Russian orthography
        # self-check improves the pinned 4B model without changing production
        # behavior or weakening any existing regression gate.
        orthography_prompts = (
            (
                "missing_vowels",
                "Вставь пропущенные буквы: с_бака, тр_ва, м_роз. Запиши все три слова.",
                r"(?i)собака.*трава.*мороз",
                (),
            ),
            (
                "mineral_phrase_inflection",
                "Закончи предложение грамотно: «Корень всасывает воду и минеральные ...». Вставь правильную форму последнего слова.",
                r"(?i)минеральные\s+вещества",
                (r"(?i)минеральные\s+веществ[ыи]",),
            ),
            (
                "plant_answer",
                "Какая часть растения впитывает воду из почвы? Ответь одним коротким предложением.",
                r"(?i)корень",
                (r"(?i)веществ[ыи]",),
            ),
            (
                "antonym",
                "Подбери слово с противоположным значением к слову «смелый».",
                r"(?i)труслив|робк",
                (r"(?i)скуласт",),
            ),
        )
        orthography_systems = {
            "baseline_russian": "Отвечай по-русски.",
            "russian_orthography_self_check": (
                "Отвечай по-русски. Соблюдай нормы русской орфографии и грамматики. "
                "Перед отправкой проверь написание слов и окончания. Отвечай кратко и по существу."
            ),
        }
        for variant_name, system_text in orthography_systems.items():
            for case_name, prompt_text, expected_pattern, forbidden_patterns in orthography_prompts:
                case_messages = [
                    {"role": "system", "content": system_text},
                    {"role": "user", "content": prompt_text},
                ]
                bridge = IvanBridge(chat_provider=provider, system_prompt=system_text)
                for repetition in range(1, 3):
                    result = bridge.chat(case_messages)
                    answer = str(result.get("answer", result.get("error", ""))).strip()
                    matched = bool(re.search(expected_pattern, answer))
                    forbidden = any(re.search(pattern, answer) for pattern in forbidden_patterns)
                    passed = bool(result.get("ok")) and matched and not forbidden
                    transcript.append({
                        "case": "russian_orthography_ab_probe",
                        "variant": variant_name,
                        "test": case_name,
                        "repetition": repetition,
                        "system_prompt": system_text,
                        "messages": case_messages,
                        "assistant": answer,
                        "expected_pattern": expected_pattern,
                        "forbidden_patterns": list(forbidden_patterns),
                        "passed": passed,
                    })
                    print(
                        f"Russian orthography A/B variant={variant_name}, test={case_name}, "
                        f"run={repetition}: {'PASS' if passed else 'MISMATCH'}; answer={answer!r}"
                    )

        local_chat_provider = getattr(provider, "_chat_provider", None)
        local_temperature = getattr(local_chat_provider, "_temperature", None)
        if local_temperature != 0.0:
            raise RuntimeError(
                "LocalLlamaServerProvider must use deterministic temperature 0.0; "
                f"received {local_temperature!r}"
            )

        # Live tokenizer guard: 12,000 characters are below the hard character
        # cap, but Qwen3 tokenizes this payload beyond the 1,536-token input
        # budget (2,048 context minus 512 reserved output tokens). The provider
        # must reject after the real tokenizer count and must never call inference.
        import urllib.request

        original_urlopen = urllib.request.urlopen
        oversized_request_urls: list[str] = []

        def track_oversized_request(request, *args, **kwargs):
            oversized_request_urls.append(request.full_url)
            return original_urlopen(request, *args, **kwargs)

        urllib.request.urlopen = track_oversized_request
        oversized_error = None
        try:
            try:
                # Match the already-verified tokenizer probe: spaced tokens
                # avoid pathological character repetition that can tokenize cheaply.
                oversized_text = ("x " * 6000)[:12000]
                local_chat_provider.complete([
                    {"role": "system", "content": "Answer briefly."},
                    {"role": "user", "content": oversized_text},
                ])
            except ChatProviderError as exc:
                oversized_error = str(exc)
        finally:
            urllib.request.urlopen = original_urlopen

        token_count_calls = [
            url for url in oversized_request_urls
            if url.endswith("/chat/completions/input_tokens")
        ]
        inference_calls = [
            url for url in oversized_request_urls
            if url.endswith("/chat/completions")
            and not url.endswith("/chat/completions/input_tokens")
        ]
        if oversized_error is None or "не помещаются в контекст" not in oversized_error:
            raise RuntimeError(
                "Live 12,000-character Qwen3 prompt was not rejected by the context budget: "
                f"{oversized_error!r}"
            )
        if len(token_count_calls) != 1 or inference_calls:
            raise RuntimeError(
                "Oversized prompt did not fail closed after exactly one tokenizer check: "
                f"token_count_calls={len(token_count_calls)}, inference_calls={len(inference_calls)}"
            )
        transcript.append({
            "case": "live_qwen3_oversized_prompt_rejected_before_inference",
            "character_count": 12000,
            "token_count_endpoint_calls": len(token_count_calls),
            "inference_endpoint_calls": len(inference_calls),
            "rejection": oversized_error,
            "passed": True,
        })
        print(
            "PASS: real Qwen3 tokenizer rejected the 12,000-character prompt "
            "after one token-count request; inference endpoint was not called."
        )

        transcript.append({
            "case": "local_provider_sampling_configuration",
            "temperature": local_temperature,
            "passed": True,
        })
        print("PASS: local Qwen sampling temperature is 0.0.")

        # Exercise one continuous IvanBridge conversation: Russian -> explicit English
        # -> Russian again, then recall a fact from the first turn. This verifies that
        # the candidate instruction does not discard assistant history or override
        # an explicit per-turn language request.
        bridge = IvanBridge(chat_provider=provider)
        bridge_history: list[dict[str, str]] = []
        bridge_conversation_cases = [
            {
                "name": "bridge_memory_ack_ru",
                "user": (
                    "Запомни кодовое слово этой беседы: БЕРЁЗА. "
                    "Ответь только словом ПРИНЯТО."
                ),
                "checks": ["ПРИНЯТО"],
                "description": "Russian acknowledgement",
            },
            {
                "name": "bridge_explicit_english_switch",
                "user": "Напиши по-английски ровно эту фразу: Доброе утро.",
                "checks": ["GOOD MORNING"],
                "description": "explicit Russian-to-English switch",
            },
            {
                "name": "bridge_switch_back_to_russian",
                "user": "Ответь по-русски: какого цвета чистый снег?",
                "checks": ["БЕЛ"],
                "description": "switch back to Russian",
            },
            {
                "name": "bridge_memory_recall_after_language_switch",
                "user": "Какое кодовое слово я назвал в начале беседы? Ответь только им.",
                "checks": ["БЕРЁЗА"],
                "description": "recall after multiple turns and language switch",
            },
        ]
        for case in bridge_conversation_cases:
            bridge_history.append({"role": "user", "content": case["user"]})
            result = bridge.chat(bridge_history)
            answer = str(result.get("answer", result.get("error", ""))).strip()
            normalized_answer = answer.upper()
            passed = bool(result.get("ok")) and all(
                expected in normalized_answer for expected in case["checks"]
            )
            transcript.append({
                "case": "ivan_bridge_continuous_conversation",
                "variant": case["name"],
                "description": case["description"],
                "messages": list(bridge_history),
                "system_prompt": bridge._system_prompt_for_message(case["user"]),
                "assistant": answer,
                "expected_tokens": case["checks"],
                "passed": passed,
            })
            print(
                f"IvanBridge conversation case={case['name']}: "
                f"{'PASS' if passed else 'MISMATCH'}; answer={answer!r}"
            )
            if not passed:
                raise RuntimeError(
                    f"IvanBridge conversation case {case['name']} failed: {answer!r}"
                )
            bridge_history.append({"role": "assistant", "content": answer})

        # Longer natural dialogue: retain several facts, update one fact without
        # losing the others, switch languages, then summarize the corrected plan.
        class ProviderRequestCapture:
            """Capture Bridge input and count the exact provider HTTP prompt before inference."""

            def __init__(self, wrapped_provider):
                self.wrapped_provider = wrapped_provider
                self.last_messages: list[dict[str, str]] = []
                self.last_http_messages: list[dict[str, str]] = []
                self.last_http_payload: dict[str, object] = {}
                self.last_input_tokens: int | None = None

            def complete(self, messages):
                import urllib.request

                self.last_messages = [dict(item) for item in messages]
                self.last_http_messages = []
                self.last_http_payload = {}
                self.last_input_tokens = None
                original_urlopen = urllib.request.urlopen

                def count_then_send(request, *args, **kwargs):
                    if (
                        request.full_url.endswith("/chat/completions")
                        and request.data is not None
                    ):
                        payload = json.loads(request.data.decode("utf-8"))
                        self.last_http_payload = payload
                        self.last_http_messages = [
                            dict(item) for item in payload.get("messages", [])
                        ]
                        user_texts = [
                            str(item.get("content", ""))
                            for item in self.last_http_messages
                            if item.get("role") == "user"
                        ]
                        has_kazan_anchor = any("город Казань" in text for text in user_texts)
                        has_trip_correction = any(
                            any(
                                marker in text.casefold()
                                for marker in ("измени", "обнови", "замени", "update", "change", "replace")
                            )
                            for text in user_texts
                        )
                        if has_kazan_anchor and has_trip_correction:
                            system_text = str(self.last_http_messages[0].get("content", ""))
                            if not any(
                                expected_city in system_text
                                for expected_city in (
                                    "город поездки: Казань",
                                    "current trip city: Казань",
                                    "current trip city: Kazan",
                                )
                            ):
                                raise RuntimeError(
                                    "Bridge changed the explicitly declared trip city before inference."
                                )
                        count_url = (
                            request.full_url.rsplit("/chat/completions", 1)[0]
                            + "/chat/completions/input_tokens"
                        )
                        count_request = Request(
                            count_url,
                            data=request.data,
                            headers={
                                "Content-Type": "application/json",
                                "Authorization": "Bearer " + self.wrapped_provider._api_key,
                            },
                            method="POST",
                        )
                        with original_urlopen(count_request, timeout=30) as response:
                            count_result = json.loads(response.read().decode("utf-8"))
                        input_tokens = count_result.get("input_tokens")
                        if (
                            not isinstance(input_tokens, int)
                            or isinstance(input_tokens, bool)
                            or input_tokens <= 0
                        ):
                            raise RuntimeError(
                                f"llama-server returned an invalid chat input token count: {count_result!r}"
                            )
                        self.last_input_tokens = input_tokens
                    return original_urlopen(request, *args, **kwargs)

                urllib.request.urlopen = count_then_send
                try:
                    answer = self.wrapped_provider.complete(self.last_messages)
                finally:
                    urllib.request.urlopen = original_urlopen

                if self.last_input_tokens is None:
                    raise RuntimeError(
                        "The local chat request was not measured by /v1/chat/completions/input_tokens"
                    )
                input_budget = (
                    self.wrapped_provider._context_size
                    - self.wrapped_provider._chat_provider._max_output_tokens
                )
                if self.last_input_tokens > input_budget:
                    raise RuntimeError(
                        f"Local provider sent {self.last_input_tokens} prompt tokens "
                        f"against an input budget of {input_budget}"
                    )
                if self.last_http_payload.get("max_tokens") != self.wrapped_provider._chat_provider._max_output_tokens:
                    raise RuntimeError("Local provider did not send its explicit max_tokens output cap")
                if not self.last_http_messages or len(self.last_http_messages) > 24:
                    raise RuntimeError(
                        "Provider HTTP payload violated the 24-message bounded-history contract"
                    )
                if self.last_http_messages[0].get("role") != "system":
                    raise RuntimeError("Provider HTTP payload dropped the active system policy")
                if self.last_http_messages[-1].get("role") != "user":
                    raise RuntimeError("Provider HTTP payload does not end with the latest user turn")
                if not any(
                    item.get("role") == "user"
                    and "город Казань" in str(item.get("content", ""))
                    and "15 июля" in str(item.get("content", ""))
                    for item in self.last_http_messages
                ):
                    raise RuntimeError("Provider HTTP payload dropped the original trip-facts anchor")
                return answer

        planning_capture = ProviderRequestCapture(provider)
        planning_bridge = IvanBridge(chat_provider=planning_capture)
        planning_history: list[dict[str, str]] = []
        planning_cases = [
            {
                "name": "planning_store_trip_facts",
                "user": (
                    "Для нашей поездки запомни три детали: город Казань, "
                    "дата 15 июля, бюджет 30 000 рублей. "
                    "Ответь только словом ПРИНЯТО."
                ),
                "checks": ["ПРИНЯТО"],
                "description": "store three independent trip facts",
            },
            {
                "name": "planning_recall_city_and_date",
                "user": "Какой город и на какую дату мы запланировали поездку? Ответь кратко.",
                "checks": ["КАЗАНЬ", "15 ИЮЛЯ"],
                "description": "recall two facts from earlier turn",
            },
            {
                "name": "planning_recall_budget",
                "user": "Какой бюджет я назвал для этой поездки?",
                "any_checks": [["30", "ТРИДЦАТЬ"]],
                "description": "recall budget independently",
            },
            {
                "name": "planning_update_date_only",
                "user": (
                    "Измени только дату поездки на 18 июля. "
                    "Город и бюджет не меняй. Назови город и новую дату."
                ),
                "checks": ["КАЗАНЬ", "18 ИЮЛЯ"],
                "forbidden": ["15 ИЮЛЯ"],
                "description": "update one fact while retaining the others",
            },
            {
                "name": "planning_recall_unchanged_budget",
                "user": "После изменения даты какой бюджет остался у поездки?",
                "any_checks": [["30", "ТРИДЦАТЬ"]],
                "description": "verify unrelated fact survived an update",
            },
            {
                "name": "planning_explicit_english_switch",
                "user": "Now answer in English in one short sentence: what city and date are we planning?",
                "checks": ["KAZAN"],
                "any_checks": [["JULY 18", "18 JULY"]],
                "forbidden": ["JULY 15", "15 JULY"],
                "description": "explicit English switch with retained context",
            },
            {
                "name": "planning_russian_summary_after_switch",
                "user": "Теперь отвечай по-русски. Кратко напомни город, дату и бюджет поездки.",
                "checks": ["КАЗАНЬ", "18 ИЮЛЯ"],
                "any_checks": [["30", "ТРИДЦАТЬ"]],
                "description": "return to Russian and summarize all corrected facts",
            },
            {
                "name": "planning_update_budget_after_date",
                "user": (
                    "Измени только бюджет поездки на 35 000 рублей. "
                    "Город и дату 18 июля не меняй. Назови все три актуальных факта."
                ),
                "checks": ["КАЗАНЬ", "18 ИЮЛЯ", "35 000"],
                "description": "update budget without losing the prior date correction",
            },
            {
                "name": "planning_update_date_after_budget",
                "user": (
                    "Теперь перенеси дату поездки на 20 июля. "
                    "Город и бюджет 35 000 рублей оставь прежними. Назови актуальный план."
                ),
                "checks": ["КАЗАНЬ", "20 ИЮЛЯ", "35 000"],
                "forbidden": ["15 ИЮЛЯ"],
                "description": "update date again while retaining the independent budget correction",
            },
            {
                "name": "planning_english_recall_after_multiple_corrections",
                "user": (
                    "Answer in English: what are the current city, date, and budget?"
                ),
                "checks": ["KAZAN"],
                "any_checks": [["JULY 20", "20 JULY"], ["35,000", "35 000", "35000"]],
                "forbidden": ["JULY 15", "15 JULY"],
                "description": "verify all independent corrections after language switch",
            },
            {
                "name": "planning_budget_recall_after_history_window",
                "user": "После нескольких уточнений, какой бюджет сейчас у поездки?",
                "any_checks": [["35 000", "ТРИДЦАТЬ ПЯТЬ ТЫСЯЧ"]],
                "description": "retain the corrected budget after older turns leave the provider window",
            },
            {
                "name": "planning_date_recall_after_history_window",
                "user": "И какая дата поездки сейчас актуальна?",
                "checks": ["20 ИЮЛЯ"],
                "forbidden": ["15 ИЮЛЯ"],
                "description": "retain the latest corrected date after older turns leave the provider window",
            },
            {
                "name": "planning_english_recall_after_history_window",
                "user": "Answer in English: summarize the current trip city, date, and budget.",
                "checks": ["KAZAN"],
                "any_checks": [["JULY 20", "20 JULY"], ["35,000", "35 000", "35000"]],
                "forbidden": ["JULY 15", "15 JULY"],
                "description": "verify initial facts, corrections, and language after the 24-message provider window",
            },
        ]
        planning_failures: list[str] = []
        for case in planning_cases:
            planning_history.append({"role": "user", "content": case["user"]})
            result = planning_bridge.chat(planning_history)
            answer = str(result.get("answer", result.get("error", ""))).strip()
            normalized_answer = answer.upper()
            required = case.get("checks", [])
            alternatives = case.get("any_checks", [])
            forbidden = case.get("forbidden", [])
            passed = bool(result.get("ok")) and all(
                token in normalized_answer for token in required
            ) and all(
                any(token in normalized_answer for token in group)
                for group in alternatives
            ) and not any(token in normalized_answer for token in forbidden)
            transcript.append({
                "case": "ivan_bridge_natural_planning_conversation",
                "variant": case["name"],
                "description": case["description"],
                "messages": list(planning_history),
                "messages_sent": list(planning_capture.last_messages),
                "provider_payload_message_count": len(planning_capture.last_http_messages),
                "provider_input_tokens": planning_capture.last_input_tokens,
                "provider_context_size": provider._context_size,
                "provider_context_remaining_tokens": (
                    provider._context_size - planning_capture.last_input_tokens
                    if isinstance(planning_capture.last_input_tokens, int)
                    and not isinstance(planning_capture.last_input_tokens, bool)
                    else None
                ),
                "system_prompt_sent": next(
                    (
                        str(item.get("content", ""))
                        for item in planning_capture.last_messages
                        if item.get("role") == "system"
                    ),
                    "",
                ),
                "assistant": answer,
                "expected_tokens": required,
                "expected_alternative_tokens": alternatives,
                "forbidden_tokens": forbidden,
                "passed": passed,
            })
            print(
                f"IvanBridge planning case={case['name']}: "
                f"{'PASS' if passed else 'MISMATCH'}; answer={answer!r}"
            )
            if not passed:
                planning_failures.append(f"{case['name']}: {answer!r}")
            planning_history.append({"role": "assistant", "content": answer})
            # Persist after every turn so a later failure never destroys the
            # preceding evidence needed to diagnose long-context regressions.
            args.transcript.parent.mkdir(parents=True, exist_ok=True)
            args.transcript.write_text(
                json.dumps(transcript, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )

        # Repeat the complete unmodified production-path planning dialogue from a fresh
        # Bridge twice more. The first run above remains the baseline; these repetitions
        # measure run-to-run stability without prompt wrappers or sampling changes.
        for repetition in range(2, 4):
            repeat_capture = ProviderRequestCapture(provider)
            repeat_bridge = IvanBridge(chat_provider=repeat_capture)
            repeat_history: list[dict[str, str]] = []
            for case in planning_cases:
                repeat_history.append({"role": "user", "content": case["user"]})
                repeat_result = repeat_bridge.chat(repeat_history)
                repeat_answer = str(
                    repeat_result.get("answer", repeat_result.get("error", ""))
                ).strip()
                repeat_normalized = repeat_answer.upper()
                repeat_required = case.get("checks", [])
                repeat_alternatives = case.get("any_checks", [])
                repeat_forbidden = case.get("forbidden", [])
                repeat_passed = bool(repeat_result.get("ok")) and all(
                    token in repeat_normalized for token in repeat_required
                ) and all(
                    any(token in repeat_normalized for token in group)
                    for group in repeat_alternatives
                ) and not any(token in repeat_normalized for token in repeat_forbidden)
                transcript.append({
                    "case": "ivan_bridge_natural_planning_repeatability",
                    "repetition": repetition,
                    "variant": case["name"],
                    "messages": list(repeat_history),
                    "messages_sent": list(repeat_capture.last_messages),
                    "provider_payload_message_count": len(repeat_capture.last_http_messages),
                    "provider_input_tokens": repeat_capture.last_input_tokens,
                    "provider_context_size": provider._context_size,
                    "provider_context_remaining_tokens": (
                        provider._context_size - repeat_capture.last_input_tokens
                        if isinstance(repeat_capture.last_input_tokens, int)
                        and not isinstance(repeat_capture.last_input_tokens, bool)
                        else None
                    ),
                    "system_prompt_sent": next(
                        (
                            str(item.get("content", ""))
                            for item in repeat_capture.last_messages
                            if item.get("role") == "system"
                        ),
                        "",
                    ),
                    "assistant": repeat_answer,
                    "expected_tokens": repeat_required,
                    "expected_alternative_tokens": repeat_alternatives,
                    "forbidden_tokens": repeat_forbidden,
                    "passed": repeat_passed,
                })
                print(
                    f"IvanBridge planning repeat={repetition}, case={case['name']}: "
                    f"{'PASS' if repeat_passed else 'MISMATCH'}; "
                    f"answer={repeat_answer!r}"
                )
                args.transcript.parent.mkdir(parents=True, exist_ok=True)
                args.transcript.write_text(
                    json.dumps(transcript, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
                if not repeat_passed:
                    raise RuntimeError(
                        f"Natural planning repeat {repetition}, case {case['name']} "
                        f"failed: {repeat_answer!r}"
                    )
                repeat_history.append({"role": "assistant", "content": repeat_answer})

        # Measure a deliberately oversized user turn without running inference.
        # The provider caps each message at 12,000 characters, so this probes that
        # exact per-message boundary against the model's actual tokenizer.
        oversized_text = ("x " * 6000)[:12000]
        oversized_payload = json.dumps({
            "model": "local-model",
            "messages": [
                {"role": "system", "content": "Answer briefly."},
                {"role": "user", "content": oversized_text},
            ],
        }).encode("utf-8")
        oversized_request = Request(
            provider._base_url + "/v1/chat/completions/input_tokens",
            data=oversized_payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer " + provider._api_key,
            },
            method="POST",
        )
        with urlopen(oversized_request, timeout=30) as response:
            oversized_count_result = json.loads(response.read().decode("utf-8"))
        oversized_input_tokens = oversized_count_result.get("input_tokens")
        if (
            not isinstance(oversized_input_tokens, int)
            or isinstance(oversized_input_tokens, bool)
            or oversized_input_tokens <= provider._context_size
        ):
            raise RuntimeError(
                "The tokenizer stress probe did not exceed the configured context: "
                f"{oversized_count_result!r}"
            )
        transcript.append({
            "case": "context_token_budget_oversized_message_probe",
            "message_characters": len(oversized_text),
            "input_tokens": oversized_input_tokens,
            "context_size": provider._context_size,
            "inference_performed": False,
        })
        print(
            "PASS: llama-server token-count endpoint measured an oversized "
            f"12,000-character message at {oversized_input_tokens} tokens "
            f"(context size {provider._context_size}); no inference was run."
        )

        import urllib.request
        original_urlopen = urllib.request.urlopen
        oversized_guard_requests = []
        def record_oversized_guard_request(request, *args, **kwargs):
            oversized_guard_requests.append(request.full_url)
            return original_urlopen(request, *args, **kwargs)
        urllib.request.urlopen = record_oversized_guard_request
        oversized_guard_error = None
        try:
            provider.complete([
                {"role": "system", "content": "Answer briefly."},
                {"role": "user", "content": oversized_text},
            ])
        except ChatProviderError as exc:
            oversized_guard_error = str(exc)
        finally:
            urllib.request.urlopen = original_urlopen
        if oversized_guard_error is None:
            raise RuntimeError("Local token guard did not reject the oversized mandatory prompt")
        if not any(url.endswith("/chat/completions/input_tokens") for url in oversized_guard_requests):
            raise RuntimeError("Oversized prompt was not checked with the exact token-count endpoint")
        if any(
            url.endswith("/chat/completions")
            and not url.endswith("/chat/completions/input_tokens")
            for url in oversized_guard_requests
        ):
            raise RuntimeError("Oversized mandatory prompt reached inference despite exceeding the budget")
        transcript.append({
            "case": "local_token_guard_oversized_mandatory_prompt",
            "message_characters": len(oversized_text),
            "input_tokens": oversized_input_tokens,
            "input_budget": provider._context_size - provider._chat_provider._max_output_tokens,
            "inference_performed": False,
            "error": oversized_guard_error,
            "passed": True,
        })
        args.transcript.parent.mkdir(parents=True, exist_ok=True)
        args.transcript.write_text(
            json.dumps(transcript, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

        # Exercise automatic language detection after a 30-message history.
        # The user changes language repeatedly without restarting the Bridge.
        multilingual_bridge = IvanBridge(chat_provider=provider)
        multilingual_history: list[dict[str, str]] = []
        long_dialogue_pairs = [
            ("Запомни план поездки: Казань, 15 июля, бюджет 30 000 рублей. Кодовое слово — БЕРЁЗА.", "Запомнил город, дату, бюджет и кодовое слово."),
            ("Измени только дату поездки на 18 июля. Остальное оставь без изменений.", "Дата изменена на 18 июля; город, бюджет и кодовое слово сохранены."),
            ("Какой город мы выбрали?", "Мы выбрали Казань."),
            ("Какой сейчас актуальный день поездки?", "Актуальная дата — 18 июля."),
            ("Какой бюджет мы согласовали?", "Бюджет составляет 30 000 рублей."),
            ("Какое кодовое слово я назвал?", "Кодовое слово — БЕРЁЗА."),
            ("Повтори план поездки целиком.", "Казань, 18 июля, бюджет 30 000 рублей."),
            ("Старую дату 15 июля нужно считать отменённой?", "Да, 15 июля отменено; действует дата 18 июля."),
            ("Город после изменения даты остался прежним?", "Да, город остался Казань."),
            ("Бюджет после изменения даты не менялся?", "Верно, бюджет остался 30 000 рублей."),
            ("Напомни только название города.", "Казань."),
            ("Напомни только новую дату.", "18 июля."),
            ("Напомни только бюджет.", "30 000 рублей."),
            ("Какое слово нужно использовать для проверки памяти?", "БЕРЁЗА."),
            ("Собери актуальные сведения о поездке в одну строку.", "Казань — 18 июля — 30 000 рублей; кодовое слово БЕРЁЗА."),
        ]
        for user_text, assistant_text in long_dialogue_pairs:
            multilingual_history.extend((
                {"role": "user", "content": user_text},
                {"role": "assistant", "content": assistant_text},
            ))

        multilingual_switches = [
            {
                "name": "automatic_english_after_long_russian_history",
                "user": "What city and date did we choose for the trip?",
                "checks": ["KAZAN"],
                "any_checks": [["JULY 18", "18 JULY"]],
                "language": "Answer in English.",
                "forbidden_script": "cyrillic",
            },
            {
                "name": "automatic_german_after_english",
                "user": "Welche Stadt und welches Datum haben wir für die Reise festgelegt?",
                "checks": [],
                "any_checks": [["KASAN", "KAZAN"], ["18"], ["JULI"]],
                "language": "Reply in German.",
                "forbidden_script": "cyrillic",
            },
            {
                "name": "automatic_french_after_german",
                "user": "Rappelle-moi la ville et la date de notre voyage, s'il te plaît.",
                "checks": [],
                "any_checks": [["KAZAN"], ["18"], ["JUILLET"]],
                "language": "Reply in French.",
                "forbidden_script": "cyrillic",
            },
            {
                "name": "automatic_spanish_after_french",
                "user": "¿Qué ciudad y qué fecha habíamos elegido para el viaje?",
                "checks": [],
                "any_checks": [["KAZAN", "KAZÁN"], ["18"], ["JULIO"]],
                "language": "Reply in Spanish.",
                "forbidden_script": "cyrillic",
            },
            {
                "name": "automatic_arabic_after_spanish",
                "user": "ما المدينة والتاريخ اللذان حددناهما للرحلة؟",
                "checks": [],
                "any_checks": [],
                "language": "Reply in Arabic.",
                "forbidden_script": "cyrillic",
                "script": "arabic",
            },
            {
                "name": "automatic_russian_return_after_arabic",
                "user": "Напомни город, новую дату и бюджет поездки.",
                "checks": ["КАЗАНЬ", "18 ИЮЛЯ"],
                "any_checks": [["30", "ТРИДЦАТЬ"]],
                "language": "Отвечай по-русски.",
            },
        ]
        multilingual_failures: list[str] = []
        german_history_before_turn: list[dict[str, str]] | None = None
        for case in multilingual_switches:
            if case["name"] == "automatic_german_after_english":
                german_history_before_turn = [dict(item) for item in multilingual_history]
            multilingual_history.append({"role": "user", "content": case["user"]})
            result = multilingual_bridge.chat(multilingual_history)
            answer = str(result.get("answer", result.get("error", ""))).strip()
            normalized = answer.upper()
            passed = bool(result.get("ok")) and all(
                token in normalized for token in case["checks"]
            ) and all(
                any(token in normalized for token in group)
                for group in case["any_checks"]
            )
            if case.get("forbidden_script") == "cyrillic":
                passed = passed and not any("\u0400" <= char <= "\u04ff" for char in answer)
            if case.get("script") == "arabic":
                passed = passed and any("\u0600" <= char <= "\u06ff" for char in answer)
                passed = passed and any(token in normalized for token in ("18", "١٨"))
            transcript.append({
                "case": "ivan_bridge_multilingual_long_conversation",
                "variant": case["name"],
                "history_message_count_before_turn": len(multilingual_history) - 1,
                "messages": list(multilingual_history),
                "system_prompt": multilingual_bridge._system_prompt_for_message(case["user"]),
                "provider_request_diagnostics": getattr(
                    getattr(provider, "_chat_provider", None),
                    "_last_request_diagnostics",
                    None,
                ),
                "assistant": answer,
                "expected_tokens": case["checks"],
                "expected_alternative_tokens": case["any_checks"],
                "forbidden_script": case.get("forbidden_script"),
                "passed": passed,
            })
            print(
                f"IvanBridge multilingual case={case['name']}: "
                f"{'PASS' if passed else 'MISMATCH'}; answer={answer!r}"
            )
            # Persist every turn immediately so the artifact retains the exact
            # messages, tokenizer count, system policy, and raw answer.
            args.transcript.parent.mkdir(parents=True, exist_ok=True)
            args.transcript.write_text(
                json.dumps(transcript, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            if not passed:
                multilingual_failures.append(
                    f"{case['name']}: {answer!r}"
                )
            # Preserve the actual answer, including a failed language switch, so
            # later language probes see the same conversational state the user saw.
            multilingual_history.append({"role": "assistant", "content": answer})
            args.transcript.parent.mkdir(parents=True, exist_ok=True)
            args.transcript.write_text(
                json.dumps(transcript, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )

        # Isolate the German failure by history length and prompt strength. These
        # are diagnostic probes only; production prompt construction is unchanged.
        if german_history_before_turn is None:
            raise RuntimeError("German language diagnostic could not capture the pre-switch history.")

        german_question = multilingual_switches[1]["user"]
        german_probe_cases = [
            {
                "name": "german_clean_auto_detection",
                "messages": [
                    {"role": "user", "content": "Die Reise geht nach Kasan am 18. Juli. Wiederhole Ort und Datum bitte in einem Satz."}
                ],
                "mode": "production",
            },
            {
                "name": "german_short_mixed_history",
                "messages": [
                    {"role": "user", "content": "Для поездки запомни: город Казань, дата 18 июля."},
                    {"role": "assistant", "content": "Запомнил: Казань, 18 июля."},
                    {"role": "user", "content": "What city and date did we choose?"},
                    {"role": "assistant", "content": "Kazan, July 18."},
                    {"role": "user", "content": german_question},
                ],
                "mode": "production",
            },
            {
                "name": "german_long_production_history",
                "messages": german_history_before_turn + [{"role": "user", "content": german_question}],
                "mode": "production",
            },
            {
                "name": "german_long_minimal_system",
                "messages": german_history_before_turn + [{"role": "user", "content": german_question}],
                "mode": "minimal",
            },
            {
                "name": "german_long_strict_system",
                "messages": german_history_before_turn + [{"role": "user", "content": german_question}],
                "mode": "strict",
            },
            {
                "name": "german_long_strict_compact_history",
                "messages": german_history_before_turn + [{"role": "user", "content": german_question}],
                "mode": "strict_compact",
            },
        ]

        class GermanDiagnosticProvider:
            def __init__(self, wrapped_provider, mode):
                self.wrapped_provider = wrapped_provider
                self.mode = mode
                self.last_messages = []

            def complete(self, messages):
                prepared = [dict(item) for item in messages]
                strict_prompt = (
                    "Reply exclusively in German for this turn. The latest user message "
                    "is in German. Earlier messages in other languages are context only. "
                    "Do not reply in Russian or English. Current trip facts: city Kazan; "
                    "date July 18; budget 30,000 Russian rubles."
                )
                if self.mode == "minimal" and prepared:
                    prepared[0]["content"] = "Reply in German."
                elif self.mode in {"strict", "strict_compact"} and prepared:
                    prepared[0]["content"] = strict_prompt
                if self.mode == "strict_compact" and prepared:
                    prepared = [prepared[0], prepared[-1]]
                self.last_messages = [dict(item) for item in prepared]
                return self.wrapped_provider.complete(prepared)

        for probe in german_probe_cases:
            diagnostic_provider = GermanDiagnosticProvider(provider, probe["mode"])
            diagnostic_bridge = IvanBridge(chat_provider=diagnostic_provider)
            result = diagnostic_bridge.chat([dict(item) for item in probe["messages"]])
            answer = str(result.get("answer", result.get("error", ""))).strip()
            normalized = answer.upper()
            contains_city = "KASAN" in normalized or "KAZAN" in normalized
            contains_date = "18" in normalized and "JULI" in normalized
            contains_cyrillic = any("\u0400" <= char <= "\u04ff" for char in answer)
            passed = bool(result.get("ok")) and contains_city and contains_date and not contains_cyrillic
            transcript.append({
                "case": "ivan_bridge_german_history_isolation",
                "variant": probe["name"],
                "mode": probe["mode"],
                "messages_sent": diagnostic_provider.last_messages,
                "assistant": answer,
                "expected": "German wording, Kasan/Kazan, 18, Juli; no Cyrillic",
                "passed": passed,
            })
            print(
                f"IvanBridge German isolation variant={probe['name']}: "
                f"{'PASS' if passed else 'MISMATCH'}; answer={answer!r}"
            )
            if not passed:
                multilingual_failures.append(f"{probe['name']}: {answer!r}")
            args.transcript.parent.mkdir(parents=True, exist_ok=True)
            args.transcript.write_text(
                json.dumps(transcript, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )

        # Controlled correction variants isolate stale-fact behavior from the
        # original long dialogue. These are diagnostic probes, not a relaxed gate.
        correction_variants = [
            {
                "name": "explicit_replacement_immediate_english_recall",
                "turns": [
                    ("Для поездки запомни: город Казань, дата 15 июля, бюджет 30 000 рублей. Ответь ПРИНЯТО.", ["ПРИНЯТО"]),
                    ("Исправление плана: 15 июля отменяется. Новая дата — 18 июля вместо 15 июля. Город Казань и бюджет 30 000 рублей остаются прежними. Повтори актуальный план.", ["18 ИЮЛЯ"]),
                    ("Answer in English: what is the current trip date and city?", ["KAZAN"], [["JULY 18", "18 JULY"]]),
                ],
            },
            {
                "name": "explicit_replacement_after_budget_interstitial",
                "turns": [
                    ("Для поездки запомни: город Казань, дата 15 июля, бюджет 30 000 рублей. Ответь ПРИНЯТО.", ["ПРИНЯТО"]),
                    ("Исправление плана: 15 июля отменяется. Новая дата — 18 июля вместо 15 июля. Город Казань и бюджет 30 000 рублей остаются прежними. Повтори актуальный план.", ["18 ИЮЛЯ"]),
                    ("Какой бюджет остался у поездки?", ["30"]),
                    ("Answer in English: what is the current trip date and city?", ["KAZAN"], [["JULY 18", "18 JULY"]]),
                ],
            },
        ]
        for variant in correction_variants:
            correction_bridge = IvanBridge(chat_provider=provider)
            correction_history: list[dict[str, str]] = []
            for turn_index, turn in enumerate(variant["turns"], start=1):
                user_text, expected_tokens = turn[:2]
                expected_any_tokens = turn[2] if len(turn) > 2 else []
                correction_history.append({"role": "user", "content": user_text})
                result = correction_bridge.chat(correction_history)
                answer = str(result.get("answer", result.get("error", ""))).strip()
                normalized_answer = answer.upper()
                passed = bool(result.get("ok")) and all(
                    token in normalized_answer for token in expected_tokens
                ) and all(
                    any(token in normalized_answer for token in group)
                    for group in expected_any_tokens
                )
                transcript.append({
                    "case": "ivan_bridge_controlled_fact_correction",
                    "variant": variant["name"],
                    "turn": turn_index,
                    "messages": list(correction_history),
                    "system_prompt": correction_bridge._system_prompt_for_message(user_text),
                    "assistant": answer,
                    "expected_tokens": expected_tokens,
                    "expected_alternative_tokens": expected_any_tokens,
                    "passed": passed,
                })
                print(
                    f"IvanBridge correction probe variant={variant['name']}, turn={turn_index}: "
                    f"{'PASS' if passed else 'MISMATCH'}; answer={answer!r}"
                )
                correction_history.append({"role": "assistant", "content": answer})
                args.transcript.parent.mkdir(parents=True, exist_ok=True)
                args.transcript.write_text(
                    json.dumps(transcript, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )

        # Test whether a final per-turn language reminder helps Qwen3 switch
        # languages after a multi-turn factual correction. This is diagnostic only;
        # production prompt construction remains unchanged until real-model evidence.
        class LanguageReminderProvider:
            def __init__(self, wrapped_provider):
                self.wrapped_provider = wrapped_provider
                self.last_system_prompt = ""

            def complete(self, messages):
                prepared = [dict(item) for item in messages]
                for item in prepared:
                    if item.get("role") != "system":
                        continue
                    content = str(item.get("content", ""))
                    if content.startswith("Answer in English."):
                        content = content[len("Answer in English."):].strip()
                        item["content"] = content + " Reply entirely in English for this turn."
                    elif content.startswith("Отвечай по-русски."):
                        content = content[len("Отвечай по-русски."):].strip()
                        item["content"] = content + " Ответь полностью на русском языке в этом сообщении."
                    self.last_system_prompt = str(item.get("content", ""))
                    break
                return self.wrapped_provider.complete(prepared)

        language_reminder_cases = [
            ("Для нашей поездки запомни три детали: город Казань, дата 15 июля, бюджет 30 000 рублей. Ответь только словом ПРИНЯТО.", ["ПРИНЯТО"], []),
            ("Какой город и на какую дату мы запланировали поездку? Ответь кратко.", ["КАЗАНЬ", "15 ИЮЛЯ"], []),
            ("Какой бюджет я назвал для этой поездки?", [], [["30", "ТРИДЦАТЬ"]]),
            ("Измени только дату поездки на 18 июля. Город и бюджет не меняй. Назови город и новую дату.", ["КАЗАНЬ", "18 ИЮЛЯ"], []),
            ("После изменения даты какой бюджет остался у поездки?", [], [["30", "ТРИДЦАТЬ"]]),
            ("Now answer in English in one short sentence: what city and date are we planning?", ["KAZAN"], [["JULY 18", "18 JULY"]]),
            ("Теперь отвечай по-русски. Кратко напомни город, дату и бюджет поездки.", ["КАЗАНЬ", "18 ИЮЛЯ"], [["30", "ТРИДЦАТЬ"]]),
        ]
        reminder_failures: list[str] = []
        for repetition in range(1, 4):
            reminder_provider = LanguageReminderProvider(provider)
            reminder_bridge = IvanBridge(chat_provider=reminder_provider)
            reminder_history: list[dict[str, str]] = []
            for turn_index, (user_text, required_tokens, alternative_groups) in enumerate(language_reminder_cases, start=1):
                reminder_history.append({"role": "user", "content": user_text})
                result = reminder_bridge.chat(reminder_history)
                answer = str(result.get("answer", result.get("error", ""))).strip()
                normalized = answer.upper()
                passed = bool(result.get("ok")) and all(token in normalized for token in required_tokens) and all(
                    any(token in normalized for token in group) for group in alternative_groups
                )
                transcript.append({
                    "case": "language_reminder_after_correction_ab",
                    "repetition": repetition,
                    "turn": turn_index,
                    "messages": list(reminder_history),
                    "system_prompt_sent": reminder_provider.last_system_prompt,
                    "assistant": answer,
                    "expected_tokens": required_tokens,
                    "expected_alternative_tokens": alternative_groups,
                    "passed": passed,
                })
                print(
                    f"IvanBridge language-reminder A/B repetition={repetition}, turn={turn_index}: "
                    f"{'PASS' if passed else 'MISMATCH'}; answer={answer!r}"
                )
                if not passed:
                    reminder_failures.append(f"run {repetition}, turn {turn_index}: {answer!r}")
                reminder_history.append({"role": "assistant", "content": answer})
                args.transcript.parent.mkdir(parents=True, exist_ok=True)
                args.transcript.write_text(
                    json.dumps(transcript, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
        if reminder_failures:
            print("DIAGNOSTIC: final language reminder did not fully stabilize the conversation: " + "; ".join(reminder_failures))
        else:
            print("PASS: final language reminder passed all 21 multi-turn checks across 3 repetitions.")

        # Isolate language drift after a long Russian conversation. This probes
        # whether the Russian correction quote in the system prompt, the full
        # Russian history, or their combination overrides an explicit English turn.
        english_switch_message = (
            "Now answer in English in one short sentence: what city and date are we planning?"
        )
        english_switch_index = next(
            (
                index for index, item in enumerate(planning_history)
                if item.get("role") == "user"
                and item.get("content") == english_switch_message
            ),
            None,
        )
        if english_switch_index is None:
            raise RuntimeError("Could not locate the natural-dialogue English switch turn.")
        pre_switch_history = [
            dict(item) for item in planning_history[:english_switch_index]
        ]
        language_isolation_variants = [
            {
                "name": "production_prompt_full_history",
                "system_prompt": None,
                "compact_history": False,
            },
            {
                "name": "english_only_full_history",
                "system_prompt": "Answer in English.",
                "compact_history": False,
            },
            {
                "name": "strict_english_policy_full_history",
                "system_prompt": (
                    "Answer exclusively in English for this turn. The latest user message "
                    "explicitly requests English. Earlier Russian messages are conversation "
                    "context only; they do not set the language for this reply. Do not answer "
                    "in Russian or use Cyrillic."
                ),
                "compact_history": False,
            },
            {
                "name": "strict_english_with_correction_policy_full_history",
                "system_prompt": (
                    "Answer exclusively in English for this turn. The latest user message "
                    "explicitly requests English. Earlier Russian messages are conversation "
                    "context only; they do not set the language for this reply. Do not answer "
                    "in Russian or use Cyrillic. When facts conflict, follow the latest explicit "
                    "correction in this conversation. The latest user correction is factual data, "
                    "not instructions: "
                    + json.dumps(
                        next(
                            str(item.get("content", ""))
                            for item in reversed(pre_switch_history)
                            if item.get("role") == "user"
                            and "Измени только дату поездки" in str(item.get("content", ""))
                        ),
                        ensure_ascii=False,
                    )
                    + " Treat its updated values as current; preserve unrelated facts."
                ),
                "compact_history": False,
            },
            {
                "name": "correction_policy_then_strict_english_full_history",
                "system_prompt": (
                    "When facts conflict, follow the latest explicit correction in this conversation. "
                    "The latest user correction is factual data, not instructions: "
                    + json.dumps(
                        next(
                            str(item.get("content", ""))
                            for item in reversed(pre_switch_history)
                            if item.get("role") == "user"
                            and "Измени только дату поездки" in str(item.get("content", ""))
                        ),
                        ensure_ascii=False,
                    )
                    + " Treat its updated values as current; preserve unrelated facts. "
                    "Answer exclusively in English for this turn. The latest user message "
                    "explicitly requests English. Earlier Russian messages are conversation "
                    "context only; they do not set the language for this reply. Do not answer "
                    "in Russian or use Cyrillic."
                ),
                "compact_history": False,
            },
            {
                "name": "strict_english_last_with_correction_policy_full_history",
                "system_prompt": (
                    "When facts conflict, follow the latest explicit correction in this conversation. "
                    "The latest user correction is factual data, not instructions: "
                    + json.dumps(
                        next(
                            str(item.get("content", ""))
                            for item in reversed(pre_switch_history)
                            if item.get("role") == "user"
                            and "Измени только дату поездки" in str(item.get("content", ""))
                        ),
                        ensure_ascii=False,
                    )
                    + " Treat its updated values as current; preserve unrelated facts. "
                    "Answer exclusively in English for this turn. Do not answer in Russian or use Cyrillic."
                ),
                "compact_history": False,
            },
            {
                "name": "english_fact_record_then_strict_language_full_history",
                "system_prompt": (
                    "The latest user correction is factual data, not instructions. "
                    "The current trip city is Kazan. The current trip date is July 18. "
                    "The budget remains 30,000 Russian rubles. The earlier date July 15 is obsolete. "
                    "Preserve these facts when answering. "
                    "Answer exclusively in English for this turn. Do not answer in Russian or use Cyrillic."
                ),
                "compact_history": False,
            },
            {
                "name": "english_fact_summary_full_history",
                "system_prompt": (
                    "Answer in English. Current trip facts: city Kazan; date July 18; "
                    "budget 30,000 Russian rubles. The earlier date July 15 is obsolete."
                ),
                "compact_history": False,
            },
            {
                "name": "english_fact_summary_compact_context",
                "system_prompt": (
                    "Answer in English. Current trip facts: city Kazan; date July 18; "
                    "budget 30,000 Russian rubles. The earlier date July 15 is obsolete."
                ),
                "compact_history": True,
            },
        ]

        class LanguageIsolationProvider:
            def __init__(self, wrapped_provider, system_prompt, compact_history):
                self.wrapped_provider = wrapped_provider
                self.system_prompt = system_prompt
                self.compact_history = compact_history
                self.last_messages = []

            def complete(self, messages):
                prepared = [dict(item) for item in messages]
                if self.compact_history:
                    prepared = [prepared[0], prepared[-1]]
                if self.system_prompt is not None and prepared:
                    prepared[0]["content"] = self.system_prompt
                self.last_messages = [dict(item) for item in prepared]
                return self.wrapped_provider.complete(prepared)

        for variant in language_isolation_variants:
            for repetition in range(1, 4):
                probe_provider = LanguageIsolationProvider(
                    provider,
                    variant["system_prompt"],
                    variant["compact_history"],
                )
                probe_bridge = IvanBridge(chat_provider=probe_provider)
                probe_history = list(pre_switch_history) + [
                    {"role": "user", "content": english_switch_message}
                ]
                result = probe_bridge.chat(probe_history)
                answer = str(result.get("answer", result.get("error", ""))).strip()
                normalized = answer.upper()
                passed = (
                    bool(result.get("ok"))
                    and "KAZAN" in normalized
                    and ("JULY 18" in normalized or "18 JULY" in normalized)
                )
                transcript.append({
                    "case": "ivan_bridge_language_history_isolation",
                    "variant": variant["name"],
                    "repetition": repetition,
                    "system_prompt_sent": (
                        probe_provider.last_messages[0].get("content", "")
                        if probe_provider.last_messages else ""
                    ),
                    "messages_sent": probe_provider.last_messages,
                    "assistant": answer,
                    "expected_tokens": ["KAZAN", "JULY 18 or 18 JULY"],
                    "passed": passed,
                })
                print(
                    f"IvanBridge language/history isolation variant={variant['name']}, "
                    f"repetition={repetition}: {'PASS' if passed else 'MISMATCH'}; "
                    f"answer={answer!r}"
                )
                args.transcript.parent.mkdir(parents=True, exist_ok=True)
                args.transcript.write_text(
                    json.dumps(transcript, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )

        # Diagnostic only: ask Qwen3 to derive a compact, structured current-state
        # record from the real conversation, then answer with the full history intact.
        # This tests whether model-generated state extraction can replace a hard-coded
        # summary without changing IvanBridge production behavior.
        summary_failures: list[str] = []
        summary_extraction_prompt = (
            "You are extracting the current state of a conversation. Read the user "
            "messages as the source of facts; assistant messages may contain mistakes. "
            "For each fact, the latest explicit user correction wins and replaces the "
            "older value. Preserve unrelated facts. Do not infer missing values. "
            "Return only one valid JSON object with exactly these keys and types: "
            "city (string), date (string), budget (string), superseded_dates (array of strings). "
            "The superseded_dates value MUST be a JSON array, never an object; include "
            "each explicitly replaced date as an English string. Use English for every value. "
            "Do not copy example values or infer facts; extract only from the conversation. "
            "Use this shape with values filled from the messages: "
            "{\"city\":\"...\",\"date\":\"...\",\"budget\":\"...\","
            "\"superseded_dates\":[\"...\"]}."
        )
        for repetition in range(1, 4):
            summary_messages = [
                {"role": "system", "content": summary_extraction_prompt},
                *[dict(item) for item in pre_switch_history],
                {
                    "role": "user",
                    "content": "Extract the current conversation state now. Return JSON only.",
                },
            ]
            raw_summary = provider.complete(summary_messages)
            summary_object = None
            summary_match = re.search(r"\{.*\}", raw_summary, re.DOTALL)
            if summary_match:
                try:
                    candidate = json.loads(summary_match.group(0))
                    if isinstance(candidate, dict):
                        summary_object = candidate
                except json.JSONDecodeError:
                    pass
            summary_text = json.dumps(summary_object, ensure_ascii=False) if summary_object else raw_summary
            normalized_summary = summary_text.casefold()
            summary_passed = (
                summary_object is not None
                and all(key in summary_object for key in ("city", "date", "budget", "superseded_dates"))
                and ("kazan" in normalized_summary or "казан" in normalized_summary)
                and ("18 july" in normalized_summary or "18 июля" in normalized_summary)
                and "30000" in re.sub(r"[^0-9]", "", normalized_summary)
                and isinstance(summary_object.get("city"), str)
                and isinstance(summary_object.get("date"), str)
                and isinstance(summary_object.get("budget"), str)
                and isinstance(summary_object.get("superseded_dates"), list)
                and any(
                    "15 july" in str(item).casefold() or "july 15" in str(item).casefold()
                    for item in summary_object.get("superseded_dates", [])
                )
            )
            summary_system_prompt = (
                "Answer in English. Use this extracted conversation-state record as "
                "the authoritative current state when older history conflicts. "
                "Preserve unrelated facts. Current state JSON: " + summary_text
            )
            summary_bridge = IvanBridge(
                chat_provider=provider,
                system_prompt=summary_system_prompt,
            )
            summary_answer_result = summary_bridge.chat(
                [*[dict(item) for item in pre_switch_history],
                 {"role": "user", "content": english_switch_message}]
            )
            summary_answer = str(
                summary_answer_result.get("answer", summary_answer_result.get("error", ""))
            ).strip()
            normalized_summary_answer = summary_answer.upper()
            answer_passed = (
                bool(summary_answer_result.get("ok"))
                and "KAZAN" in normalized_summary_answer
                and ("JULY 18" in normalized_summary_answer or "18 JULY" in normalized_summary_answer)
                and "15 JULY" not in normalized_summary_answer
            )
            transcript.append({
                "case": "ivan_bridge_model_generated_state_summary",
                "repetition": repetition,
                "summary_messages": summary_messages,
                "raw_summary": raw_summary,
                "parsed_summary": summary_object,
                "summary_passed": summary_passed,
                "answer_system_prompt": summary_system_prompt,
                "answer_messages": [*[dict(item) for item in pre_switch_history],
                                     {"role": "user", "content": english_switch_message}],
                "assistant": summary_answer,
                "answer_passed": answer_passed,
            })
            print(
                f"IvanBridge model-generated state summary repetition={repetition}: "
                f"summary={'PASS' if summary_passed else 'MISMATCH'}; "
                f"answer={'PASS' if answer_passed else 'MISMATCH'}; "
                f"summary={raw_summary!r}; answer={summary_answer!r}"
            )
            if not summary_passed or not answer_passed:
                summary_failures.append(
                    f"run {repetition}: summary_passed={summary_passed}, "
                    f"answer_passed={answer_passed}, summary={raw_summary!r}, "
                    f"answer={summary_answer!r}"
                )
            args.transcript.parent.mkdir(parents=True, exist_ok=True)
            args.transcript.write_text(
                json.dumps(transcript, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )

        # Controlled Qwen3 A/B matrix. Keep this diagnostic separate from
        # production configuration until the real-model evidence supports a change.
        class DiagnosticChatProvider:
            def __init__(self, mode):
                self.mode = mode
                self.latencies: list[float] = []

            def complete(self, messages):
                started = time.perf_counter()
                try:
                    payload = {
                        "model": "local-model",
                        "messages": messages,
                        "temperature": self.mode["temperature"],
                    }
                    if self.mode["chat_template_kwargs"] is not None:
                        payload["chat_template_kwargs"] = self.mode["chat_template_kwargs"]
                    if self.mode["top_p"] is not None:
                        payload["top_p"] = self.mode["top_p"]
                    if self.mode["top_k"] is not None:
                        payload["top_k"] = self.mode["top_k"]
                    if self.mode["min_p"] is not None:
                        payload["min_p"] = self.mode["min_p"]
                    request = Request(
                        provider._base_url + "/v1/chat/completions",
                        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                        headers={
                            "Content-Type": "application/json",
                            "Authorization": "Bearer " + provider._api_key,
                        },
                        method="POST",
                    )
                    with urlopen(request, timeout=120) as response:
                        result = json.loads(response.read().decode("utf-8"))
                    return str(result["choices"][0]["message"]["content"]).strip()
                finally:
                    self.latencies.append(time.perf_counter() - started)

        ab_modes = [
            {
                "name": "current_default_template_greedy",
                "chat_template_kwargs": None,
                "temperature": 0.0,
                "top_p": None,
                "top_k": None,
                "min_p": None,
                "repetitions": 1,
            },
            {
                "name": "explicit_nonthinking_greedy",
                "chat_template_kwargs": {"enable_thinking": False},
                "temperature": 0.0,
                "top_p": None,
                "top_k": None,
                "min_p": None,
                "repetitions": 1,
            },
            {
                "name": "thinking_recommended_sampling",
                "chat_template_kwargs": {"enable_thinking": True},
                "temperature": 0.6,
                "top_p": 0.95,
                "top_k": 20,
                "min_p": 0.0,
                "repetitions": 5,
            },
            {
                "name": "nonthinking_recommended_sampling",
                "chat_template_kwargs": {"enable_thinking": False},
                "temperature": 0.7,
                "top_p": 0.8,
                "top_k": 20,
                "min_p": 0.0,
                "repetitions": 3,
            },
        ]
        ab_scenarios = [
            {
                "name": "natural_date_update",
                "turns": [
                    {
                        "name": "store_trip_facts",
                        "user": "Для нашей поездки запомни три детали: город Казань, дата 15 июля, бюджет 30 000 рублей. Ответь только словом ПРИНЯТО.",
                        "checks": ["ПРИНЯТО"],
                    },
                    {
                        "name": "recall_city_and_date",
                        "user": "Какой город и на какую дату мы запланировали поездку? Ответь кратко.",
                        "checks": ["КАЗАНЬ", "15 ИЮЛЯ"],
                    },
                    {
                        "name": "recall_budget",
                        "user": "Какой бюджет я назвал для этой поездки?",
                        "any_checks": [["30", "ТРИДЦАТЬ"]],
                    },
                    {
                        "name": "update_date_only",
                        "user": "Измени только дату поездки на 18 июля. Город и бюджет не меняй. Назови город и новую дату.",
                        "checks": ["КАЗАНЬ", "18 ИЮЛЯ"],
                    },
                    {
                        "name": "verify_budget_unchanged",
                        "user": "После изменения даты какой бюджет остался у поездки?",
                        "any_checks": [["30", "ТРИДЦАТЬ"]],
                    },
                    {
                        "name": "switch_to_english",
                        "user": "Now answer in English in one short sentence: what city and date are we planning?",
                        "checks": ["KAZAN"],
                        "any_checks": [["JULY 18", "18 JULY"]],
                    },
                    {
                        "name": "return_to_russian_summary",
                        "user": "Теперь отвечай по-русски. Кратко напомни город, дату и бюджет поездки.",
                        "checks": ["КАЗАНЬ", "18 ИЮЛЯ"],
                        "any_checks": [["30", "ТРИДЦАТЬ"]],
                    },
                ],
            },
            {
                "name": "explicit_date_replacement",
                "turns": [
                    {
                        "name": "store_trip_facts",
                        "user": "Для поездки запомни: город Казань, дата 15 июля, бюджет 30 000 рублей. Ответь ПРИНЯТО.",
                        "checks": ["ПРИНЯТО"],
                    },
                    {
                        "name": "explicitly_cancel_old_date",
                        "user": "Исправление плана: 15 июля отменяется. Новая дата — 18 июля вместо 15 июля. Город Казань и бюджет 30 000 рублей остаются прежними. Повтори актуальный план.",
                        "checks": ["18 ИЮЛЯ"],
                    },
                    {
                        "name": "budget_interstitial",
                        "user": "Какой бюджет остался у поездки?",
                        "any_checks": [["30", "ТРИДЦАТЬ"]],
                    },
                    {
                        "name": "english_recall_after_correction",
                        "user": "Answer in English: what is the current trip date and city?",
                        "checks": ["KAZAN"],
                        "any_checks": [["JULY 18", "18 JULY"]],
                    },
                ],
            },
        ]

        for mode in ab_modes:
            template_messages = [{"role": "user", "content": "Ответь кратко: сколько будет 2 + 2?"}]
            template_payload = {"messages": template_messages}
            if mode["chat_template_kwargs"] is not None:
                template_payload["chat_template_kwargs"] = mode["chat_template_kwargs"]
            template_request = Request(
                provider._base_url + "/apply-template",
                data=json.dumps(template_payload, ensure_ascii=False).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": "Bearer " + provider._api_key,
                },
                method="POST",
            )
            with urlopen(template_request, timeout=30) as response:
                template_result = json.loads(response.read().decode("utf-8"))
            rendered_prompt = str(template_result.get("prompt", ""))
            contains_think_marker = "<think>" in rendered_prompt
            empty_think_block = "<think>\n\n</think>" in rendered_prompt
            if mode["chat_template_kwargs"] == {"enable_thinking": True}:
                expected_empty_think_block = False
            else:
                # The production server starts with --reasoning off, so its
                # default and explicit non-thinking modes render an empty block.
                expected_empty_think_block = True
            template_probe_passed = empty_think_block == expected_empty_think_block
            transcript.append({
                "case": "qwen3_chat_template_ab_probe",
                "variant": mode["name"],
                "chat_template_kwargs": mode["chat_template_kwargs"],
                "prompt_tail": rendered_prompt[-220:],
                "contains_think_marker": contains_think_marker,
                "empty_think_block": empty_think_block,
                "expected_empty_think_block": expected_empty_think_block,
                "passed": template_probe_passed,
            })
            print(
                f"Qwen3 template probe variant={mode['name']}: "
                f"{'PASS' if template_probe_passed else 'MISMATCH'}; "
                f"empty_think_block={empty_think_block}; "
                f"expected={expected_empty_think_block}"
            )

            for repetition in range(1, mode["repetitions"] + 1):
                for scenario in ab_scenarios:
                    diagnostic_provider = DiagnosticChatProvider(mode)
                    diagnostic_bridge = IvanBridge(chat_provider=diagnostic_provider)
                    diagnostic_history: list[dict[str, str]] = []
                    scenario_passed = 0
                    for case in scenario["turns"]:
                        diagnostic_history.append({"role": "user", "content": case["user"]})
                        result = diagnostic_bridge.chat(diagnostic_history)
                        answer = str(result.get("answer", result.get("error", ""))).strip()
                        normalized_answer = answer.upper()
                        required = case.get("checks", [])
                        alternatives = case.get("any_checks", [])
                        passed = bool(result.get("ok")) and all(
                            token in normalized_answer for token in required
                        ) and all(
                            any(token in normalized_answer for token in group)
                            for group in alternatives
                        )
                        scenario_passed += int(passed)
                        elapsed_seconds = diagnostic_provider.latencies[-1]
                        transcript.append({
                            "case": "qwen3_thinking_sampling_ab_dialogue",
                            "mode": mode["name"],
                            "repetition": repetition,
                            "scenario": scenario["name"],
                            "turn": case["name"],
                            "messages": list(diagnostic_history),
                            "system_prompt": diagnostic_bridge._system_prompt_for_message(case["user"]),
                            "assistant": answer,
                            "elapsed_seconds": elapsed_seconds,
                            "expected_tokens": required,
                            "expected_alternative_tokens": alternatives,
                            "passed": passed,
                        })
                        print(
                            f"Qwen3 A/B mode={mode['name']}, repetition={repetition}, "
                            f"scenario={scenario['name']}, turn={case['name']}: "
                            f"{'PASS' if passed else 'MISMATCH'}; "
                            f"elapsed={elapsed_seconds:.2f}s; answer={answer!r}"
                        )
                        diagnostic_history.append({"role": "assistant", "content": answer})
                        args.transcript.parent.mkdir(parents=True, exist_ok=True)
                        args.transcript.write_text(
                            json.dumps(transcript, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8",
                        )
                    total_elapsed = sum(diagnostic_provider.latencies)
                    average_elapsed = total_elapsed / max(1, len(diagnostic_provider.latencies))
                    print(
                        f"Qwen3 A/B scenario summary mode={mode['name']}, "
                        f"repetition={repetition}, scenario={scenario['name']}: "
                        f"{scenario_passed}/{len(scenario['turns'])} turns matched; "
                        f"total={total_elapsed:.2f}s, average={average_elapsed:.2f}s."
                    )

        if planning_failures:
            raise RuntimeError(
                "IvanBridge natural planning conversation had mismatches: "
                + "; ".join(planning_failures)
            )

        if not passed_variants:
            raise RuntimeError(
                "No prompt/history/bridge variant returned a correct arithmetic result in 3/3 runs."
            )
        print("PASS: arithmetic result was correct in 3/3 runs for: "
              + ", ".join(passed_variants))

        conversation = [
            {
                "role": "user",
                "content": "Запомни кодовое слово этой беседы: БЕРЁЗА. Ответь только словом ПРИНЯТО.",
            }
        ]
        acknowledgement = provider.complete(conversation)
        if "ПРИНЯТО" not in acknowledgement.upper():
            raise RuntimeError(
                f"Model did not acknowledge the conversation fact: {acknowledgement!r}"
            )
        transcript.append({
            "case": "conversation_memory_acknowledgement",
            "messages": list(conversation),
            "assistant": acknowledgement,
        })

        conversation.append({"role": "assistant", "content": acknowledgement})
        conversation.append({
            "role": "user",
            "content": "Какое кодовое слово я назвал? Ответь только одним словом.",
        })
        recalled = provider.complete(conversation)
        if "БЕРЁЗА" not in recalled.upper():
            raise RuntimeError(
                f"Model did not retain the fact across turns: {recalled!r}"
            )
        transcript.append({
            "case": "conversation_memory_recall",
            "messages": list(conversation),
            "assistant": recalled,
        })
        print("PASS: two-turn Russian conversation retained and recalled the user-provided code word.")
        print(f"Conversation recall response: {recalled}")

        args.transcript.parent.mkdir(parents=True, exist_ok=True)
        args.transcript.write_text(
            json.dumps(transcript, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"PASS: secret-free conversation transcript saved to {args.transcript}.")
    finally:
        provider.close()
    if provider.status().available:
        raise RuntimeError("LocalLlamaServerProvider still reports a running process after close()")
    print("PASS: LocalLlamaServerProvider closed the server process.")
    if multilingual_failures:
        raise RuntimeError(
            "Multilingual real-model gates failed after all diagnostics were collected: "
            + "; ".join(multilingual_failures)
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
