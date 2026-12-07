"""Real llama-server integration smoke test for the pinned Windows CI workflow."""
from __future__ import annotations

import argparse
import json
import os
import re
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


# Keep the real-model acceptance run on the exact LocalLlamaServerProvider defaults.
GEMMA_PRODUCTION_SAMPLING = {
    "temperature": 0.8,
    "seed": None,
    "top_k": 64,
    "top_p": 0.95,
    "min_p": 0.0,
    "repeat_penalty": 1.0,
}


def _normalize_diagnostic_answer(answer: str) -> str:
    """Remove Markdown emphasis markers without changing the underlying words."""
    return re.sub(r"\*\*(.*?)\*\*", r"\1", answer)


def _gemma3_role_sequence_is_valid(messages: list[dict[str, str]]) -> bool:
    """Check the Gemma template's system-first, alternating-turn request contract."""
    if not isinstance(messages, list) or not messages:
        return False
    roles = []
    for item in messages:
        if not isinstance(item, dict) or item.get("role") not in {"system", "user", "assistant"}:
            return False
        roles.append(item["role"])
    if roles.count("system") > 1 or ("system" in roles and roles[0] != "system"):
        return False
    if roles[0] == "system":
        roles = roles[1:]
    if not roles or roles[0] != "user" or roles[-1] != "user":
        return False
    return all(
        role == ("user" if index % 2 == 0 else "assistant")
        for index, role in enumerate(roles)
    )


def _load_russian_language_policy() -> str:
    """Load only the bounded diagnostic A/B policy, never the full specification."""
    policy_path = ROOT / "docs" / "RUSSIAN_LANGUAGE_SYSTEM_INSTRUCTION.md"
    policy_document = policy_path.read_text(encoding="utf-8")
    section_marker = "## Краткая инструкция для диагностического A/B"
    policy_start = policy_document.find(section_marker)
    if policy_start < 0:
        raise RuntimeError("Russian language instruction is missing the bounded diagnostic A/B section.")
    policy_end = policy_document.find("\n## ", policy_start + len(section_marker))
    if policy_end < 0:
        raise RuntimeError("Russian language diagnostic A/B section has no closing heading.")
    policy_text = policy_document[policy_start:policy_end].strip()
    if len(policy_text) > 1200:
        raise RuntimeError(
            f"Russian language diagnostic A/B policy exceeds 1,200 characters ({len(policy_text)})."
        )
    return policy_text


class DiagnosticChatProvider:
    """Apply one isolated sampling/template variant to a warmed local provider."""

    def __init__(self, wrapped_provider, mode: dict[str, object]):
        self.wrapped_provider = wrapped_provider
        self.mode = dict(mode)
        self.latencies: list[float] = []

    def complete(self, messages: list[dict[str, str]]) -> str:
        import urllib.request

        inner = self.wrapped_provider._chat_provider
        if inner is None:
            raise RuntimeError("The wrapped local provider has not completed its warm-up request")

        previous_temperature = inner._temperature
        inner._temperature = float(self.mode["temperature"])
        original_urlopen = urllib.request.urlopen
        started = time.perf_counter()

        def apply_diagnostic_parameters(request, *args, **kwargs):
            if (
                request.full_url.endswith("/chat/completions")
                and request.data is not None
            ):
                payload = json.loads(request.data.decode("utf-8"))
                template_kwargs = self.mode.get("chat_template_kwargs")
                if template_kwargs is not None:
                    payload["chat_template_kwargs"] = template_kwargs
                for key in ("top_p", "top_k", "min_p"):
                    value = self.mode.get(key)
                    if value is not None:
                        payload[key] = value
                request = urllib.request.Request(
                    request.full_url,
                    data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                    headers=dict(request.header_items()),
                    method=request.get_method(),
                )
            return original_urlopen(request, *args, **kwargs)

        urllib.request.urlopen = apply_diagnostic_parameters
        try:
            return self.wrapped_provider.complete(messages)
        finally:
            self.latencies.append(time.perf_counter() - started)
            urllib.request.urlopen = original_urlopen
            inner._temperature = previous_temperature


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
        chat_template_family="gemma3",
        context_size=2048,
        max_output_tokens=512,
        startup_timeout=240,
        **GEMMA_PRODUCTION_SAMPLING,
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
        from urllib.error import HTTPError
        from urllib.request import Request, urlopen
        import re
        from app.ivan_ai.main import IvanBridge

        user_prompt = "Ответь только числом: сколько будет 17 + 25?"
        full_system = (
            "Отвечай только на русском языке. Не переключай язык ответа. "
            "Язык интерфейса не меняй из-за текста сообщения."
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
                {"role": "system", "content": "Отвечай только на русском языке. Выполняй инструкции пользователя."},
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
            ],            "russian_system_with_assistant_history": [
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
        }
        passed_variants = []
        for variant_name, variant_messages in variants.items():
            answers = []
            expected_rejection = not _gemma3_role_sequence_is_valid(variant_messages)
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
                try:
                    with urlopen(request, timeout=120) as response:
                        result = json.loads(response.read().decode("utf-8"))
                except HTTPError as exc:
                    error_body = exc.read().decode("utf-8", errors="replace")
                    expected_template_error = (
                        expected_rejection
                        and exc.code == 400
                        and "Conversation roles must alternate" in error_body
                    )
                    if not expected_template_error:
                        raise RuntimeError(
                            f"Unexpected Gemma probe HTTP {exc.code} for {variant_name}: "
                            f"{error_body[:1000]}"
                        ) from exc
                    transcript.append({
                        "case": "gemma3_invalid_history_rejection",
                        "variant": variant_name,
                        "repetition": repetition,
                        "messages": variant_messages,
                        "http_status": exc.code,
                        "expected_rejection": True,
                    })
                    print(
                        f"Prompt/history probe variant={variant_name}, run={repetition}: "
                        "PASS; Gemma correctly rejected invalid role order with HTTP 400."
                    )
                    continue
                if expected_rejection:
                    raise RuntimeError(
                        f"Gemma unexpectedly accepted invalid role order for {variant_name}."
                    )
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

        # Orthography acceptance uses the same sampling profile as production.
        # Other A/B variants remain diagnostic only and cannot satisfy this gate.
        orthography_prompts = (
            (
                "missing_vowels",
                "Вставь пропущенные буквы: с_бака, тр_ва, м_роз. Запиши все три слова.",
                r"(?i)^\s*собака\s*,\s*трава\s*,\s*мороз\s*[.!]?\s*$",
                (),
            ),
            (
                "mineral_phrase_inflection",
                "Закончи предложение грамотно: «Корень всасывает воду и минеральные ...». Вставь подходящее существительное во множественном числе.",
                r"(?i)минеральные\s+(?:вещества|соли)",
                (),
            ),
            (
                "plant_answer",
                "Какая часть растения впитывает воду из почвы? Ответь одним коротким предложением.",
                r"(?i)кор(?:ень|ни)",
                (),
            ),
            (
                "antonym",
                "Подбери слово с противоположным значением к слову «смелый».",
                r"(?i)труслив|робк",
                (r"(?i)слабый",),
            ),
        )
        reference_policy = _load_russian_language_policy()
        orthography_variants = {
            "baseline_russian_production_profile": (
                "Отвечай по-русски.", GEMMA_PRODUCTION_SAMPLING["temperature"]
            ),
            "self_check_temp_0": (
                "Отвечай по-русски. Соблюдай нормы русской орфографии и грамматики. "
                "Перед отправкой проверь написание слов и окончания. Отвечай кратко и по существу.",
                0.0,
            ),
            "reference_policy_temp_0": (reference_policy, 0.0),
            "baseline_russian_temp_015": ("Отвечай по-русски.", 0.15),
            "self_check_temp_015": (
                "Отвечай по-русски. Соблюдай нормы русской орфографии и грамматики. "
                "Перед отправкой проверь написание слов и окончания. Отвечай кратко и по существу.",
                0.15,
            ),
        }
        normalization_examples = {
            "с**об**ака": "собака",
            "тр**ё**ва": "трёва",
            "с**к**бака": "скбака",
        }
        for raw_example, expected_normalized in normalization_examples.items():
            if _normalize_diagnostic_answer(raw_example) != expected_normalized:
                raise RuntimeError("Orthography probe Markdown-normalization self-test failed.")
        print("PASS: orthography probe preserves words while removing Markdown emphasis markers.")

        baseline_model_results = []
        baseline_application_results = []
        for variant_name, (system_text, temperature) in orthography_variants.items():
            diagnostic_provider = DiagnosticChatProvider(
                provider, {"temperature": temperature}
            )
            bridge = IvanBridge(
                chat_provider=diagnostic_provider, system_prompt=system_text
            )
            for case_name, prompt_text, expected_pattern, forbidden_patterns in orthography_prompts:
                raw_messages = [
                    {"role": "system", "content": system_text},
                    {"role": "user", "content": prompt_text},
                ]
                bridge_messages = [{"role": "user", "content": prompt_text}]
                for repetition in range(1, 3):
                    raw_answer = diagnostic_provider.complete(raw_messages).strip()
                    normalized_raw = _normalize_diagnostic_answer(raw_answer)
                    raw_matched = bool(re.search(expected_pattern, normalized_raw))
                    raw_forbidden = any(
                        re.search(pattern, normalized_raw)
                        for pattern in forbidden_patterns
                    )
                    model_passed = raw_matched and not raw_forbidden

                    final_answer = raw_answer
                    application_passed = None
                    if variant_name == "baseline_russian_production_profile":
                        result = bridge.chat(bridge_messages)
                        final_answer = str(result.get("answer", result.get("error", ""))).strip()
                        normalized_final = _normalize_diagnostic_answer(final_answer)
                        final_matched = bool(re.search(expected_pattern, normalized_final))
                        final_forbidden = any(
                            re.search(pattern, normalized_final)
                            for pattern in forbidden_patterns
                        )
                        application_passed = (
                            bool(result.get("ok")) and final_matched and not final_forbidden
                        )
                        baseline_application_results.append({
                            "test": case_name,
                            "repetition": repetition,
                            "passed": application_passed,
                            "answer": final_answer,
                        })
                    if variant_name == "baseline_russian_production_profile":
                        baseline_model_results.append({
                            "test": case_name,
                            "repetition": repetition,
                            "passed": model_passed,
                            "answer": raw_answer,
                        })

                    passed = model_passed and (
                        application_passed if application_passed is not None else True
                    )
                    transcript.append({
                        "case": "russian_orthography_ab_probe",
                        "variant": variant_name,
                        "temperature": temperature,
                        "test": case_name,
                        "repetition": repetition,
                        "system_prompt": system_text,
                        "system_prompt_characters": len(system_text),
                        "provider_context_size": provider._chat_provider._context_size,
                        "provider_input_budget": (
                            provider._chat_provider._context_size
                            - provider._chat_provider._max_output_tokens
                        ),
                        "token_preflight": "llama-server input_tokens endpoint; fail closed",
                        "messages": bridge_messages,
                        "raw_model_messages": raw_messages,
                        "assistant_raw": raw_answer,
                        "assistant": final_answer,
                        "model_passed": model_passed,
                        "application_passed": application_passed,
                        "expected_pattern": expected_pattern,
                        "forbidden_patterns": list(forbidden_patterns),
                        "passed": passed,
                    })
                    print(
                        f"Russian orthography A/B variant={variant_name}, "
                        f"temperature={temperature:.2f}, test={case_name}, "
                        f"run={repetition}: {'PASS' if passed else 'MISMATCH'}; "
                        f"raw={raw_answer!r}; final={final_answer!r}"
                    )

        expected_orthography_results = len(orthography_prompts) * 2
        if len(baseline_model_results) != expected_orthography_results or not all(
            item["passed"] for item in baseline_model_results
        ):
            failed = [
                f'{item["test"]} repetition={item["repetition"]}'
                for item in baseline_model_results if not item["passed"]
            ]
            raise RuntimeError(
                "Gemma 3 failed baseline Russian output checks: "
                + (", ".join(failed) if failed else "incomplete raw-model evidence")
            )
        if len(baseline_application_results) != expected_orthography_results or not all(
            item["passed"] for item in baseline_application_results
        ):
            failed = [
                f'{item["test"]} repetition={item["repetition"]}'
                for item in baseline_application_results if not item["passed"]
            ]
            raise RuntimeError(
                "IvanBridge post-generation Russian orthography gate failed: "
                + (", ".join(failed) if failed else "incomplete application evidence")
            )
        transcript.append({
            "case": "gemma3_baseline_russian_quality_gate",
            "model_results": baseline_model_results,
            "application_results": baseline_application_results,
            "passed": True,
        })
        print(
            "PASS: Gemma 3 baseline Russian output and IvanBridge post-generation "
            f"orthography gates passed ({expected_orthography_results}/{expected_orthography_results} each)."
        )

        local_chat_provider = getattr(provider, "_chat_provider", None)
        local_temperature = getattr(local_chat_provider, "_temperature", None)
        if local_temperature != GEMMA_PRODUCTION_SAMPLING["temperature"]:
            raise RuntimeError(
                "LocalLlamaServerProvider must use deterministic temperature 0.0; "
                f"received {local_temperature!r}"
            )

        # Live tokenizer guard: 12,000 characters are below the hard character
        # cap, but the Gemma 3 tokenizer counts this payload beyond the 1,536-token input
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
                "Live 12,000-character Gemma 3 prompt was not rejected by the context budget: "
                f"{oversized_error!r}"
            )
        if len(token_count_calls) != 1 or inference_calls:
            raise RuntimeError(
                "Oversized prompt did not fail closed after exactly one tokenizer check: "
                f"token_count_calls={len(token_count_calls)}, inference_calls={len(inference_calls)}"
            )
        transcript.append({
            "case": "live_gemma3_oversized_prompt_rejected_before_inference",
            "character_count": 12000,
            "token_count_endpoint_calls": len(token_count_calls),
            "inference_endpoint_calls": len(inference_calls),
            "rejection": oversized_error,
            "passed": True,
        })
        print(
            "PASS: real Gemma 3 tokenizer rejected the 12,000-character prompt "
            "after one token-count request; inference endpoint was not called."
        )

        transcript.append({
            "case": "local_provider_sampling_configuration",
            "sampling": dict(GEMMA_PRODUCTION_SAMPLING),
            "temperature": local_temperature,
            "passed": True,
        })
        print("PASS: local model sampling profile matches production defaults.")

        # Exercise a continuous Russian-only IvanBridge conversation and verify memory recall.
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

        # Longer Russian-only natural dialogue: retain and correct facts without losing context.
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
                "forbidden": ["15 ИЮЛЯ"],                "description": "update date again while retaining the independent budget correction",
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
            "input_tokens": oversized_input_tokens,            "input_budget": provider._context_size - provider._chat_provider._max_output_tokens,
            "inference_performed": False,
            "error": oversized_guard_error,
            "passed": True,
        })
        args.transcript.parent.mkdir(parents=True, exist_ok=True)
        args.transcript.write_text(
            json.dumps(transcript, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

        # Verify the GGUF-provided Gemma 3 chat template instead of applying
        # model-family-specific thinking switches.
        template_payload = {
            "messages": [{"role": "user", "content": "Ответь кратко: сколько будет 2 + 2?"}]
        }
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
        required_template_markers = (
            "<start_of_turn>user",
            "<end_of_turn>",
            "<start_of_turn>model",
        )
        missing_markers = [
            marker for marker in required_template_markers if marker not in rendered_prompt
        ]
        if missing_markers:
            raise RuntimeError(
                "Gemma 3 GGUF chat template is missing required turn markers: "
                + ", ".join(missing_markers)
            )
        transcript.append({
            "case": "gemma3_chat_template_probe",
            "required_markers": list(required_template_markers),
            "prompt_tail": rendered_prompt[-220:],
            "passed": True,
        })
        print("PASS: Gemma 3 GGUF chat template renders the expected turn markers.")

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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())