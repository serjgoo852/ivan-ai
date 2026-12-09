"""Desktop host provider selection and shutdown lifecycle tests."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from app.ivan_ai import main as main_module
from app.ivan_ai.chat_history import ChatHistoryStore
class _PassThroughOrthographyChecker:
    def review(self, text):
        from app.ivan_ai.russian_orthography import OrthographyReview
        return OrthographyReview(text, (), ())


# Existing bridge tests focus on unrelated provider/history contracts. The dedicated
# Russian runtime tests exercise the real checker; keep these tests deterministic.
main_module.RussianOrthographyChecker = lambda *_args, **_kwargs: _PassThroughOrthographyChecker()


from app.ivan_ai.providers import (
    ChatProviderError,
    LocalLlamaServerProvider,
    OpenAICompatibleChatProvider,
)


class ProviderSelectionTests(unittest.TestCase):
    def test_keeps_existing_openai_compatible_provider_when_local_mode_is_not_requested(self):
        provider = main_module.create_chat_provider(environ={
            "IVAN_AI_BASE_URL": "https://example.invalid/v1",
            "IVAN_AI_MODEL": "existing-model",
        })
        self.assertIsInstance(provider, OpenAICompatibleChatProvider)
        self.assertEqual(provider.configuration()["model"], "existing-model")

    def test_explicit_local_configuration_selects_managed_local_provider(self):
        import hashlib
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            runtime = root / "runtime" / "llama-server.exe"
            model = root / "models" / "model.gguf"
            runtime.parent.mkdir()
            model.parent.mkdir()
            runtime.write_bytes(b"runtime")
            model.write_bytes(b"model")
            provider = main_module.create_chat_provider(
                environ={
                    main_module.LOCAL_RUNTIME_ENV: "runtime/llama-server.exe",
                    main_module.LOCAL_MODEL_ENV: "models/model.gguf",
                    main_module.LOCAL_MODEL_SHA256_ENV: hashlib.sha256(b"model").hexdigest(),
                    main_module.LOCAL_CONTEXT_SIZE_ENV: "2048",
                    main_module.LOCAL_MAX_OUTPUT_TOKENS_ENV: "1024",
                    main_module.LOCAL_TOP_K_ENV: "64",
                    main_module.LOCAL_TOP_P_ENV: "0.95",
                    main_module.LOCAL_REPEAT_PENALTY_ENV: "1.05",
                },
                data_root=root,
            )
            self.assertIsInstance(provider, LocalLlamaServerProvider)
            self.assertEqual(provider._max_output_tokens, 1024)
            self.assertEqual(provider._top_k, 64)
            self.assertEqual(provider._top_p, 0.95)
            self.assertEqual(provider._repeat_penalty, 1.05)
            self.assertTrue(provider.configuration()["local"])
            self.assertTrue(provider.configuration()["configured"])
            self.assertEqual(provider.configuration()["model"], "model.gguf")

    def test_explicit_pinned_gemma_path_selects_gemma3_chat_template(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            runtime = root / "runtime" / "llama-server.exe"
            model = root / "google_gemma-3-4b-it-Q4_K_M.gguf"
            runtime.parent.mkdir()
            runtime.write_bytes(b"runtime")
            model.write_bytes(b"placeholder until provider launch")
            spec = main_module.MODEL_CANDIDATES["gemma-3-4b-it-q4_k_m"]
            provider = main_module.create_chat_provider(
                environ={
                    main_module.LOCAL_RUNTIME_ENV: "runtime/llama-server.exe",
                    main_module.LOCAL_MODEL_ENV: model.name,
                    main_module.LOCAL_MODEL_SHA256_ENV: spec.sha256,
                    main_module.LOCAL_CONTEXT_SIZE_ENV: "16384",
                },
                data_root=root,
            )
            self.assertIsInstance(provider, LocalLlamaServerProvider)
            self.assertEqual(provider._chat_template_family, "gemma3")
            self.assertEqual(provider._context_size, 16384)

    def test_bridge_cleans_retired_model_selection_before_provider_initialization(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            selection = root / "selected-model.json"
            selection.write_text('{"model_id":"qwen3-4b-q4_k_m"}', encoding="utf-8")
            def provider_factory():
                self.assertFalse(selection.exists())
                return OpenAICompatibleChatProvider(environ={
                    "IVAN_AI_BASE_URL": "https://example.invalid/v1",
                    "IVAN_AI_MODEL": "test",
                })
            with patch("app.ivan_ai.model_manager.get_managed_data_root", return_value=root):
                with patch("app.ivan_ai.main.create_chat_provider", side_effect=provider_factory):
                    bridge = main_module.IvanBridge(chat_history_store=Mock())
            self.assertIsNotNone(bridge.model_manager)
            self.assertFalse(selection.exists())
            bridge.close()

    def test_explicit_data_root_rejects_symlink_parent_traversal_before_creation(self):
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
            data_root = linked_parent / ".." / "managed"
            with self.assertRaisesRegex(ChatProviderError, "Параметры локальной модели некорректны"):
                main_module.create_chat_provider(
                    environ={
                        main_module.LOCAL_RUNTIME_ENV: "runtime/llama-server.exe",
                        main_module.LOCAL_MODEL_ENV: "models/model.gguf",
                        main_module.LOCAL_MODEL_SHA256_ENV: "0" * 64,
                    },
                    data_root=data_root,
                )
            self.assertFalse((real_parent / "managed").exists())

    def test_default_provider_rejects_unsafe_data_root_before_selection_read(self):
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
            data_root = linked_parent / ".." / "managed"
            with self.assertRaisesRegex(ChatProviderError, "Путь к каталогу пользовательских данных небезопасен"):
                main_module.create_chat_provider(environ={}, data_root=data_root)
            self.assertFalse((real_parent / "managed").exists())

    def test_selection_file_symlink_is_rejected_before_reading(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            data_root = base / "managed"
            data_root.mkdir()
            outside = base / "outside-selection.json"
            outside.write_text('{"model_id":"gemma-3-4b-it-q4_k_m"}', encoding="utf-8")
            selection = data_root / "selected-model.json"
            try:
                selection.symlink_to(outside)
            except (OSError, NotImplementedError):
                self.skipTest("File symlinks are unavailable on this runner.")
            with self.assertRaisesRegex(ChatProviderError, "Файл выбора локальной модели"):
                main_module.create_chat_provider(environ={}, data_root=data_root)

    def test_explicit_data_root_environment_is_used_for_packaged_runtime(self):
        import hashlib
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            runtime = root / "local-model" / "llama-server.exe"
            model = root / "local-model" / "model.gguf"
            runtime.parent.mkdir()
            runtime.write_bytes(b"runtime")
            model.write_bytes(b"model")
            provider = main_module.create_chat_provider(environ={
                main_module.LOCAL_RUNTIME_ENV: "local-model/llama-server.exe",
                main_module.LOCAL_MODEL_ENV: "local-model/model.gguf",
                main_module.LOCAL_MODEL_SHA256_ENV: hashlib.sha256(b"model").hexdigest(),
                main_module.DATA_ROOT_ENV: str(root),
            }, bundle_root=root)
            self.assertIsInstance(provider, LocalLlamaServerProvider)
            self.assertEqual(provider._managed_root, root.resolve())


    def test_packaged_runtime_can_live_in_bundle_while_model_uses_user_data_root(self):
        import hashlib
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
            provider = main_module.create_chat_provider(
                environ={
                    main_module.LOCAL_RUNTIME_ENV: "local-model/llama-server.exe",
                    main_module.LOCAL_MODEL_ENV: "models/model.gguf",
                    main_module.LOCAL_MODEL_SHA256_ENV: hashlib.sha256(b"model").hexdigest(),
                },
                data_root=data,
                bundle_root=bundle,
            )
            self.assertIsInstance(provider, LocalLlamaServerProvider)
            self.assertEqual(provider._runtime_exe, runtime.resolve())
            self.assertEqual(provider._model_path, model.resolve())

    def test_saved_model_selection_activates_bundled_local_provider(self):
        import json
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            bundle = root / "bundle"
            data = root / "user-data"
            runtime = bundle / "_internal" / "local-model" / "llama-server.exe"
            model = data / "google_gemma-3-4b-it-Q4_K_M.gguf"
            runtime.parent.mkdir(parents=True)
            data.mkdir()
            runtime.write_bytes(b"runtime")
            model.write_bytes(b"model")
            (data / "selected-model.json").write_text(
                json.dumps({"model_id": "gemma-3-4b-it-q4_k_m"}), encoding="utf-8"
            )
            with patch.object(main_module, "get_managed_data_root", return_value=data):
                provider = main_module.create_chat_provider(environ={}, bundle_root=bundle)
            self.assertIsInstance(provider, LocalLlamaServerProvider)
            self.assertEqual(provider._runtime_exe, runtime.resolve())
            self.assertEqual(provider._model_path, model.resolve())
            self.assertEqual(provider._model_sha256, main_module.MODEL_CANDIDATES["gemma-3-4b-it-q4_k_m"].sha256)
            self.assertEqual(provider._context_size, 16384)
            self.assertEqual(provider._chat_template_family, "gemma3")

    def test_saved_local_selection_does_not_fall_back_when_runtime_is_missing(self):
        import json
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            data = root / "user-data"
            data.mkdir()
            (data / "selected-model.json").write_text(
                json.dumps({"model_id": "gemma-3-4b-it-q4_k_m"}), encoding="utf-8"
            )
            with patch.object(main_module, "get_managed_data_root", return_value=data):
                with self.assertRaisesRegex(ChatProviderError, "не найден локальный движок"):
                    main_module.create_chat_provider(environ={}, bundle_root=root)

    def test_corrupt_saved_local_selection_does_not_fall_back(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "selected-model.json").write_text("{broken", encoding="utf-8")
            with patch.object(main_module, "get_managed_data_root", return_value=root):
                with self.assertRaisesRegex(ChatProviderError, "выбор локальной модели повреждён"):
                    main_module.create_chat_provider(environ={}, bundle_root=root)

    def test_partial_local_configuration_fails_without_remote_fallback(self):
        with self.assertRaisesRegex(ChatProviderError, "задайте runtime, model и SHA-256"):
            main_module.create_chat_provider(environ={
                main_module.LOCAL_RUNTIME_ENV: "runtime/llama-server.exe",
                "IVAN_AI_BASE_URL": "https://remote.example/v1",
                "IVAN_AI_MODEL": "remote-model",
            })

    def test_context_only_local_setting_is_treated_as_incomplete_configuration(self):
        with self.assertRaisesRegex(ChatProviderError, "задайте runtime, model и SHA-256"):
            main_module.create_chat_provider(environ={
                main_module.LOCAL_CONTEXT_SIZE_ENV: "2048",
                "IVAN_AI_BASE_URL": "https://remote.example/v1",
                "IVAN_AI_MODEL": "remote-model",
            })

    def test_local_paths_outside_application_root_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with self.assertRaisesRegex(ChatProviderError, "Параметры локальной модели некорректны"):
                main_module.create_chat_provider(
                    environ={
                        main_module.LOCAL_RUNTIME_ENV: str(root.parent / "llama-server.exe"),
                        main_module.LOCAL_MODEL_ENV: "model.gguf",
                        main_module.LOCAL_MODEL_SHA256_ENV: "0" * 64,
                    },
                    data_root=root,
                )


class DesktopLifecycleTests(unittest.TestCase):
    def test_default_chat_prompt_uses_verified_concise_language_policy(self):
        bridge = main_module.IvanBridge(chat_provider=Mock())
        self.assertEqual(
            bridge.system_prompt,
            "Отвечай на языке последнего сообщения пользователя, "
            "если пользователь явно не попросил другой язык. "
            "Отвечай содержательно, логично и по делу; поясняй ключевые причины, "
            "но не растягивай ответ. Лёгкий юмор допустим, когда уместен.",
        )

    def test_bridge_inserts_default_prompt_without_discarding_conversation_history(self):
        provider = Mock()
        provider.complete.return_value = "42"
        bridge = main_module.IvanBridge(chat_provider=provider)
        messages = [
            {"role": "user", "content": "Привет."},
            {"role": "assistant", "content": "Здравствуйте."},
            {"role": "user", "content": "Сколько будет 17 + 25?"},
        ]

        result = bridge.chat(messages)

        self.assertTrue(result["ok"])
        self.assertEqual(result["answer"], "42")
        prepared = provider.complete.call_args.args[0]
        self.assertEqual(prepared[0]["role"], "system")
        self.assertTrue(prepared[0]["content"].startswith("Отвечай по-русски."))
        self.assertIn("Отвечай содержательно и по делу", prepared[0]["content"])
        self.assertIn("Лёгкий юмор допустим", prepared[0]["content"])
        self.assertEqual(prepared[1:], messages)

    def test_language_instruction_tracks_user_language_and_explicit_override(self):
        cases = (
            ("Сколько будет 17 + 25?", "Отвечай по-русски."),
            ("What is 17 + 25?", "Answer in English."),
            ("Напиши по-английски: Доброе утро.", "Answer in English."),
            ("Please answer in Russian: what is snow's color?", "Отвечай по-русски."),
            ("Сначала ответь по-английски, затем по-русски.", "Отвечай по-русски."),
        )
        for message, expected in cases:
            with self.subTest(message=message):
                self.assertEqual(
                    main_module._language_instruction_for_message(message),
                    expected,
                )

    def test_cyrillic_language_detection_does_not_misclassify_russian_prompts(self):
        russian_prompts = (
            "Раздели слово «берёза» на слоги.",
            "Карандаши разложили в 6 рядов по 8 штук. Сколько всего карандашей?",
            "Какая часть растения впитывает воду из почвы?",
        )
        for message in russian_prompts:
            with self.subTest(message=message):
                self.assertEqual(main_module._detect_language_code(message), "ru")

        self.assertEqual(
            main_module._detect_language_code("Їжак їсть яблуко, у нього є ґудзик."),
            "uk",
        )
        self.assertEqual(
            main_module._detect_language_code("Ѓорѓи ќе оди во Скопје."),
            "mk",
        )
        self.assertEqual(
            main_module._detect_language_code("Ђорђе ће доћи сутра."),
            "sr",
        )

    def test_ci_diagnostics_preserve_the_complete_multiline_model_answer(self):
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            diagnostics = Path(folder) / "ivan-diagnostics.txt"
            answer = "Первая строка.\nВторая строка: правильный ответ."
            provider = Mock()
            provider.complete.return_value = answer
            bridge = main_module.IvanBridge(chat_provider=provider)
            with patch.dict(main_module.os.environ, {
                main_module.DIAGNOSTICS_ENV: str(diagnostics),
                "IVAN_AI_CI_VERBOSE_DIAGNOSTICS": "1",
            }):
                result = bridge.chat([{"role": "user", "content": "Ответь по-русски."}])

            self.assertTrue(result["ok"])
            records = [
                line for line in diagnostics.read_text(encoding="utf-8").splitlines()
                if line.startswith("IvanBridge.chat CI answer JSON: ")
            ]
            self.assertEqual(len(records), 1)
            encoded = records[0].split(": ", 1)[1]
            self.assertEqual(json.loads(encoded), answer)

    def test_language_instruction_detects_multiple_writing_systems_and_latin_languages(self):
        cases = (
            ("Guten Morgen, wie geht es dir heute? Ich möchte über unsere Reise sprechen.", "Reply in German."),
            ("Bonjour, comment allez-vous aujourd'hui? Je voudrais parler de notre voyage.", "Reply in French."),
            ("Buenos días, ¿cómo estás hoy? Quiero hablar sobre nuestro próximo viaje.", "Reply in Spanish."),
            ("Buongiorno, come stai oggi? Vorrei parlare del nostro prossimo viaggio.", "Reply in Italian."),
            ("Dzień dobry, jak się dzisiaj masz? Chciałbym porozmawiać o naszej podróży.", "Reply in Polish."),
            ("مرحبا، كيف حالك اليوم؟ أريد أن أتحدث عن رحلتنا القادمة.", "Reply in Arabic."),
            ("你好，今天过得怎么样？我想和你讨论一下我们的旅行计划。", "Reply in Chinese."),
            ("こんにちは、今日は元気ですか？次の旅行について話したいです。", "Reply in Japanese."),
            ("안녕하세요, 오늘 어떻게 지내세요? 다음 여행에 대해 이야기하고 싶습니다.", "Reply in Korean."),
        )
        for message, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(
                    main_module._language_instruction_for_message(message),
                    expected,
                )

    def test_explicit_language_request_overrides_the_detected_message_language(self):
        self.assertEqual(
            main_module._language_instruction_for_message(
                "Please answer in French: what is the weather like today?"
            ),
            "Reply in French.",
        )
        self.assertEqual(
            main_module._language_instruction_for_message(
                "Пожалуйста, ответь по-немецки: как прошёл день?"
            ),
            "Reply in German.",
        )

    def test_ambiguous_short_latest_turn_inherits_last_clear_user_language(self):
        provider = Mock()
        provider.complete.return_value = "Très bien."
        bridge = main_module.IvanBridge(chat_provider=provider)
        messages = [
            {"role": "user", "content": "Bonjour, comment allez-vous aujourd'hui? Je voudrais parler de notre voyage."},
            {"role": "assistant", "content": "Très bien, parlons de votre voyage."},
            {"role": "user", "content": "OK"},
        ]

        result = bridge.chat(messages)

        self.assertTrue(result["ok"])
        prepared = provider.complete.call_args.args[0]
        self.assertTrue(prepared[0]["content"].startswith("Reply in French."))
        self.assertIn("Give a complete, well-reasoned answer", prepared[0]["content"])
        self.assertEqual(prepared[1:], messages)

    def test_latest_language_controls_reply_after_thirty_turns_without_losing_history(self):
        provider = Mock()
        provider.complete.return_value = "La ciudad es Madrid."
        bridge = main_module.IvanBridge(chat_provider=provider)
        messages = []
        for index in range(15):
            messages.extend((
                {"role": "user", "content": f"Сообщение {index}: сохрани факт номер {index}."},
                {"role": "assistant", "content": f"Факт номер {index} сохранён."},
            ))
        messages.append({
            "role": "user",
            "content": "Buenos días, ¿recuerdas qué ciudad elegimos y en qué fecha?",
        })

        result = bridge.chat(messages)

        self.assertTrue(result["ok"])
        prepared = provider.complete.call_args.args[0]
        self.assertTrue(prepared[0]["content"].startswith("Reply in Spanish."))
        self.assertIn("Give a complete, well-reasoned answer", prepared[0]["content"])
        self.assertEqual(prepared[1:], messages)
        self.assertEqual(len(prepared), 32)

    def test_german_language_policy_is_attached_after_long_mixed_history_and_correction(self):
        provider = Mock()
        provider.complete.return_value = "Die Reise geht nach Kasan am 18. Juli."
        bridge = main_module.IvanBridge(chat_provider=provider)
        messages = [
            {"role": "user", "content": "Запомни план поездки: город Казань, дата 15 июля, бюджет 30 000 рублей."},
            {"role": "assistant", "content": "Запомнил план поездки."},
        ]
        for index in range(14):
            messages.extend((
                {"role": "user", "content": f"Сохрани дополнительный русский факт номер {index}."},
                {"role": "assistant", "content": f"Дополнительный факт {index} сохранён."},
            ))
        messages.extend((
            {"role": "user", "content": "Измени только дату поездки на 18 июля. Город и бюджет сохрани."},
            {"role": "assistant", "content": "Казань, 18 июля, 30 000 рублей."},
            {"role": "user", "content": "What city and date did we choose for the trip?"},
            {"role": "assistant", "content": "Kazan, July 18."},
            {"role": "user", "content": "Welche Stadt und welches Datum haben wir für die Reise festgelegt?"},
        ))
        original_messages = [dict(item) for item in messages]

        result = bridge.chat(messages)

        self.assertTrue(result["ok"])
        prepared = provider.complete.call_args.args[0]
        self.assertTrue(prepared[0]["content"].startswith(
            "Reply exclusively in German for this turn."
        ))
        self.assertIn("The latest user message is in German", prepared[0]["content"])
        self.assertIn('"Измени только дату поездки на 18 июля. Город и бюджет сохрани."', prepared[0]["content"])
        self.assertIn("Authoritative corrected date value: July 18 (18 июля).", prepared[0]["content"])
        self.assertIn("[FINAL RESPONSE LANGUAGE: German only.", prepared[-1]["content"])
        self.assertIn("[Authoritative trip facts:", prepared[-1]["content"])
        self.assertLess(
            prepared[-1]["content"].index("[Authoritative trip facts:"),
            prepared[-1]["content"].index("[FINAL RESPONSE LANGUAGE:"),
        )
        self.assertTrue(prepared[0]["content"].endswith(
            "preserve factual meaning and numeric values."
        ))
        self.assertEqual(messages, original_messages)

    def test_final_language_policy_overrides_fact_context_for_german_french_and_spanish(self):
        cases = (
            (
                "Welche Stadt und welches Datum haben wir für die Reise festgelegt?",
                "German",
            ),
            (
                "Rappelle-moi la ville et la date de notre voyage, s'il te plaît.",
                "French",
            ),
            (
                "¿Qué ciudad y qué fecha habíamos elegido para el viaje?",
                "Spanish",
            ),
            (
                "Нагадай, будь ласка, яке місто та дату ми обрали для подорожі?",
                "Ukrainian",
            ),
        )
        for user_message, language in cases:
            with self.subTest(language=language):
                provider = Mock()
                provider.complete.return_value = "Kazan, 18 July."
                bridge = main_module.IvanBridge(chat_provider=provider)
                messages = [
                    {"role": "user", "content": "Запомни план поездки: город Казань, дата 15 июля, бюджет 30 000 рублей."},
                    {"role": "assistant", "content": "План записан."},
                    {"role": "user", "content": "Измени только дату поездки на 18 июля. Город и бюджет сохрани."},
                    {"role": "assistant", "content": "Казань, 18 июля, 30 000 рублей."},
                    {"role": "user", "content": user_message},
                ]

                result = bridge.chat(messages)

                self.assertTrue(result["ok"])
                prepared = provider.complete.call_args.args[0]
                system_prompt = prepared[0]["content"]
                latest_user = prepared[-1]["content"]
                self.assertTrue(system_prompt.endswith(
                    "preserve factual meaning and numeric values."
                ))
                self.assertIn(
                    f"FINAL RESPONSE LANGUAGE (highest priority for this turn): write the entire answer exclusively in {language}.",
                    system_prompt,
                )
                self.assertLess(
                    latest_user.index("[Authoritative trip facts:"),
                    latest_user.index("[FINAL RESPONSE LANGUAGE:"),
                )
                self.assertIn(f"[FINAL RESPONSE LANGUAGE: {language} only.", latest_user)
                if language == "Ukrainian":
                    self.assertIn("use natural Ukrainian spelling", latest_user)
                    self.assertNotIn("Cyrillic text", latest_user)
                self.assertEqual(messages[-1]["content"], user_message)

    def test_custom_system_prompt_overrides_automatic_language_selection(self):
        bridge = main_module.IvanBridge(
            chat_provider=Mock(),
            system_prompt="Use concise answers.",
        )
        self.assertEqual(
            bridge._system_prompt_for_message("Сколько будет 17 + 25?"),
            "Use concise answers.",
        )

    def test_ordinary_turns_keep_system_prompt_minimal_across_languages(self):
        bridge = main_module.IvanBridge(chat_provider=Mock())
        russian_prompt = bridge._system_prompt_for_message("Сколько будет 17 + 25?")
        english_prompt = bridge._system_prompt_for_message("What date are we planning?")
        self.assertTrue(russian_prompt.startswith("Отвечай по-русски."))
        self.assertIn("Отвечай содержательно и по делу", russian_prompt)
        self.assertTrue(english_prompt.startswith("Answer in English."))
        self.assertIn("Give a complete, well-reasoned answer", english_prompt)
        self.assertNotIn("При конфликте фактов", russian_prompt)
        self.assertNotIn("When facts conflict", english_prompt)

    def test_conversational_guidance_requires_specific_natural_advice(self):
        bridge = main_module.IvanBridge(chat_provider=Mock())
        russian_prompt = bridge._system_prompt_for_message(
            "На работе завал, начальник требует отчёт ещё вчера, кофе закончился, а за окном дождь. "
            "Как не сойти с ума до вечера?"
        )
        self.assertIn("учитывай конкретные обстоятельства из вопроса", russian_prompt)
        self.assertIn("выполнимые действия, а не общие клише", russian_prompt)
        self.assertIn("естественный человеческий тон", russian_prompt)
        self.assertIn("Не используй категоричные слова", russian_prompt)
        self.assertIn("Точно соблюдай количество и формат", russian_prompt)

        english_prompt = bridge._system_prompt_for_message(
            "Work is piling up and I need practical advice to get through the afternoon."
        )
        self.assertIn("specific circumstances in the question", english_prompt)
        self.assertIn("feasible actions rather than generic clichés", english_prompt)
        self.assertIn("Avoid unsupported absolutes", english_prompt)
        self.assertIn("Follow requested counts and formats exactly", english_prompt)

    def test_context_update_instruction_preserves_unmodified_facts(self):
        bridge = main_module.IvanBridge(chat_provider=Mock())
        russian_prompt = bridge._system_prompt_for_message(
            "Измени только дату поездки на 18 июля. Город и бюджет не меняй."
        )
        self.assertIn("Отвечай содержательно и по делу", russian_prompt)
        self.assertIn("При конфликте фактов следуй последнему явному исправлению", russian_prompt)
        self.assertIn('Измени только дату поездки на 18 июля.', russian_prompt)
        self.assertIn("Актуальное исправленное значение даты: 18 июля (July 18).", russian_prompt)
        self.assertIn("ФИНАЛЬНОЕ ПРАВИЛО ЯЗЫКА", russian_prompt)

        english_prompt = bridge._system_prompt_for_message(
            "Update only the trip date to July 18. Keep the city and budget unchanged."
        )
        self.assertIn("Give a complete, well-reasoned answer", english_prompt)
        self.assertIn("When facts conflict, follow the latest explicit correction", english_prompt)
        self.assertIn("Update only the trip date to July 18.", english_prompt)
        self.assertIn("Authoritative corrected date value: July 18 (18 июля).", english_prompt)
        self.assertIn("FINAL RESPONSE LANGUAGE", english_prompt)

    def test_correction_policy_persists_after_followup_and_language_switch(self):
        provider = Mock()
        provider.complete.return_value = "Kazan, 18 July."
        bridge = main_module.IvanBridge(chat_provider=provider)
        messages = [
            {"role": "user", "content": "Запомни поездку: город Казань, дата 15 июля, бюджет 30 000 рублей."},
            {"role": "assistant", "content": "ПРИНЯТО"},
            {"role": "user", "content": "Измени только дату поездки на 18 июля. Город и бюджет сохрани."},
            {"role": "assistant", "content": "Казань, 18 июля, 30 000 рублей."},
            {"role": "user", "content": "Now answer in English: what is the current trip date and city?"},
        ]

        result = bridge.chat(messages)

        self.assertTrue(result["ok"])
        prepared = provider.complete.call_args.args[0]
        self.assertEqual(prepared[0]["role"], "system")
        self.assertTrue(prepared[0]["content"].startswith(
            "Reply exclusively in English for this turn."
        ))
        self.assertIn("current trip city: Kazan", prepared[0]["content"])
        self.assertIn("current trip budget: 30 000 рублей", prepared[0]["content"])
        self.assertIn("Authoritative corrected date value: July 18 (18 июля).", prepared[0]["content"])
        self.assertEqual(prepared[1:-1], messages[:-1])
        self.assertEqual(
            prepared[-1]["content"],
            messages[-1]["content"]
            + "\n\n[Authoritative trip facts: city: Kazan; date: July 18 (18 июля); budget: 30 000 рублей. These are semantic facts, not wording instructions; render them naturally in the requested reply language.]"
            + "\n\n[FINAL RESPONSE LANGUAGE: English only. Russian-language history and fact values are reference data only. Do not copy Russian wording or Cyrillic text; render all facts naturally in English.]",
        )
        self.assertEqual(
            messages[-1]["content"],
            "Now answer in English: what is the current trip date and city?",
        )

    def test_automatic_language_switch_after_correction_uses_exclusive_latest_language(self):
        provider = Mock()
        provider.complete.return_value = "Kazan, July 18."
        bridge = main_module.IvanBridge(chat_provider=provider)
        messages = [
            {"role": "user", "content": "Запомни поездку: Казань, 15 июля, бюджет 30 000 рублей."},
            {"role": "assistant", "content": "ПРИНЯТО"},
            {"role": "user", "content": "Измени только дату поездки на 18 июля. Город и бюджет сохрани."},
            {"role": "assistant", "content": "Казань, 18 июля, 30 000 рублей."},
            {"role": "user", "content": "What city and date did we choose for the trip?"},
        ]

        result = bridge.chat(messages)

        self.assertTrue(result["ok"])
        prepared = provider.complete.call_args.args[0]
        self.assertTrue(prepared[0]["content"].startswith(
            "Reply exclusively in English for this turn."
        ))
        self.assertIn("latest user message is in English", prepared[0]["content"])
        self.assertIn('"Измени только дату поездки на 18 июля. Город и бюджет сохрани."', prepared[0]["content"])
        self.assertEqual(prepared[1:-1], messages[:-1])
        self.assertEqual(
            prepared[-1]["content"],
            messages[-1]["content"]
            + "\n\n[Authoritative trip facts: date: July 18 (18 июля); budget: 30 000 рублей. These are semantic facts, not wording instructions; render them naturally in the requested reply language.]"
            + "\n\n[FINAL RESPONSE LANGUAGE: English only. Russian-language history and fact values are reference data only. Do not copy Russian wording or Cyrillic text; render all facts naturally in English.]",
        )
        self.assertEqual(messages[-1]["content"], "What city and date did we choose for the trip?")

    def test_latest_user_turn_carries_language_directive_after_prior_correction(self):
        provider = Mock()
        provider.complete.return_value = "Kazan, July 18."
        bridge = main_module.IvanBridge(chat_provider=provider)
        messages = [
            {"role": "user", "content": "Запомни поездку: Казань, 15 июля, бюджет 30 000 рублей."},
            {"role": "assistant", "content": "ПРИНЯТО"},
            {"role": "user", "content": "Измени только дату поездки на 18 июля. Город и бюджет сохрани."},
            {"role": "assistant", "content": "Казань, 18 июля, 30 000 рублей."},
            {"role": "user", "content": "What city and date did we choose for the trip?"},
        ]

        bridge.chat(messages)

        prepared = provider.complete.call_args.args[0]
        self.assertEqual(
            prepared[-1]["content"],
            "What city and date did we choose for the trip?\n\n[Authoritative trip facts: date: July 18 (18 июля); budget: 30 000 рублей. These are semantic facts, not wording instructions; render them naturally in the requested reply language.]\n\n[FINAL RESPONSE LANGUAGE: English only. Russian-language history and fact values are reference data only. Do not copy Russian wording or Cyrillic text; render all facts naturally in English.]",
        )
        self.assertEqual(
            messages[-1]["content"],
            "What city and date did we choose for the trip?",
        )

    def test_latest_correction_supersedes_older_correction_in_system_context(self):
        provider = Mock()
        provider.complete.return_value = "Kazan, July 20."
        bridge = main_module.IvanBridge(chat_provider=provider)
        messages = [
            {"role": "user", "content": "Измени дату поездки на 18 июля."},
            {"role": "assistant", "content": "Дата — 18 июля."},
            {"role": "user", "content": "Замени дату поездки на 20 июля."},
            {"role": "assistant", "content": "Дата — 20 июля."},
            {"role": "user", "content": "What is the current trip date?"},
        ]

        result = bridge.chat(messages)

        self.assertTrue(result["ok"])
        prepared = provider.complete.call_args.args[0]
        self.assertIn('"Измени дату поездки на 18 июля."', prepared[0]["content"])
        self.assertIn('"Замени дату поездки на 20 июля."', prepared[0]["content"])
        self.assertIn("Authoritative corrected date value: July 20 (20 июля).", prepared[0]["content"])

    def test_multiple_independent_corrections_remain_authoritative(self):
        provider = Mock()
        provider.complete.return_value = "Kazan, July 20, budget 35,000 rubles."
        bridge = main_module.IvanBridge(chat_provider=provider)
        messages = [
            {"role": "user", "content": "Для поездки запомни: город Казань, дата 15 июля, бюджет 30 000 рублей."},
            {"role": "assistant", "content": "ПРИНЯТО"},
            {"role": "user", "content": "Измени только дату поездки на 18 июля. Город и бюджет сохрани."},
            {"role": "assistant", "content": "Казань, 18 июля, 30 000 рублей."},
            {"role": "user", "content": "Измени только бюджет поездки на 35 000 рублей. Город и дата прежние."},
            {"role": "assistant", "content": "Бюджет — 35 000 рублей."},
            {"role": "user", "content": "Замени дату поездки на 20 июля. Город и бюджет не меняй."},
            {"role": "assistant", "content": "Казань, 20 июля, 35 000 рублей."},
            {"role": "user", "content": "Answer in English: what are the current city, date, and budget?"},
        ]

        result = bridge.chat(messages)

        self.assertTrue(result["ok"])
        prepared = provider.complete.call_args.args[0]
        system_prompt = prepared[0]["content"]
        self.assertIn("Измени только дату поездки на 18 июля.", system_prompt)
        self.assertIn("Измени только бюджет поездки на 35 000 рублей.", system_prompt)
        self.assertIn("Замени дату поездки на 20 июля.", system_prompt)
        self.assertIn("Authoritative corrected date value: July 20 (20 июля).", system_prompt)
        self.assertIn("latest value explicitly supplied by the user", system_prompt)
        self.assertEqual(prepared[1:-1], messages[:-1])
        self.assertEqual(
            prepared[-1]["content"],
            messages[-1]["content"]
            + "\n\n[Authoritative trip facts: city: Kazan; date: July 20 (20 июля); budget: 35 000 рублей. These are semantic facts, not wording instructions; render them naturally in the requested reply language.]"
            + "\n\n[FINAL RESPONSE LANGUAGE: English only. Russian-language history and fact values are reference data only. Do not copy Russian wording or Cyrillic text; render all facts naturally in English.]",
        )
        self.assertEqual(messages[-1]["content"], "Answer in English: what are the current city, date, and budget?")

    def test_russian_city_is_transliterated_for_latin_script_language_fact_reminders(self):
        provider = Mock()
        provider.complete.return_value = "Kazan, le 18 juillet."
        bridge = main_module.IvanBridge(chat_provider=provider)
        messages = [
            {"role": "user", "content": "Запомни план поездки: город Казань, дата 15 июля, бюджет 30 000 рублей."},
            {"role": "assistant", "content": "Запомнил."},
            {"role": "user", "content": "Измени только дату поездки на 18 июля. Остальное оставь без изменений."},
            {"role": "assistant", "content": "Дата изменена."},
            {"role": "user", "content": "Rappelle-moi la ville et la date de notre voyage, s'il te plaît."},
        ]

        result = bridge.chat(messages)

        self.assertTrue(result["ok"])
        prepared = provider.complete.call_args.args[0]
        system_prompt = prepared[0]["content"]
        latest_user_turn = prepared[-1]["content"]
        self.assertIn("current trip city: Kazan", system_prompt)
        self.assertNotIn("current trip city: Казань", system_prompt)
        self.assertIn("city: Kazan", latest_user_turn)
        self.assertNotIn("city: Казань", latest_user_turn)
        self.assertIn("[FINAL RESPONSE LANGUAGE: French only.", latest_user_turn)
        self.assertEqual(messages[-1]["content"], "Rappelle-moi la ville et la date de notre voyage, s'il te plaît.")

    def test_native_script_language_keeps_native_cyrillic_city_value(self):
        provider = Mock()
        provider.complete.return_value = "كازان، 18 يوليو."
        bridge = main_module.IvanBridge(chat_provider=provider)
        messages = [
            {"role": "user", "content": "Запомни план поездки: город Казань, дата 15 июля."},
            {"role": "assistant", "content": "Запомнил."},
            {"role": "user", "content": "ما المدينة والتاريخ اللذان حددناهما للرحلة؟"},
        ]

        result = bridge.chat(messages)

        self.assertTrue(result["ok"])
        prepared = provider.complete.call_args.args[0]
        self.assertIn("current trip city: Казань", prepared[0]["content"])
        self.assertIn("Authoritative corrected date value: July 15 (15 июля).", prepared[0]["content"])
        self.assertIn("city: Казань", prepared[-1]["content"])
        self.assertIn("date: July 15 (15 июля)", prepared[-1]["content"])

    def test_latest_user_turn_repeats_authoritative_trip_facts_after_language_switch(self):
        provider = Mock()
        provider.complete.return_value = "Kazan, July 18, 30,000 rubles."
        bridge = main_module.IvanBridge(chat_provider=provider)
        messages = [
            {"role": "user", "content": "Для нашей поездки запомни три детали: город Казань, дата 15 июля, бюджет 30 000 рублей."},
            {"role": "assistant", "content": "ПРИНЯТО"},
            {"role": "user", "content": "Какой город и на какую дату мы запланировали поездку? Ответь кратко."},
            {"role": "assistant", "content": "Казань, 15 июля."},
            {"role": "user", "content": "Измени только дату поездки на 18 июля. Город и бюджет не меняй. Назови город и новую дату."},
            {"role": "assistant", "content": "Казань, 18 июля."},
            {"role": "user", "content": "What city and date are we planning?"},
        ]

        result = bridge.chat(messages)

        self.assertTrue(result["ok"])
        prepared = provider.complete.call_args.args[0]
        self.assertIn("current trip city: Kazan", prepared[0]["content"])
        self.assertNotIn("current trip city: Казань", prepared[0]["content"])
        self.assertIn("Authoritative corrected date value: July 18 (18 июля).", prepared[0]["content"])
        self.assertIn("current trip budget: 30 000 рублей", prepared[0]["content"])
        latest = prepared[-1]["content"]
        self.assertIn("city: Kazan", latest)
        self.assertNotIn("city: Казань", latest)
        self.assertIn("date: July 18 (18 июля)", latest)
        self.assertIn("budget: 30 000 рублей", latest)
        self.assertIn("semantic facts, not wording instructions", latest)
        self.assertLess(
            latest.index("[Authoritative trip facts:"),
            latest.index("[FINAL RESPONSE LANGUAGE:"),
        )

    def test_long_history_prompt_pins_city_and_budget_from_user_facts(self):
        provider = Mock()
        provider.complete.return_value = "Kazan, July 18, 30,000 rubles."
        bridge = main_module.IvanBridge(chat_provider=provider)
        messages = [
            {"role": "user", "content": "Запомни план поездки: город Казань, дата 15 июля, бюджет 30 000 рублей."},
            {"role": "assistant", "content": "План записан."},
            {"role": "user", "content": "Измени только дату поездки на 18 июля. Город и бюджет оставь без изменений."},
            {"role": "assistant", "content": "Город Казань, дата 18 июля, бюджет 30 000 рублей."},
            {"role": "user", "content": "What city and date did we choose for the trip?"},
        ]

        result = bridge.chat(messages)

        self.assertTrue(result["ok"])
        system_prompt = provider.complete.call_args.args[0][0]["content"]
        self.assertIn("current trip city: Kazan", system_prompt)
        self.assertIn("current trip budget: 30 000 рублей", system_prompt)
        self.assertIn("Authoritative corrected date value: July 18 (18 июля).", system_prompt)
        self.assertIn("assistant replies are not a source of truth", system_prompt)

    def test_current_budget_correction_is_authoritative_in_the_same_turn(self):
        provider = Mock()
        provider.complete.return_value = "Казань, 18 июля, 35 000 рублей."
        bridge = main_module.IvanBridge(chat_provider=provider)
        messages = [
            {"role": "user", "content": "Для поездки запомни: город Казань, дата 15 июля, бюджет 30 000 рублей."},
            {"role": "assistant", "content": "План записан."},
            {"role": "user", "content": "Измени только дату поездки на 18 июля. Город и бюджет не меняй."},
            {"role": "assistant", "content": "Казань, 18 июля, 30 000 рублей."},
            {"role": "user", "content": "Измени только бюджет поездки на 35 000 рублей. Город и дату 18 июля не меняй. Назови все три актуальных факта."},
        ]

        result = bridge.chat(messages)

        self.assertTrue(result["ok"])
        prepared = provider.complete.call_args.args[0]
        system_prompt = prepared[0]["content"]
        self.assertIn("город поездки: Казань", system_prompt)
        self.assertIn("бюджет поездки: 35 000 рублей", system_prompt)
        self.assertIn("Актуальное исправленное значение даты: 18 июля (July 18).", system_prompt)
        self.assertIn("бюджет: 35 000 рублей", prepared[-1]["content"])

    def test_latest_user_budget_correction_updates_authoritative_fact_record(self):
        provider = Mock()
        provider.complete.return_value = "Kazan, July 18, 35,000 rubles."
        bridge = main_module.IvanBridge(chat_provider=provider)
        messages = [
            {"role": "user", "content": "Запомни план поездки: город Казань, дата 18 июля, бюджет 30 000 рублей."},
            {"role": "assistant", "content": "План записан."},
            {"role": "user", "content": "Измени только бюджет поездки на 35 000 рублей. Город и дата прежние."},
            {"role": "assistant", "content": "Бюджет изменён на 35 000 рублей."},
            {"role": "user", "content": "Answer in English: what are the city and current budget?"},
        ]

        result = bridge.chat(messages)

        self.assertTrue(result["ok"])
        system_prompt = provider.complete.call_args.args[0][0]["content"]
        self.assertIn("current trip city: Kazan", system_prompt)
        self.assertIn("current trip budget: 35 000 рублей", system_prompt)

    def test_city_fact_extraction_ignores_questions_and_non_city_mentions(self):
        bridge = main_module.IvanBridge(chat_provider=Mock())
        prior_users = [
            "Для нашей поездки запомни три детали: город Казань, дата 15 июля, бюджет 30 000 рублей.",
            "Какой город и на какую дату мы запланировали поездку? Ответь кратко.",
            "Какой бюджет я назвал для этой поездки?",
            "Измени только дату поездки на 18 июля. Город и бюджет не меняй. Назови город и новую дату.",
        ]
        prompt = bridge._system_prompt_for_message(
            "What city and date are we planning?",
            prior_correction=True,
            prior_correction_messages=[
                "Измени только дату поездки на 18 июля. Город и бюджет не меняй. Назови город и новую дату."
            ],
            prior_user_messages=prior_users,
        )

        self.assertIn("current trip city: Kazan", prompt)
        self.assertIn("current trip budget: 30 000 рублей", prompt)
        self.assertNotIn("current trip city: и на", prompt)
        self.assertNotIn("current trip city: и бюджет", prompt)

    def test_city_fact_extraction_does_not_invent_city_from_questions_or_corrections(self):
        bridge = main_module.IvanBridge(chat_provider=Mock())
        prompt = bridge._system_prompt_for_message(
            "What city did we choose?",
            prior_correction=True,
            prior_correction_messages=[
                "Измени только дату поездки на 18 июля. Город и бюджет не меняй."
            ],
            prior_user_messages=[
                "Какой город и на какую дату мы запланировали поездку?",
                "Измени только дату поездки на 18 июля. Город и бюджет не меняй.",
                "Город после изменения даты остался прежним?",
                "Город и дата прежние.",
            ],
        )

        self.assertNotIn("current trip city:", prompt)
        self.assertNotIn("город поездки:", prompt)

    def test_city_fact_extraction_accepts_explicit_delimiter_and_english_declarations(self):
        bridge = main_module.IvanBridge(chat_provider=Mock())
        russian_prompt = bridge._system_prompt_for_message(
            "Измени дату на 20 июля.",
            prior_user_messages=["Запомни: город: казань."],
        )
        english_prompt = bridge._system_prompt_for_message(
            "Change the date to July 20.",
            prior_user_messages=["Remember the trip: city is Kazan."],
        )

        self.assertIn("город поездки: казань", russian_prompt)
        self.assertIn("current trip city: Kazan", english_prompt)

    def test_correction_policy_is_not_added_without_prior_correction(self):
        provider = Mock()
        provider.complete.return_value = "42"
        bridge = main_module.IvanBridge(chat_provider=provider)
        bridge.chat([
            {"role": "user", "content": "What is 17 + 25? Reply with only the number."}
        ])
        prepared = provider.complete.call_args.args[0]
        self.assertTrue(prepared[0]["content"].startswith("Answer in English."))
        self.assertIn("Give a complete, well-reasoned answer", prepared[0]["content"])

    def test_non_update_messages_do_not_receive_chronology_policy(self):
        bridge = main_module.IvanBridge(chat_provider=Mock())
        for message, expected in (
            ("Сколько будет 17 + 25?", "Отвечай по-русски."),
            ("Не меняй бюджет поездки.", "Отвечай по-русски."),
        ):
            with self.subTest(message=message):
                prompt = bridge._system_prompt_for_message(message)
                self.assertTrue(prompt.startswith(expected))
                self.assertIn("Отвечай содержательно и по делу", prompt)
                self.assertNotIn("При конфликте фактов", prompt)

    def test_bridge_reports_unconfigured_speech_without_fake_capabilities(self):
        bridge = main_module.IvanBridge(chat_provider=Mock())
        result = bridge.get_speech_capabilities()
        self.assertTrue(result["ok"])
        self.assertFalse(result["available"])
        self.assertEqual(result["engine"]["languages"], [])
        self.assertEqual(result["engine"]["numeric_controls"], [])
        self.assertFalse(result["engine"]["supports_sample_generation"])

    def test_bridge_exposes_only_capabilities_from_injected_speech_provider(self):
        from app.ivan_ai.speech_capabilities import (
            SpeechEngineCapabilities, SpeechLanguageCapability, SpeechVoiceOption,
        )
        provider = Mock()
        provider.capabilities.return_value = SpeechEngineCapabilities(
            engine_id="test-tts", display_name="Test TTS", available=True,
            languages=(SpeechLanguageCapability("ru", (SpeechVoiceOption("voice-a", "Voice A"),)),),
            supports_sample_generation=True,
        )
        bridge = main_module.IvanBridge(chat_provider=Mock(), speech_provider=provider)
        result = bridge.get_speech_capabilities()
        self.assertTrue(result["ok"])
        self.assertTrue(result["available"])
        self.assertEqual(result["engine"]["languages"][0]["voices"][0]["voice_id"], "voice-a")

    def test_bridge_handles_broken_speech_provider_capabilities_safely(self):
        provider = Mock()
        provider.capabilities.side_effect = RuntimeError("private diagnostic detail")
        bridge = main_module.IvanBridge(chat_provider=Mock(), speech_provider=provider)
        result = bridge.get_speech_capabilities()
        self.assertFalse(result["ok"])
        self.assertIsNone(result["engine"])


    def test_bridge_imports_browser_snapshot_once_and_preserves_backup(self):
        import json
        with tempfile.TemporaryDirectory() as folder:
            store = ChatHistoryStore(Path(folder))
            bridge = main_module.IvanBridge(chat_provider=Mock(), chat_history_store=store)
            state = {"chats": [{"id": "migrated", "title": "История", "messages": [
                {"role": "user", "text": "Старое сообщение 🌍"}
            ]}], "activeId": "migrated", "compact": True}
            source = json.dumps(state, ensure_ascii=False)
            first = bridge.import_chat_state_json(source)
            second = bridge.import_chat_state_json(source)
            self.assertTrue(first["ok"])
            self.assertEqual(first["status"], "imported")
            self.assertTrue(second["ok"])
            self.assertEqual(second["status"], "already_imported")
            self.assertEqual(bridge.load_chat_state()["state"], state)
            backup = Path(first["backup"])
            self.assertTrue(backup.is_file())
            self.assertEqual(backup.read_text(encoding="utf-8"), source)

    def test_bridge_rejects_invalid_or_conflicting_browser_snapshot_without_overwrite(self):
        import json
        with tempfile.TemporaryDirectory() as folder:
            store = ChatHistoryStore(Path(folder))
            bridge = main_module.IvanBridge(chat_provider=Mock(), chat_history_store=store)
            original = {"chats": [{"id": "existing", "title": "Existing", "messages": []}],
                        "activeId": "existing", "compact": False}
            self.assertTrue(bridge.save_chat_state(original)["ok"])
            invalid = bridge.import_chat_state_json("{broken")
            conflict = bridge.import_chat_state_json(json.dumps({
                "chats": [{"id": "other", "title": "Other", "messages": []}],
                "activeId": "other", "compact": False,
            }))
            self.assertFalse(invalid["ok"])
            self.assertFalse(conflict["ok"])
            self.assertEqual(bridge.load_chat_state()["state"], original)

    def test_bridge_initializes_empty_history_once_and_keeps_sqlite_authoritative(self):
        import json
        with tempfile.TemporaryDirectory() as folder:
            store = ChatHistoryStore(Path(folder))
            bridge = main_module.IvanBridge(chat_provider=Mock(), chat_history_store=store)
            original = {"chats": [{"id": "browser", "title": "Browser", "messages": [
                {"role": "user", "text": "Исходное сообщение"}
            ]}], "activeId": "browser", "compact": False}
            source = json.dumps(original, ensure_ascii=False)
            first = bridge.initialize_chat_state_json(source)
            self.assertTrue(first["ok"])
            self.assertEqual(first["status"], "imported")
            self.assertEqual(first["state"], original)
            updated = {"chats": [{"id": "sqlite", "title": "SQLite", "messages": [
                {"role": "assistant", "text": "Новое сообщение"}
            ]}], "activeId": "sqlite", "compact": True}
            self.assertTrue(bridge.save_chat_state(updated)["ok"])
            second = bridge.initialize_chat_state_json(json.dumps(original, ensure_ascii=False))
            self.assertTrue(second["ok"])
            self.assertEqual(second["status"], "existing")
            self.assertEqual(second["state"], updated)
            self.assertEqual(bridge.load_chat_state()["state"], updated)

    def test_bridge_initialization_rejects_malformed_snapshot_without_empty_fallback(self):
        with tempfile.TemporaryDirectory() as folder:
            store = ChatHistoryStore(Path(folder))
            bridge = main_module.IvanBridge(chat_provider=Mock(), chat_history_store=store)
            result = bridge.initialize_chat_state_json("{broken")
            self.assertFalse(result["ok"])
            self.assertEqual(bridge.load_chat_state()["state"], {
                "chats": [], "activeId": None, "compact": False
            })

    def test_bridge_load_save_and_export_chat_history(self):
        with tempfile.TemporaryDirectory() as folder:
            store = ChatHistoryStore(Path(folder))
            bridge = main_module.IvanBridge(chat_provider=Mock(), chat_history_store=store)
            state = {"chats": [{"id": "a", "title": "Тест", "messages": [
                {"role": "user", "text": "Привет 🌍"}
            ]}], "activeId": "a", "compact": False}
            saved = bridge.save_chat_state(state)
            self.assertTrue(saved["ok"])
            loaded = bridge.load_chat_state()
            self.assertTrue(loaded["ok"])
            self.assertEqual(loaded["state"], state)
            exported = bridge.export_chat_backup()
            self.assertTrue(exported["ok"])
            self.assertTrue((store.backup_dir / exported["filename"]).is_file())

    def test_bridge_restore_accepts_only_backup_filename_inside_managed_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            store = ChatHistoryStore(Path(folder))
            bridge = main_module.IvanBridge(chat_provider=Mock(), chat_history_store=store)
            original = {"chats": [{"id": "old", "title": "Old", "messages": []}],
                        "activeId": "old", "compact": False}
            bridge.save_chat_state(original)
            exported = bridge.export_chat_backup()
            self.assertTrue(exported["ok"])
            bridge.save_chat_state({"chats": [], "activeId": None, "compact": False})
            restored = bridge.restore_chat_backup(exported["filename"])
            self.assertTrue(restored["ok"])
            self.assertEqual(bridge.load_chat_state()["state"], original)
            self.assertFalse(bridge.restore_chat_backup("../outside.json")["ok"])
            self.assertFalse(bridge.restore_chat_backup("..\\\\outside.json")["ok"])

    def test_bridge_restore_rejects_symlinked_backup_without_changing_history(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            store = ChatHistoryStore(root / "managed")
            bridge = main_module.IvanBridge(chat_provider=Mock(), chat_history_store=store)
            original = {"chats": [{"id": "safe", "title": "Safe", "messages": []}],
                        "activeId": "safe", "compact": False}
            self.assertTrue(bridge.save_chat_state(original)["ok"])
            exported = bridge.export_chat_backup()
            self.assertTrue(exported["ok"])
            backup = store.backup_dir / exported["filename"]
            outside = root / "outside.json"
            outside.write_text("{}", encoding="utf-8")
            backup.unlink()
            try:
                backup.symlink_to(outside)
            except (OSError, NotImplementedError) as exc:
                self.skipTest(f"Symlink creation is unavailable: {type(exc).__name__}")
            restored = bridge.restore_chat_backup(exported["filename"])
            self.assertFalse(restored["ok"])
            self.assertEqual(bridge.load_chat_state()["state"], original)

    def test_bridge_restore_rejects_symlinked_manifest_without_changing_history(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            store = ChatHistoryStore(root / "managed")
            bridge = main_module.IvanBridge(chat_provider=Mock(), chat_history_store=store)
            original = {"chats": [{"id": "safe", "title": "Safe", "messages": []}],
                        "activeId": "safe", "compact": False}
            self.assertTrue(bridge.save_chat_state(original)["ok"])
            exported = bridge.export_chat_backup()
            self.assertTrue(exported["ok"])
            backup = store.backup_dir / exported["filename"]
            manifest = backup.with_suffix(".json.manifest")
            outside_manifest = root / "outside.json.manifest"
            outside_manifest.write_bytes(manifest.read_bytes())
            manifest.unlink()
            try:
                manifest.symlink_to(outside_manifest)
            except (OSError, NotImplementedError) as exc:
                self.skipTest(f"Symlink creation is unavailable: {type(exc).__name__}")
            restored = bridge.restore_chat_backup(exported["filename"])
            self.assertFalse(restored["ok"])
            self.assertEqual(bridge.load_chat_state()["state"], original)

    def test_bridge_invalid_history_state_returns_error_without_destroying_saved_state(self):
        with tempfile.TemporaryDirectory() as folder:
            store = ChatHistoryStore(Path(folder))
            bridge = main_module.IvanBridge(chat_provider=Mock(), chat_history_store=store)
            original = {"chats": [{"id": "keep", "title": "Keep", "messages": []}],
                        "activeId": "keep", "compact": False}
            self.assertTrue(bridge.save_chat_state(original)["ok"])
            self.assertFalse(bridge.save_chat_state({"chats": "invalid"})["ok"])
            self.assertEqual(bridge.load_chat_state()["state"], original)

    def test_bridge_close_is_idempotent(self):
        provider = Mock()
        bridge = main_module.IvanBridge(chat_provider=provider)
        bridge.close()
        bridge.close()
        provider.close.assert_called_once()

    def test_main_closes_provider_on_window_close_and_finally(self):
        class Event:
            def __init__(self):
                self.callback = None

            def __iadd__(self, callback):
                self.callback = callback
                return self

            def fire(self):
                return self.callback()

        class Window:
            def __init__(self):
                self.events = type("Events", (), {"closing": Event()})()

        with tempfile.TemporaryDirectory() as folder:
            ui_file = Path(folder) / "index.html"
            ui_file.write_text("<html></html>", encoding="utf-8")
            provider = Mock()
            bridge = main_module.IvanBridge(chat_provider=provider)
            window = Window()
            fake_webview = Mock()
            fake_webview.create_window.return_value = window
            fake_webview.start.side_effect = lambda **kwargs: window.events.closing.fire()
            with (
                patch.object(main_module, "UI_FILE", ui_file),
                patch.object(main_module, "IvanBridge", return_value=bridge),
            ):
                main_module.main(webview_module=fake_webview)
            provider.close.assert_called_once()
            self.assertIs(fake_webview.create_window.call_args.kwargs["js_api"], bridge)

    def test_main_closes_provider_if_gui_start_raises(self):
        with tempfile.TemporaryDirectory() as folder:
            ui_file = Path(folder) / "index.html"
            ui_file.write_text("<html></html>", encoding="utf-8")
            provider = Mock()
            bridge = main_module.IvanBridge(chat_provider=provider)
            class Event:
                def __iadd__(self, callback):
                    self.callback = callback
                    return self

            fake_window = Mock()
            fake_window.events.closing = Event()
            fake_webview = Mock()
            fake_webview.create_window.return_value = fake_window
            fake_webview.start.side_effect = RuntimeError("GUI startup failed")
            with (
                patch.object(main_module, "UI_FILE", ui_file),
                patch.object(main_module, "IvanBridge", return_value=bridge),
            ):
                with self.assertRaisesRegex(RuntimeError, "GUI startup failed"):
                    main_module.main(webview_module=fake_webview)
            provider.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
