import io
import json
import threading
import time
from pathlib import Path
import unittest
from unittest.mock import patch

from app.ivan_ai.providers import (
    ChatProviderError,
    OpenAICompatibleChatProvider,
    ProviderStatus,
    ProviderUnavailable,
    SpeechRecognizer,
    SpeechSynthesizer,
    UnconfiguredSpeechProvider,
)
from tools.local_provider_smoke import (
    _gemma3_role_sequence_is_valid,
    _load_russian_language_policy,
)




class Gemma3DiagnosticHistoryContractTests(unittest.TestCase):
    def test_accepts_system_first_alternating_conversation(self):
        self.assertTrue(_gemma3_role_sequence_is_valid([
            {"role": "system", "content": "Policy"},
            {"role": "user", "content": "Hello"},
            {"role": "assistant", "content": "Hi"},
            {"role": "user", "content": "Continue"},
        ]))

    def test_rejects_non_alternating_or_misplaced_system_messages(self):
        invalid_histories = (
            [{"role": "user", "content": "Hello"}, {"role": "user", "content": "Again"}],
            [{"role": "system", "content": "Policy"}, {"role": "user", "content": "Hello"},
             {"role": "user", "content": "Again"}],
            [{"role": "user", "content": "Hello"}, {"role": "system", "content": "Policy"},
             {"role": "user", "content": "Again"}],
            [{"role": "system", "content": "Policy"}, {"role": "user", "content": "Hello"},
             {"role": "assistant", "content": "Hi"}],
        )
        for messages in invalid_histories:
            with self.subTest(messages=messages):
                self.assertFalse(_gemma3_role_sequence_is_valid(messages))


class RussianLanguageReferenceContractTests(unittest.TestCase):
    def test_diagnostic_probe_loads_bounded_policy_without_full_reference(self):
        policy = _load_russian_language_policy()
        self.assertLessEqual(len(policy), 1200)
        self.assertIn("жи–ши", policy)
        self.assertIn("пунктуа", policy.lower())
        self.assertIn("ударени", policy.lower())
        self.assertIn("lookup не выполнялся", policy.lower())
        self.assertNotIn("SPECIFICATION ONLY", policy)

    def test_pronunciation_seed_records_are_explicitly_unverified(self):
        seed_path = (
            Path(__file__).resolve().parents[1]
            / "data"
            / "dictionaries"
            / "ru_pronunciation_seed.jsonl"
        )
        records = [
            json.loads(line)
            for line in seed_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        self.assertEqual(len(records), 7)
        self.assertTrue(
            all(record["stress"]["status"] == "seed_unverified" for record in records)
        )

class ProviderContractTests(unittest.TestCase):
    def test_unconfigured_tts_reports_unavailable_without_claiming_to_speak(self):
        provider = UnconfiguredSpeechProvider("local-tts", "Синтез речи")
        self.assertIsInstance(provider, SpeechSynthesizer)
        self.assertEqual(
            provider.status(),
            ProviderStatus("local-tts", False, "Синтез речи ещё не настроен"),
        )
        with self.assertRaises(ProviderUnavailable):
            provider.speak("Проверка")

    def test_unconfigured_asr_reports_unavailable_without_claiming_to_listen(self):
        provider = UnconfiguredSpeechProvider("local-asr", "Распознавание речи")
        self.assertIsInstance(provider, SpeechRecognizer)
        self.assertFalse(provider.status().available)
        with self.assertRaises(ProviderUnavailable):
            provider.start()
        with self.assertRaises(ProviderUnavailable):
            provider.stop()

    def test_status_is_immutable(self):
        status = ProviderStatus("test", False, "not configured")
        with self.assertRaises((AttributeError, TypeError)):
            status.available = True


class ChatProviderTests(unittest.TestCase):
    def test_missing_configuration_fails_clearly(self):
        provider = OpenAICompatibleChatProvider(environ={})
        self.assertFalse(provider.configuration()["configured"])
        with self.assertRaisesRegex(ChatProviderError, "ещё не настроен"):
            provider.complete([{"role": "user", "content": "Привет"}])

    @patch("urllib.request.urlopen")
    def test_openai_compatible_request_returns_real_content(self, urlopen):
        body = {"choices": [{"message": {"content": "Здравствуйте. Я на связи."}}]}
        response = io.BytesIO(json.dumps(body).encode("utf-8"))
        response.__enter__ = lambda: response
        response.__exit__ = lambda *args: False
        urlopen.return_value = response
        provider = OpenAICompatibleChatProvider(environ={
            "IVAN_AI_BASE_URL": "https://example.invalid/v1/",
            "IVAN_AI_MODEL": "test-model",
            "IVAN_AI_API_KEY": "test-secret",
        })
        answer = provider.complete([
            {"role": "user", "content": "Привет"},
        ])
        self.assertEqual(answer, "Здравствуйте. Я на связи.")
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "https://example.invalid/v1/chat/completions")
        self.assertEqual(request.get_header("Authorization"), "Bearer test-secret")
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(payload["model"], "test-model")
        self.assertEqual(payload["messages"][-1]["content"], "Привет")
        self.assertEqual(payload["temperature"], 0.7)
        self.assertEqual(urlopen.call_args.kwargs["timeout"], 45.0)

    @patch("urllib.request.urlopen")
    def test_gemma3_collapses_system_messages_and_enforces_alternating_turns(self, urlopen):
        body = {"choices": [{"message": {"content": "Готово."}}]}
        response = io.BytesIO(json.dumps(body).encode("utf-8"))
        response.__enter__ = lambda: response
        response.__exit__ = lambda *args: False
        urlopen.return_value = response
        provider = OpenAICompatibleChatProvider(
            environ={
                "IVAN_AI_BASE_URL": "http://127.0.0.1:12345/v1",
                "IVAN_AI_MODEL": "local-model",
            },
            chat_template_family="gemma3",
        )
        messages = [
            {"role": "system", "content": "Основная инструкция."},
            {"role": "system", "content": "Дополнительная языковая политика."},
            {"role": "user", "content": "Первый фрагмент запроса."},
            {"role": "user", "content": "Продолжение запроса."},
            {"role": "assistant", "content": "Промежуточный ответ."},
            {"role": "user", "content": "Последний вопрос."},
        ]

        self.assertEqual(provider.complete(messages), "Готово.")
        payload = json.loads(urlopen.call_args.args[0].data.decode("utf-8"))
        self.assertEqual(payload["messages"], [
            {
                "role": "system",
                "content": "Основная инструкция.\n\nДополнительная языковая политика.",
            },
            {
                "role": "user",
                "content": "Первый фрагмент запроса.\n\nПродолжение запроса.",
            },
            {"role": "assistant", "content": "Промежуточный ответ."},
            {"role": "user", "content": "Последний вопрос."},
        ])

    @patch("urllib.request.urlopen")
    def test_response_timeout_is_not_reported_as_connection_failure(self, urlopen):
        urlopen.side_effect = TimeoutError("timed out")
        provider = OpenAICompatibleChatProvider(environ={
            "IVAN_AI_BASE_URL": "http://127.0.0.1:12345/v1",
            "IVAN_AI_MODEL": "local-model",
        })
        with self.assertRaisesRegex(ChatProviderError, "не завершил ответ за установленное время ожидания"):
            provider.complete([{"role": "user", "content": "Составь подробный ответ."}])

    @patch("urllib.request.urlopen")
    def test_url_error_wrapped_socket_timeout_is_reported_as_timeout(self, urlopen):
        from urllib.error import URLError
        urlopen.side_effect = URLError(TimeoutError("timed out"))
        provider = OpenAICompatibleChatProvider(environ={
            "IVAN_AI_BASE_URL": "http://127.0.0.1:12345/v1",
            "IVAN_AI_MODEL": "local-model",
        })
        with self.assertRaisesRegex(ChatProviderError, "не завершил ответ за установленное время ожидания"):
            provider.complete([{"role": "user", "content": "Составь подробный ответ."}])

    @patch("urllib.request.urlopen")
    def test_history_window_preserves_system_policy_initial_facts_and_latest_turn(self, urlopen):
        body = {"choices": [{"message": {"content": "Kazan, July 20."}}]}
        response = io.BytesIO(json.dumps(body).encode("utf-8"))
        response.__enter__ = lambda: response
        response.__exit__ = lambda *args: False
        urlopen.return_value = response
        provider = OpenAICompatibleChatProvider(environ={
            "IVAN_AI_BASE_URL": "http://127.0.0.1:12345/v1",
            "IVAN_AI_MODEL": "local-model",
        }, temperature=0.0)
        messages = [
            {"role": "system", "content": "ACTIVE POLICY: latest correction wins."},
            {"role": "user", "content": "INITIAL FACTS: Kazan, July 15, budget 30,000."},
        ]
        for index in range(12):
            messages.extend([
                {"role": "user", "content": f"Follow-up question {index}: retain the trip facts."},
                {"role": "assistant", "content": f"Follow-up answer {index}."},
            ])
        messages.append({"role": "user", "content": "LATEST QUERY: report current city and date."})

        self.assertEqual(provider.complete(messages), "Kazan, July 20.")
        payload = json.loads(urlopen.call_args.args[0].data.decode("utf-8"))
        prepared = payload["messages"]
        self.assertEqual(len(prepared), 24)
        self.assertEqual(prepared[0], {
            "role": "system",
            "content": "ACTIVE POLICY: latest correction wins.",
        })
        self.assertEqual(prepared[1], {
            "role": "user",
            "content": "INITIAL FACTS: Kazan, July 15, budget 30,000.",
        })
        self.assertEqual(prepared[-1], {
            "role": "user",
            "content": "LATEST QUERY: report current city and date.",
        })
        self.assertEqual(
            sum(item["content"] == "INITIAL FACTS: Kazan, July 15, budget 30,000."
                for item in prepared),
            1,
        )

    @patch("urllib.request.urlopen")
    def test_local_provider_rejects_response_truncated_by_output_token_limit(self, urlopen):
        def response(payload):
            item = io.BytesIO(json.dumps(payload).encode("utf-8"))
            item.__enter__ = lambda: item
            item.__exit__ = lambda *args: False
            return item

        def route(request, timeout):
            if request.full_url.endswith("/chat/completions/input_tokens"):
                return response({"input_tokens": 64})
            return response({
                "choices": [{
                    "message": {"content": "Часть резюме"},
                    "finish_reason": "length",
                }],
                "usage": {"completion_tokens": 512},
            })

        urlopen.side_effect = route
        provider = OpenAICompatibleChatProvider(
            environ={
                "IVAN_AI_BASE_URL": "http://127.0.0.1:12345/v1",
                "IVAN_AI_MODEL": "local-model",
            },
            context_size=2048,
            max_output_tokens=512,
        )
        with self.assertRaisesRegex(ChatProviderError, "техническому лимиту токенов"):
            provider.complete([{"role": "user", "content": "Составь полное резюме по всем девяти разделам."}])
        self.assertEqual(provider._last_response_diagnostics["finish_reason"], "length")
        self.assertEqual(provider._last_response_diagnostics["usage"]["completion_tokens"], 512)

    @patch("urllib.request.urlopen")
    def test_local_history_window_preserves_all_user_facts_before_old_assistant_replies(self, urlopen):
        body = {"choices": [{"message": {"content": "Kazan, July 18."}}]}

        def response(payload):
            item = io.BytesIO(json.dumps(payload).encode("utf-8"))
            item.__enter__ = lambda: item
            item.__exit__ = lambda *args: False
            return item

        def route(request, timeout):
            if request.full_url.endswith("/chat/completions/input_tokens"):
                return response({"input_tokens": 128})
            return response(body)

        urlopen.side_effect = route
        provider = OpenAICompatibleChatProvider(
            environ={
                "IVAN_AI_BASE_URL": "http://127.0.0.1:12345/v1",
                "IVAN_AI_MODEL": "local-model",
            },
            temperature=0.0,
            context_size=2048,
            max_output_tokens=512,
        )
        user_turns = [
            "INITIAL FACTS: Kazan, July 15, budget 30,000.",
            "CORRECTION: replace only July 15 with July 18; preserve city and budget.",
        ]
        for index in range(11):
            user_turns.append(f"FOLLOW-UP USER FACT {index}: retain all earlier user facts.")
        user_turns.append("LATEST QUERY: report current city and date.")
        messages = [{"role": "system", "content": "ACTIVE POLICY: latest correction wins."}]
        for index, user_text in enumerate(user_turns):
            messages.append({"role": "user", "content": user_text})
            if index < len(user_turns) - 1:
                messages.append({"role": "assistant", "content": f"OLD ASSISTANT REPLY {index}."})

        self.assertEqual(provider.complete(messages), "Kazan, July 18.")
        payload = json.loads(urlopen.call_args.args[0].data.decode("utf-8"))
        prepared = payload["messages"]
        self.assertEqual(len(prepared), 24)
        prepared_user_texts = [item["content"] for item in prepared if item["role"] == "user"]
        self.assertEqual(prepared_user_texts, user_turns)
        self.assertIn("INITIAL FACTS: Kazan, July 15, budget 30,000.", prepared_user_texts)
        self.assertIn(
            "CORRECTION: replace only July 15 with July 18; preserve city and budget.",
            prepared_user_texts,
        )
        self.assertEqual(prepared[-1]["content"], "LATEST QUERY: report current city and date.")
        self.assertNotIn("OLD ASSISTANT REPLY 0.", [item["content"] for item in prepared])

    @patch("urllib.request.urlopen")
    def test_gemma3_long_history_prunes_complete_turn_pairs_without_merging_tasks(self, urlopen):
        token_count_calls = []

        def response(body):
            item = io.BytesIO(json.dumps(body).encode("utf-8"))
            item.__enter__ = lambda: item
            item.__exit__ = lambda *args: False
            return item

        def valid_turn_pairs(messages):
            roles = [item["role"] for item in messages]
            self.assertEqual(roles.count("system"), 1)
            self.assertEqual(roles[0], "system")
            turns = messages[1:]
            self.assertTrue(turns)
            self.assertEqual(turns[-1]["role"], "user")
            self.assertEqual(len(turns) % 2, 1)
            for index in range(0, len(turns) - 1, 2):
                self.assertEqual(turns[index]["role"], "user")
                self.assertEqual(turns[index + 1]["role"], "assistant")
                self.assertNotIn("\n\nВопрос номер", turns[index]["content"])

        def route(request, timeout):
            payload = json.loads(request.data.decode("utf-8"))
            if request.full_url.endswith("/chat/completions/input_tokens"):
                valid_turn_pairs(payload["messages"])
                token_count_calls.append(payload["messages"])
                count = 9999 if len(token_count_calls) == 1 else 100
                return response({"input_tokens": count})
            valid_turn_pairs(payload["messages"])
            return response({"choices": [{"message": {"content": "Готово."}}]})

        urlopen.side_effect = route
        provider = OpenAICompatibleChatProvider(
            environ={
                "IVAN_AI_BASE_URL": "http://127.0.0.1:12345/v1",
                "IVAN_AI_MODEL": "gemma-3-4b",
            },
            context_size=4096,
            max_output_tokens=512,
            chat_template_family="gemma3",
        )
        messages = [{"role": "system", "content": "Отвечай по-русски."}]
        for index in range(13):
            user_text = (
                "Запомни: кодовое слово — СЕВЕР."
                if index == 3 else f"Вопрос номер {index + 1}."
            )
            messages.append({"role": "user", "content": user_text})
            if index < 12:
                answer = "Кодовое слово — СЕВЕР." if index == 3 else f"Ответ номер {index + 1}."
                messages.append({"role": "assistant", "content": answer})

        self.assertEqual(provider.complete(messages), "Готово.")
        self.assertEqual(len(token_count_calls), 2)
        inference_requests = [
            call.args[0] for call in urlopen.call_args_list
            if call.args[0].full_url.endswith("/chat/completions")
        ]
        self.assertEqual(len(inference_requests), 1)
        prepared = json.loads(inference_requests[0].data.decode("utf-8"))["messages"]
        valid_turn_pairs(prepared)

        # The token-budget retry removes the oldest optional exchange atomically.
        first_user_content = "\n".join(
            item["content"] for item in token_count_calls[0] if item["role"] == "user"
        )
        final_user_content = "\n".join(
            item["content"] for item in prepared if item["role"] == "user"
        )
        self.assertIn("Вопрос номер 3.", first_user_content)
        self.assertNotIn("Вопрос номер 3.", final_user_content)
        self.assertIn("Ответ номер 3.", "\n".join(
            item["content"] for item in token_count_calls[0] if item["role"] == "assistant"
        ))
        self.assertNotIn("Ответ номер 3.", "\n".join(
            item["content"] for item in prepared if item["role"] == "assistant"
        ))

        prepared_turns = prepared[1:]
        user_contents = [item["content"] for item in prepared_turns[::2]]
        assistant_contents = [item["content"] for item in prepared_turns[1::2]]
        self.assertIn("Вопрос номер 1.", user_contents[0])
        self.assertIn("Ответ номер 1.", assistant_contents[0])
        self.assertTrue(any("Запомни: кодовое слово — СЕВЕР." in item for item in user_contents))
        self.assertTrue(any("Кодовое слово — СЕВЕР." in item for item in assistant_contents))
        self.assertEqual(user_contents[-1], "Вопрос номер 13.")
        for user_item, assistant_item in zip(user_contents[:-1], assistant_contents):
            if "Запомни:" in user_item:
                self.assertIn("Кодовое слово — СЕВЕР.", assistant_item)
            else:
                number = user_item.removeprefix("Вопрос номер ").removesuffix(".")
                self.assertIn(f"Ответ номер {number}.", assistant_item)

    @patch("urllib.request.urlopen")
    def test_local_message_window_preserves_explicit_remember_request(self, urlopen):
        def response(body):
            item = io.BytesIO(json.dumps(body).encode("utf-8"))
            item.__enter__ = lambda: item
            item.__exit__ = lambda *args: False
            return item

        def route(request, timeout):
            if request.full_url.endswith("/chat/completions/input_tokens"):
                payload = json.loads(request.data.decode("utf-8"))
                return response({"input_tokens": len(payload["messages"]) * 10})
            return response({"choices": [{"message": {"content": "СЕВЕР"}}]})

        urlopen.side_effect = route
        provider = OpenAICompatibleChatProvider(
            environ={
                "IVAN_AI_BASE_URL": "http://127.0.0.1:12345/v1",
                "IVAN_AI_MODEL": "local-model",
            },
            temperature=0.0,
            context_size=2048,
            max_output_tokens=512,
        )
        user_turns = ["INITIAL ANCHOR: arithmetic."]
        user_turns.append("Запомни для следующего вопроса: кодовое слово проекта — СЕВЕР.")
        user_turns.extend(f"Обычный вопрос номер {index}: ответь кратко." for index in range(28))
        user_turns.append("Какое кодовое слово проекта я попросил тебя запомнить?")
        messages = [{"role": "system", "content": "Отвечай по-русски."}]
        messages.extend({"role": "user", "content": item} for item in user_turns)

        self.assertEqual(provider.complete(messages), "СЕВЕР")
        inference = [
            call.args[0] for call in urlopen.call_args_list
            if call.args[0].full_url.endswith("/chat/completions")
        ]
        self.assertEqual(len(inference), 1)
        prepared = json.loads(inference[0].data.decode("utf-8"))["messages"]
        prepared_user_texts = [item["content"] for item in prepared if item["role"] == "user"]
        self.assertIn(user_turns[0], prepared_user_texts)
        self.assertIn(user_turns[1], prepared_user_texts)
        self.assertEqual(prepared_user_texts[-1], user_turns[-1])
        self.assertLessEqual(len(prepared), 24)

    @patch("urllib.request.urlopen")
    def test_local_message_window_preserves_memory_ack_at_exact_user_turn_limit(self, urlopen):
        def response(body):
            item = io.BytesIO(json.dumps(body).encode("utf-8"))
            item.__enter__ = lambda: item
            item.__exit__ = lambda *args: False
            return item

        def route(request, timeout):
            if request.full_url.endswith("/chat/completions/input_tokens"):
                payload = json.loads(request.data.decode("utf-8"))
                return response({"input_tokens": len(payload["messages"]) * 10})
            return response({"choices": [{"message": {"content": "СЕВЕР"}}]})

        urlopen.side_effect = route
        provider = OpenAICompatibleChatProvider(
            environ={
                "IVAN_AI_BASE_URL": "http://127.0.0.1:12345/v1",
                "IVAN_AI_MODEL": "local-model",
            },
            temperature=0.0,
            context_size=2048,
            max_output_tokens=512,
        )
        messages = [{"role": "system", "content": "Отвечай по-русски."}]
        messages.extend([
            {"role": "user", "content": "Первый вопрос."},
            {"role": "assistant", "content": "Ответ."},
            {"role": "user", "content": "Запомни: кодовое слово — СЕВЕР."},
            {"role": "assistant", "content": "Кодовое слово — СЕВЕР."},
        ])
        for index in range(19):
            messages.extend([
                {"role": "user", "content": f"Вопрос {index}."},
                {"role": "assistant", "content": f"Ответ {index}."},
            ])
        messages.append({
            "role": "user",
            "content": "Какое кодовое слово я попросил запомнить?",
        })

        self.assertEqual(provider.complete(messages), "СЕВЕР")
        inference = [
            call.args[0] for call in urlopen.call_args_list
            if call.args[0].full_url.endswith("/chat/completions")
        ]
        prepared = json.loads(inference[0].data.decode("utf-8"))["messages"]
        self.assertEqual(len([item for item in prepared if item["role"] == "user"]), 22)
        self.assertIn(
            "Кодовое слово — СЕВЕР.",
            [item["content"] for item in prepared if item["role"] == "assistant"],
        )
        self.assertEqual(
            [item["content"] for item in prepared if item["role"] == "user"][-1],
            "Какое кодовое слово я попросил запомнить?",
        )

    @patch("urllib.request.urlopen")
    def test_local_token_pruning_preserves_explicit_remember_request(self, urlopen):
        def response(body):
            item = io.BytesIO(json.dumps(body).encode("utf-8"))
            item.__enter__ = lambda: item
            item.__exit__ = lambda *args: False
            return item

        def route(request, timeout):
            if request.full_url.endswith("/chat/completions/input_tokens"):
                payload = json.loads(request.data.decode("utf-8"))
                return response({"input_tokens": len(payload["messages"]) * 100})
            return response({"choices": [{"message": {"content": "СЕВЕР"}}]})

        urlopen.side_effect = route
        provider = OpenAICompatibleChatProvider(
            environ={
                "IVAN_AI_BASE_URL": "http://127.0.0.1:12345/v1",
                "IVAN_AI_MODEL": "local-model",
            },
            temperature=0.0,
            context_size=512,
            max_output_tokens=8,
        )
        messages = [
            {"role": "system", "content": "Отвечай по-русски."},
            {"role": "user", "content": "INITIAL ANCHOR: arithmetic."},
            {"role": "user", "content": "Запомни для следующего вопроса: кодовое слово проекта — СЕВЕР."},
            {"role": "assistant", "content": "Кодовое слово — СЕВЕР."},
        ]
        for index in range(8):
            messages.extend([
                {"role": "user", "content": f"Старый вопрос {index}: " + ("лишний текст " * 8)},
                {"role": "assistant", "content": f"Старый ответ {index}: " + ("лишний текст " * 8)},
            ])
        messages.append({
            "role": "user",
            "content": "Какое кодовое слово проекта я попросил тебя запомнить?",
        })

        self.assertEqual(provider.complete(messages), "СЕВЕР")
        inference = [
            call.args[0] for call in urlopen.call_args_list
            if call.args[0].full_url.endswith("/chat/completions")
        ]
        self.assertEqual(len(inference), 1)
        prepared = json.loads(inference[0].data.decode("utf-8"))["messages"]
        prepared_user_texts = [item["content"] for item in prepared if item["role"] == "user"]
        self.assertIn("Запомни для следующего вопроса: кодовое слово проекта — СЕВЕР.", prepared_user_texts)
        self.assertIn(
            "Кодовое слово — СЕВЕР.",
            [item["content"] for item in prepared if item["role"] == "assistant"],
        )
        self.assertEqual(
            prepared_user_texts[-1],
            "Какое кодовое слово проекта я попросил тебя запомнить?",
        )

    @patch("urllib.request.urlopen")
    def test_local_token_guard_trims_old_turns_and_preserves_policy_anchor_and_latest(self, urlopen):
        def response(body):
            item = io.BytesIO(json.dumps(body).encode("utf-8"))
            item.__enter__ = lambda: item
            item.__exit__ = lambda *args: False
            return item

        def route(request, timeout):
            if request.full_url.endswith("/chat/completions/input_tokens"):
                payload = json.loads(request.data.decode("utf-8"))
                return response({"input_tokens": len(payload["messages"]) * 100})
            return response({"choices": [{"message": {"content": "Сохранено."}}]})

        urlopen.side_effect = route
        provider = OpenAICompatibleChatProvider(
            environ={
                "IVAN_AI_BASE_URL": "http://127.0.0.1:12345/v1",
                "IVAN_AI_MODEL": "local-model",
            },
            temperature=0.7,
            context_size=512,
            max_output_tokens=8,
            seed=0,
            top_k=64,
            top_p=0.95,
            min_p=0.0,
            repeat_penalty=1.0,
        )
        messages = [
            {"role": "system", "content": "ACTIVE POLICY: keep all rules."},
            {"role": "user", "content": "INITIAL FACT: KAZAN."},
            {"role": "user", "content": "OLD QUESTION 1"},
            {"role": "assistant", "content": "OLD ANSWER 1"},
            {"role": "user", "content": "OLD QUESTION 2"},
            {"role": "assistant", "content": "OLD ANSWER 2"},
            {"role": "user", "content": "LATEST QUESTION"},
        ]

        self.assertEqual(provider.complete(messages), "Сохранено.")
        count_calls = [
            call.args[0] for call in urlopen.call_args_list
            if call.args[0].full_url.endswith("/chat/completions/input_tokens")
        ]
        inference_calls = [
            call.args[0] for call in urlopen.call_args_list
            if call.args[0].full_url.endswith("/chat/completions")
        ]
        self.assertGreaterEqual(len(count_calls), 2)
        self.assertEqual(len(inference_calls), 1)
        payload = json.loads(inference_calls[0].data.decode("utf-8"))
        prepared = payload["messages"]
        self.assertEqual(payload["max_tokens"], 8)
        self.assertEqual(payload["seed"], 0)
        self.assertEqual(payload["temperature"], 0.7)
        self.assertEqual(payload["top_k"], 64)
        self.assertEqual(payload["top_p"], 0.95)
        self.assertEqual(payload["min_p"], 0.0)
        self.assertEqual(payload["repeat_penalty"], 1.0)
        self.assertLessEqual(len(prepared) * 100, 504)
        self.assertEqual(prepared[0]["content"], "ACTIVE POLICY: keep all rules.")
        self.assertEqual(prepared[1]["content"], "INITIAL FACT: KAZAN.")
        self.assertEqual(prepared[-1]["content"], "LATEST QUESTION")
        prepared_user_texts = [item["content"] for item in prepared if item["role"] == "user"]
        self.assertEqual(
            prepared_user_texts,
            ["INITIAL FACT: KAZAN.", "OLD QUESTION 1", "OLD QUESTION 2", "LATEST QUESTION"],
        )
        self.assertNotIn("OLD ANSWER 1", [item["content"] for item in prepared])
        self.assertNotIn("OLD ANSWER 2", [item["content"] for item in prepared])

    @patch("urllib.request.urlopen")
    def test_local_token_guard_rejects_mandatory_prompt_that_exceeds_budget_without_inference(self, urlopen):
        count_response = io.BytesIO(b'{"input_tokens": 512}')
        count_response.__enter__ = lambda: count_response
        count_response.__exit__ = lambda *args: False
        urlopen.return_value = count_response
        provider = OpenAICompatibleChatProvider(
            environ={
                "IVAN_AI_BASE_URL": "http://127.0.0.1:12345/v1",
                "IVAN_AI_MODEL": "local-model",
            },
            context_size=512,
            max_output_tokens=8,
        )
        with self.assertRaisesRegex(ChatProviderError, "не помещаются в контекст"):
            provider.complete([
                {"role": "system", "content": "ACTIVE POLICY"},
                {"role": "user", "content": "INITIAL FACT"},
                {"role": "user", "content": "LATEST MESSAGE"},
            ])
        self.assertEqual(urlopen.call_count, 1)
        self.assertTrue(urlopen.call_args.args[0].full_url.endswith("/chat/completions/input_tokens"))

    @patch("urllib.request.urlopen")
    def test_local_token_guard_fails_closed_when_token_count_endpoint_fails(self, urlopen):
        urlopen.side_effect = OSError("count endpoint unavailable")
        provider = OpenAICompatibleChatProvider(
            environ={
                "IVAN_AI_BASE_URL": "http://127.0.0.1:12345/v1",
                "IVAN_AI_MODEL": "local-model",
            },
            context_size=2048,
            max_output_tokens=512,
        )
        with self.assertRaisesRegex(ChatProviderError, "Запрос не отправлен"):
            provider.complete([{"role": "user", "content": "Проверка"}])
        self.assertEqual(urlopen.call_count, 1)
        self.assertTrue(urlopen.call_args.args[0].full_url.endswith("/chat/completions/input_tokens"))

    @patch("urllib.request.urlopen")
    def test_local_token_guard_rejects_oversized_message_instead_of_truncating(self, urlopen):
        provider = OpenAICompatibleChatProvider(
            environ={
                "IVAN_AI_BASE_URL": "http://127.0.0.1:12345/v1",
                "IVAN_AI_MODEL": "local-model",
            },
            context_size=2048,
        )
        with self.assertRaisesRegex(ChatProviderError, "не было обрезано"):
            provider.complete([{"role": "user", "content": "x" * 12001}])
        urlopen.assert_not_called()

    @patch("urllib.request.urlopen")
    def test_external_provider_does_not_use_local_token_endpoint_or_output_cap(self, urlopen):
        body = {"choices": [{"message": {"content": "Ответ"}}]}
        response = io.BytesIO(json.dumps(body).encode("utf-8"))
        response.__enter__ = lambda: response
        response.__exit__ = lambda *args: False
        urlopen.return_value = response
        provider = OpenAICompatibleChatProvider(environ={
            "IVAN_AI_BASE_URL": "https://example.invalid/v1",
            "IVAN_AI_MODEL": "remote-model",
        })
        self.assertEqual(provider.complete([{"role": "user", "content": "Привет"}]), "Ответ")
        self.assertEqual(urlopen.call_count, 1)
        request = urlopen.call_args.args[0]
        self.assertTrue(request.full_url.endswith("/chat/completions"))
        remote_payload = json.loads(request.data.decode("utf-8"))
        self.assertNotIn("max_tokens", remote_payload)
        self.assertNotIn("seed", remote_payload)

    @patch("urllib.request.urlopen")
    def test_openai_compatible_temperature_can_be_set_to_deterministic(self, urlopen):
        body = {"choices": [{"message": {"content": "42"}}]}
        response = io.BytesIO(json.dumps(body).encode("utf-8"))
        response.__enter__ = lambda: response
        response.__exit__ = lambda *args: False
        urlopen.return_value = response
        provider = OpenAICompatibleChatProvider(
            environ={
                "IVAN_AI_BASE_URL": "http://127.0.0.1:12345/v1",
                "IVAN_AI_MODEL": "local-model",
            },
            temperature=0.0,
        )
        self.assertEqual(
            provider.complete([{"role": "user", "content": "17 + 25"}]),
            "42",
        )
        payload = json.loads(urlopen.call_args.args[0].data.decode("utf-8"))
        self.assertEqual(payload["temperature"], 0.0)

    def test_rejects_temperature_outside_supported_range(self):
        with self.assertRaisesRegex(ValueError, "temperature must be between"):
            OpenAICompatibleChatProvider(environ={}, temperature=2.1)

    @patch("urllib.request.urlopen")
    def test_malformed_provider_response_is_reported_safely(self, urlopen):
        response = io.BytesIO(b'{"unexpected": true}')
        response.__enter__ = lambda: response
        response.__exit__ = lambda *args: False
        urlopen.return_value = response
        provider = OpenAICompatibleChatProvider(environ={
            "IVAN_AI_BASE_URL": "http://127.0.0.1:11434/v1",
            "IVAN_AI_MODEL": "local-model",
        })
        with self.assertRaisesRegex(ChatProviderError, "не содержит текста"):
            provider.complete([{"role": "user", "content": "Проверка"}])


class LocalLlamaServerProviderTests(unittest.TestCase):
    def test_rejects_paths_outside_managed_directory(self):
        from app.ivan_ai.providers import LocalLlamaServerProvider
        with self.assertRaisesRegex(ValueError, "trusted root directory"):
            LocalLlamaServerProvider(
                runtime_exe="/tmp/llama-server.exe",
                model_path="/managed/model.gguf",
                managed_root="/managed",
                model_sha256="0" * 64,
            )


    def test_rejects_symlink_parent_traversal_in_managed_root_before_resolution(self):
        import tempfile
        from pathlib import Path
        from app.ivan_ai.providers import LocalLlamaServerProvider
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            real_parent = base / "real-parent"
            target = real_parent / "subdir"
            target.mkdir(parents=True)
            linked_parent = base / "linked-parent"
            try:
                linked_parent.symlink_to(target, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("Directory symlinks are unavailable on this runner.")
            managed_root = linked_parent / ".." / "managed"
            with self.assertRaisesRegex(ValueError, "parent-directory traversal"):
                LocalLlamaServerProvider(
                    runtime_exe=base / "bundle" / "llama-server.exe",
                    model_path=managed_root / "model.gguf",
                    managed_root=managed_root,
                    model_sha256="0" * 64,
                )
            self.assertFalse((real_parent / "managed").exists())

    def test_rejects_symlinked_model_even_when_target_is_inside_managed_root(self):
        import tempfile
        from pathlib import Path
        from app.ivan_ai.providers import LocalLlamaServerProvider
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            managed_root = base / "managed"
            managed_root.mkdir()
            target = managed_root / "actual-model.gguf"
            target.write_bytes(b"model")
            linked_model = managed_root / "model.gguf"
            try:
                linked_model.symlink_to(target)
            except (OSError, NotImplementedError):
                self.skipTest("File symlinks are unavailable on this runner.")
            with self.assertRaisesRegex(ValueError, "символической ссылкой"):
                LocalLlamaServerProvider(
                    runtime_exe=base / "bundle" / "llama-server.exe",
                    model_path=linked_model,
                    managed_root=managed_root,
                    model_sha256="0" * 64,
                )

    def test_rejects_symlinked_runtime_root_before_resolution(self):
        import tempfile
        from pathlib import Path
        from app.ivan_ai.providers import LocalLlamaServerProvider
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            target = base / "real-runtime"
            target.mkdir()
            linked_root = base / "linked-runtime"
            try:
                linked_root.symlink_to(target, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("Directory symlinks are unavailable on this runner.")
            managed = base / "managed"
            managed.mkdir()
            model = managed / "model.gguf"
            model.write_bytes(b"model")
            with self.assertRaisesRegex(ValueError, "символической ссылкой"):
                LocalLlamaServerProvider(
                    runtime_exe=linked_root / "llama-server.exe",
                    model_path=model,
                    managed_root=managed,
                    runtime_root=linked_root,
                    model_sha256="0" * 64,
                )

    def test_rejects_symlinked_runtime_executable_ancestor(self):
        import tempfile
        from pathlib import Path
        from app.ivan_ai.providers import LocalLlamaServerProvider
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            real_dir = base / "real-runtime"
            real_dir.mkdir()
            linked_dir = base / "linked-runtime"
            try:
                linked_dir.symlink_to(real_dir, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("Directory symlinks are unavailable on this runner.")
            managed = base / "managed"
            managed.mkdir()
            model = managed / "model.gguf"
            model.write_bytes(b"model")
            with self.assertRaisesRegex(ValueError, "символической ссылкой"):
                LocalLlamaServerProvider(
                    runtime_exe=linked_dir / "llama-server.exe",
                    model_path=model,
                    managed_root=managed,
                    runtime_root=real_dir,
                    model_sha256="0" * 64,
                )

    def test_runtime_can_be_in_immutable_bundle_while_model_stays_in_data_root(self):
        import hashlib
        import tempfile
        from pathlib import Path
        from app.ivan_ai.providers import LocalLlamaServerProvider
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            bundle = root / "bundle"
            data = root / "user-data"
            bundle.mkdir()
            data.mkdir()
            runtime = bundle / "local-model" / "llama-server.exe"
            model = data / "models" / "model.gguf"
            runtime.parent.mkdir()
            model.parent.mkdir()
            runtime.write_bytes(b"runtime")
            model.write_bytes(b"model")
            provider = LocalLlamaServerProvider(
                runtime_exe=runtime,
                model_path=model,
                managed_root=data,
                runtime_root=bundle,
                model_sha256=hashlib.sha256(b"model").hexdigest(),
            )
            self.assertEqual(provider._runtime_exe, runtime.resolve())
            self.assertEqual(provider._model_path, model.resolve())
            self.assertEqual(provider._managed_root, data.resolve())

    def test_runtime_outside_bundle_is_rejected_even_if_model_is_valid(self):
        import tempfile
        from pathlib import Path
        from app.ivan_ai.providers import LocalLlamaServerProvider
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            bundle = root / "bundle"
            data = root / "data"
            outside = root / "outside"
            bundle.mkdir()
            data.mkdir()
            outside.mkdir()
            with self.assertRaisesRegex(ValueError, "trusted root directory"):
                LocalLlamaServerProvider(
                    runtime_exe=outside / "llama-server.exe",
                    model_path=data / "model.gguf",
                    managed_root=data,
                    runtime_root=bundle,
                    model_sha256="0" * 64,
                )

    def test_rejects_invalid_model_hash_and_context(self):
        from app.ivan_ai.providers import LocalLlamaServerProvider
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            LocalLlamaServerProvider(
                runtime_exe="/managed/llama-server.exe",
                model_path="/managed/model.gguf",
                managed_root="/managed",
                model_sha256="bad",
            )
        with self.assertRaisesRegex(ValueError, "context_size"):
            LocalLlamaServerProvider(
                runtime_exe="/managed/llama-server.exe",
                model_path="/managed/model.gguf",
                managed_root="/managed",
                model_sha256="0" * 64,
                context_size=999999,
            )

    def test_gemma_default_profile_uses_full_output_budget_and_natural_sampling(self):
        import hashlib
        import tempfile
        from pathlib import Path
        from app.ivan_ai.providers import LocalLlamaServerProvider

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            runtime = root / "llama-server.exe"
            model = root / "model.gguf"
            runtime.write_bytes(b"runtime")
            model.write_bytes(b"model")
            provider = LocalLlamaServerProvider(
                runtime,
                model,
                root,
                hashlib.sha256(b"model").hexdigest(),
                context_size=16384,
            )
            self.assertEqual(provider._temperature, 0.8)
            self.assertEqual(provider._top_k, 64)
            self.assertEqual(provider._top_p, 0.95)
            self.assertEqual(provider._min_p, 0.0)
            self.assertEqual(provider._repeat_penalty, 1.0)
            self.assertEqual(provider._context_size, 16384)
            self.assertEqual(provider._max_output_tokens, 4096)
            self.assertIsNone(provider._seed)

    def test_small_context_uses_a_safe_default_output_budget(self):
        import hashlib
        import tempfile
        from pathlib import Path
        from app.ivan_ai.providers import LocalLlamaServerProvider
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            runtime = root / "llama-server.exe"
            model = root / "model.gguf"
            runtime.write_bytes(b"runtime")
            model.write_bytes(b"model")
            provider = LocalLlamaServerProvider(
                runtime, model, root, hashlib.sha256(b"model").hexdigest(),
                context_size=512,
            )
            self.assertEqual(provider._max_output_tokens, 256)

    def test_explicit_output_budget_may_equal_context_size(self):
        import hashlib
        import tempfile
        from pathlib import Path
        from app.ivan_ai.providers import LocalLlamaServerProvider

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            runtime = root / "llama-server.exe"
            model = root / "model.gguf"
            runtime.write_bytes(b"runtime")
            model.write_bytes(b"model")
            provider = LocalLlamaServerProvider(
                runtime, model, root, hashlib.sha256(b"model").hexdigest(),
                context_size=4096,
                max_output_tokens=4096,
            )
            self.assertEqual(provider._context_size, 4096)
            self.assertEqual(provider._max_output_tokens, 4096)

    def test_model_hash_mismatch_prevents_process_launch(self):
        import hashlib
        import tempfile
        from pathlib import Path
        from app.ivan_ai.providers import LocalLlamaServerProvider, ChatProviderError
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            runtime = root / "llama-server.exe"
            model = root / "model.gguf"
            runtime.write_bytes(b"runtime")
            model.write_bytes(b"model")
            launched = []
            provider = LocalLlamaServerProvider(
                runtime, model, root, "0" * 64,
                process_factory=lambda **kwargs: launched.append(kwargs),
            )
            with self.assertRaisesRegex(ChatProviderError, "Контрольная сумма"):
                provider.complete([{"role": "user", "content": "Привет"}])
            self.assertEqual(launched, [])

    def test_server_command_is_loopback_only_and_never_uses_shell(self):
        import hashlib
        import subprocess
        import tempfile
        from pathlib import Path
        from unittest.mock import Mock
        from app.ivan_ai.providers import LocalLlamaServerProvider
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            runtime = root / "llama-server.exe"
            model = root / "model.gguf"
            runtime.write_bytes(b"runtime")
            model.write_bytes(b"model")
            process = Mock()
            process.poll.side_effect = [None, None, 0]
            process_factory = Mock(return_value=process)
            response = io.BytesIO(b'{}')
            response.status = 200
            response.__enter__ = lambda: response
            response.__exit__ = lambda *args: False
            provider = LocalLlamaServerProvider(
                runtime, model, root, hashlib.sha256(b"model").hexdigest(),
                max_output_tokens=1024,
                process_factory=process_factory,
                urlopen_fn=lambda *args, **kwargs: response,
                port_factory=lambda: 43123,
            )
            provider._start_locked()
            self.assertEqual(provider._chat_provider._temperature, 0.8)
            self.assertEqual(provider._chat_provider._top_k, 64)
            self.assertEqual(provider._chat_provider._top_p, 0.95)
            self.assertEqual(provider._chat_provider._min_p, 0.0)
            self.assertEqual(provider._chat_provider._repeat_penalty, 1.0)
            self.assertIsNone(provider._chat_provider._seed)
            self.assertEqual(provider._chat_provider._max_output_tokens, 1024)
            self.assertEqual(provider._chat_provider._timeout, 2700.0)
            options = process_factory.call_args.kwargs
            command = options["args"]
            self.assertEqual(command[command.index("--reasoning") + 1], "auto")
            self.assertEqual(command[command.index("--parallel") + 1], "1")
            self.assertEqual(options["cwd"], str(root.resolve()))
            self.assertFalse(options["shell"])
            # Production desktop launches stay silent; CI-only factories capture logs.
            self.assertIs(options["stdin"], subprocess.DEVNULL)
            self.assertIs(options["stdout"], subprocess.DEVNULL)
            self.assertIs(options["stderr"], subprocess.DEVNULL)
            self.assertIn("127.0.0.1", command)
            self.assertEqual(command[command.index("--host") + 1], "127.0.0.1")
            self.assertEqual(command[command.index("--port") + 1], "43123")
            self.assertNotIn("0.0.0.0", command)
            provider.close()
            process.terminate.assert_called_once()
            process.wait.assert_called_once()


    def test_startup_timeout_stops_the_process(self):
        import hashlib
        import tempfile
        from pathlib import Path
        from unittest.mock import Mock
        from app.ivan_ai.providers import LocalLlamaServerProvider, ChatProviderError
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            runtime = root / "llama-server.exe"
            model = root / "model.gguf"
            runtime.write_bytes(b"runtime")
            model.write_bytes(b"model")
            process = Mock()
            process.poll.side_effect = [None, 0]
            provider = LocalLlamaServerProvider(
                runtime, model, root, hashlib.sha256(b"model").hexdigest(),
                startup_timeout=0,
                process_factory=lambda **kwargs: process,
                port_factory=lambda: 43124,
            )
            with self.assertRaisesRegex(ChatProviderError, "не запустился"):
                provider.complete([{"role": "user", "content": "Проверка"}])
            process.terminate.assert_called_once()
            process.wait.assert_called_once()

    def test_startup_timeout_remains_primary_when_process_cleanup_fails(self):
        import hashlib
        import subprocess
        import tempfile
        from pathlib import Path
        from app.ivan_ai.providers import ChatProviderError, LocalLlamaServerProvider

        class ChildProcess:
            def __init__(self):
                self.returncode = None
                self.allow_terminate = False

            def poll(self):
                return self.returncode

            def terminate(self):
                if not self.allow_terminate:
                    raise OSError("terminate denied")
                self.returncode = 0

            def kill(self):
                raise OSError("kill denied")

            def wait(self, timeout=None):
                if self.returncode is None:
                    raise subprocess.TimeoutExpired("fake-server", timeout)
                return self.returncode

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            runtime = root / "llama-server.exe"
            model = root / "model.gguf"
            runtime.write_bytes(b"runtime")
            model.write_bytes(b"model")
            process = ChildProcess()
            provider = LocalLlamaServerProvider(
                runtime,
                model,
                root,
                hashlib.sha256(b"model").hexdigest(),
                startup_timeout=0,
                process_factory=lambda **kwargs: process,
                port_factory=lambda: 43130,
            )

            with self.assertRaisesRegex(
                ChatProviderError, "не запустился за отведённое время"
            ) as raised:
                provider.complete([{"role": "user", "content": "Проверка"}])

            self.assertTrue(
                any("не удалось остановить процесс" in note.lower()
                    for note in getattr(raised.exception, "__notes__", []))
            )
            self.assertIs(provider._process, process)

            process.allow_terminate = True
            provider.close()
            self.assertIsNone(provider._process)

    def test_process_exit_during_startup_is_reported(self):
        import hashlib
        import tempfile
        from pathlib import Path
        from unittest.mock import Mock
        from app.ivan_ai.providers import LocalLlamaServerProvider, ChatProviderError
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            runtime = root / "llama-server.exe"
            model = root / "model.gguf"
            runtime.write_bytes(b"runtime")
            model.write_bytes(b"model")
            process = Mock()
            process.poll.return_value = 2
            provider = LocalLlamaServerProvider(
                runtime, model, root, hashlib.sha256(b"model").hexdigest(),
                process_factory=lambda **kwargs: process,
                port_factory=lambda: 43125,
            )
            with self.assertRaisesRegex(ChatProviderError, "завершился во время запуска"):
                provider.complete([{"role": "user", "content": "Проверка"}])

    def test_close_waits_until_inflight_completion_finishes(self):
        from unittest.mock import Mock
        from app.ivan_ai.providers import LocalLlamaServerProvider

        request_started = threading.Event()
        allow_request_to_finish = threading.Event()
        close_started = threading.Event()
        terminated = threading.Event()

        class BlockingChatProvider:
            def complete(self, messages):
                request_started.set()
                if not allow_request_to_finish.wait(timeout=5):
                    raise AssertionError("test timed out waiting to release request")
                return "Ответ модели"

        class TrackedProcess:
            def __init__(self):
                self.exited = False

            def poll(self):
                return 0 if self.exited else None

            def terminate(self):
                terminated.set()
                self.exited = True

            def wait(self, timeout=None):
                return 0

        provider = LocalLlamaServerProvider.__new__(LocalLlamaServerProvider)
        provider._lock = threading.RLock()
        provider._chat_provider = BlockingChatProvider()
        provider._process = TrackedProcess()
        provider._base_url = "http://127.0.0.1:43128"
        provider._api_key = "test-key"
        provider._start_locked = Mock()

        results = []
        completion = threading.Thread(
            target=lambda: results.append(
                provider.complete([{"role": "user", "content": "Проверка"}])
            )
        )
        completion.start()
        self.assertTrue(request_started.wait(timeout=2))

        def close_provider():
            close_started.set()
            provider.close()

        closer = threading.Thread(target=close_provider)
        closer.start()
        self.assertTrue(close_started.wait(timeout=2))
        time.sleep(0.1)
        self.assertFalse(terminated.is_set(), "close terminated the server during inference")
        self.assertTrue(completion.is_alive())

        allow_request_to_finish.set()
        completion.join(timeout=2)
        closer.join(timeout=2)
        self.assertFalse(completion.is_alive())
        self.assertFalse(closer.is_alive())
        self.assertEqual(results, ["Ответ модели"])
        self.assertTrue(terminated.is_set())
        self.assertIsNone(provider._process)

    def test_shutdown_uses_kill_after_graceful_timeout(self):
        import hashlib
        import subprocess
        import tempfile
        from pathlib import Path
        from unittest.mock import Mock
        from app.ivan_ai.providers import LocalLlamaServerProvider
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            runtime = root / "llama-server.exe"
            model = root / "model.gguf"
            runtime.write_bytes(b"runtime")
            model.write_bytes(b"model")
            process = Mock()
            process.poll.side_effect = [None, None, 0]
            process.wait.side_effect = [
                subprocess.TimeoutExpired("llama-server", 10),
                None,
            ]
            response = io.BytesIO(b"{}")
            response.status = 200
            response.__enter__ = lambda: response
            response.__exit__ = lambda *args: False
            provider = LocalLlamaServerProvider(
                runtime, model, root, hashlib.sha256(b"model").hexdigest(),
                process_factory=lambda **kwargs: process,
                urlopen_fn=lambda *args, **kwargs: response,
                port_factory=lambda: 43126,
            )
            provider._start_locked()
            provider.close()
            process.terminate.assert_called_once()
            process.kill.assert_called_once()
            self.assertEqual(process.wait.call_count, 2)




    def test_failed_shutdown_keeps_process_handle_for_retry(self):
        import hashlib
        import subprocess
        import tempfile
        from pathlib import Path
        from unittest.mock import Mock
        from app.ivan_ai.providers import LocalLlamaServerProvider, ChatProviderError
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            runtime = root / "llama-server.exe"
            model = root / "model.gguf"
            runtime.write_bytes(b"runtime")
            model.write_bytes(b"model")
            process = Mock()
            process.poll.side_effect = lambda: None
            process.wait.side_effect = [
                subprocess.TimeoutExpired("llama-server", 10),
                subprocess.TimeoutExpired("llama-server", 5),
            ]
            process.kill.side_effect = OSError("kill failed")
            response = io.BytesIO(b"{}")
            response.status = 200
            response.__enter__ = lambda: response
            response.__exit__ = lambda *args: False
            provider = LocalLlamaServerProvider(
                runtime, model, root, hashlib.sha256(b"model").hexdigest(),
                process_factory=lambda **kwargs: process,
                urlopen_fn=lambda *args, **kwargs: response,
                port_factory=lambda: 43127,
            )
            provider._start_locked()
            with self.assertRaisesRegex(ChatProviderError, "гарантированно остановить"):
                provider.close()
            self.assertIs(provider._process, process)
            process.poll.side_effect = [None, 0]
            process.wait.side_effect = None
            process.kill.side_effect = None
            provider.close()
            self.assertIsNone(provider._process)




    def test_verify_model_rejects_managed_ancestor_replaced_after_initialization(self):
        import hashlib
        import tempfile
        from pathlib import Path
        from app.ivan_ai.providers import ChatProviderError, LocalLlamaServerProvider

        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            managed_parent = base / "managed-parent"
            managed_root = managed_parent / "managed"
            managed_root.mkdir(parents=True)
            runtime_root = base / "runtime"
            runtime_root.mkdir()
            runtime = runtime_root / "llama-server.exe"
            model = managed_root / "model.gguf"
            runtime.write_bytes(b"runtime")
            model.write_bytes(b"model")
            provider = LocalLlamaServerProvider(
                runtime_exe=runtime,
                model_path=model,
                managed_root=managed_root,
                runtime_root=runtime_root,
                model_sha256=hashlib.sha256(b"model").hexdigest(),
            )

            moved_parent = base / "managed-parent-original"
            managed_parent.rename(moved_parent)
            outside = base / "outside-managed"
            (outside / "managed").mkdir(parents=True)
            (outside / "managed" / "model.gguf").write_bytes(b"model")
            try:
                managed_parent.symlink_to(outside, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("Directory symlinks are unavailable on this runner.")

            with self.assertRaisesRegex(ChatProviderError, "Пути локального движка или модели"):
                provider._verify_model()

    def test_verify_model_rejects_runtime_ancestor_replaced_after_initialization(self):
        import hashlib
        import tempfile
        from pathlib import Path
        from app.ivan_ai.providers import ChatProviderError, LocalLlamaServerProvider

        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            runtime_parent = base / "runtime-parent"
            runtime_root = runtime_parent / "bundle"
            runtime_root.mkdir(parents=True)
            runtime = runtime_root / "llama-server.exe"
            managed_root = base / "managed"
            managed_root.mkdir()
            model = managed_root / "model.gguf"
            runtime.write_bytes(b"runtime")
            model.write_bytes(b"model")
            provider = LocalLlamaServerProvider(
                runtime_exe=runtime,
                model_path=model,
                managed_root=managed_root,
                runtime_root=runtime_root,
                model_sha256=hashlib.sha256(b"model").hexdigest(),
            )

            moved_parent = base / "runtime-parent-original"
            runtime_parent.rename(moved_parent)
            outside = base / "outside-runtime"
            (outside / "bundle").mkdir(parents=True)
            (outside / "bundle" / "llama-server.exe").write_bytes(b"runtime")
            try:
                runtime_parent.symlink_to(outside, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("Directory symlinks are unavailable on this runner.")

            with self.assertRaisesRegex(ChatProviderError, "Пути локального движка или модели"):
                provider._verify_model()

    def test_frozen_windows_launch_clears_and_restores_pyinstaller_dll_directory(self):
        from unittest.mock import Mock, patch
        from app.ivan_ai.providers import LocalLlamaServerProvider

        events = []
        process = Mock()
        provider = LocalLlamaServerProvider.__new__(LocalLlamaServerProvider)
        provider._process_factory = lambda **options: events.append("launch") or process
        set_dll_directory = Mock(side_effect=lambda path: events.append(("dll", path)) or 1)
        windll = Mock()
        windll.kernel32.SetDllDirectoryW = set_dll_directory

        with patch("sys.platform", "win32"), \
             patch("sys.frozen", True, create=True), \
             patch("sys._MEIPASS", r"C:\IvanAI\_internal", create=True), \
             patch("ctypes.windll", windll, create=True):
            result = provider._create_server_process({"args": ["fake-server.exe"]})

        self.assertIs(result, process)
        self.assertEqual(events, [
            ("dll", None),
            "launch",
            ("dll", r"C:\IvanAI\_internal"),
        ])

    def test_unfrozen_launch_does_not_change_dll_directory(self):
        from unittest.mock import Mock, patch
        from app.ivan_ai.providers import LocalLlamaServerProvider

        process = Mock()
        factory = Mock(return_value=process)
        provider = LocalLlamaServerProvider.__new__(LocalLlamaServerProvider)
        provider._process_factory = factory

        with patch("sys.platform", "win32"), \
             patch("sys.frozen", False, create=True):
            result = provider._create_server_process({"args": ["fake-server.exe"]})

        self.assertIs(result, process)
        factory.assert_called_once_with(args=["fake-server.exe"])

    def test_failed_pyinstaller_dll_restore_terminates_spawned_child(self):
        from unittest.mock import Mock, patch
        from app.ivan_ai.providers import LocalLlamaServerProvider

        process = Mock()
        provider = LocalLlamaServerProvider.__new__(LocalLlamaServerProvider)
        provider._process_factory = Mock(return_value=process)
        set_dll_directory = Mock(side_effect=[1, 0])
        windll = Mock()
        windll.kernel32.SetDllDirectoryW = set_dll_directory

        with patch("sys.platform", "win32"), \
             patch("sys.frozen", True, create=True), \
             patch("sys._MEIPASS", r"C:\IvanAI\_internal", create=True), \
             patch("ctypes.windll", windll, create=True):
            with self.assertRaisesRegex(OSError, "restore the application DLL"):
                provider._create_server_process({"args": ["fake-server.exe"]})

        process.terminate.assert_called_once()
        process.wait.assert_called_once_with(timeout=5)

    def test_failed_dll_restore_and_failed_child_cleanup_keep_process_for_close_retry(self):
        import hashlib
        import subprocess
        import tempfile
        from pathlib import Path
        from unittest.mock import Mock, patch
        from app.ivan_ai.providers import ChatProviderError, LocalLlamaServerProvider

        class ChildProcess:
            def __init__(self):
                self.returncode = None
                self.terminate_calls = 0
                self.kill_calls = 0
                self.allow_terminate = False

            def poll(self):
                return self.returncode

            def terminate(self):
                self.terminate_calls += 1
                if not self.allow_terminate:
                    raise OSError("terminate denied")
                self.returncode = 0

            def kill(self):
                self.kill_calls += 1
                raise OSError("kill denied")

            def wait(self, timeout=None):
                if self.returncode is None:
                    raise subprocess.TimeoutExpired("fake-server", timeout)
                return self.returncode

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            runtime = root / "llama-server.exe"
            model = root / "model.gguf"
            runtime.write_bytes(b"runtime")
            model.write_bytes(b"model")
            process = ChildProcess()
            provider = LocalLlamaServerProvider(
                runtime,
                model,
                root,
                hashlib.sha256(b"model").hexdigest(),
                process_factory=lambda **kwargs: process,
                port_factory=lambda: 43129,
            )
            set_dll_directory = Mock(side_effect=[1, 0])
            windll = Mock()
            windll.kernel32.SetDllDirectoryW = set_dll_directory

            with patch("sys.platform", "win32"), patch("sys.frozen", True, create=True), patch("sys._MEIPASS", "C:/IvanAI/_internal", create=True), patch("ctypes.windll", windll, create=True):
                with self.assertRaisesRegex(ChatProviderError, "Не удалось запустить локальный движок"):
                    provider.complete([{"role": "user", "content": "Проверка"}])

            self.assertEqual(process.terminate_calls, 1)
            self.assertEqual(process.kill_calls, 1)
            self.assertIs(provider._process, process)
            self.assertFalse(provider.status().available)

            # A later shutdown attempt can still reach and stop the owned child.
            process.allow_terminate = True
            provider.close()
            self.assertEqual(process.terminate_calls, 2)
            self.assertIsNone(provider._process)
            self.assertIsNone(provider._chat_provider)

    def test_live_child_without_ready_chat_provider_fails_safely_and_can_be_closed(self):
        import hashlib
        import tempfile
        from pathlib import Path
        from unittest.mock import Mock
        from app.ivan_ai.providers import ChatProviderError, LocalLlamaServerProvider

        class ChildProcess:
            def __init__(self):
                self.returncode = None
                self.terminate_calls = 0

            def poll(self):
                return self.returncode

            def terminate(self):
                self.terminate_calls += 1
                self.returncode = 0

            def wait(self, timeout=None):
                return self.returncode

            def kill(self):
                raise AssertionError("kill must not be needed after terminate succeeds")

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            runtime = root / "llama-server.exe"
            model = root / "model.gguf"
            runtime.write_bytes(b"runtime")
            model.write_bytes(b"model")
            factory = Mock(side_effect=AssertionError("must not launch a second child"))
            provider = LocalLlamaServerProvider(
                runtime,
                model,
                root,
                hashlib.sha256(b"model").hexdigest(),
                process_factory=factory,
            )
            process = ChildProcess()
            provider._process = process
            provider._chat_provider = None

            with self.assertRaisesRegex(ChatProviderError, "ещё не готов к запросам"):
                provider.complete([{"role": "user", "content": "Проверка"}])

            self.assertIs(provider._process, process)
            self.assertIsNone(provider._chat_provider)
            factory.assert_not_called()
            self.assertFalse(provider.status().available)

            provider.close()
            self.assertEqual(process.terminate_calls, 1)
            self.assertIsNone(provider._process)
            self.assertIsNone(provider._chat_provider)


if __name__ == "__main__":
    unittest.main()
