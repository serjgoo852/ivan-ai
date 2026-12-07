import tempfile
import unittest
from pathlib import Path

from app.ivan_ai.russian_orthography import (
    RussianOrthographyChecker,
    RussianOrthographyError,
)


class Dictionary:
    def lookup(self, word):
        return word in {
            "вода", "трава", "солнце", "сердце", "лестница",
            "семя", "семья", "гора", "игра", "собака", "мороз",
            "использует", "и", "светит", "стол", "столе", "лежит", "книга",
        }

    def suggest(self, word):
        return {
            "вда": ["вода"],
            "трва": ["трава"],
            "сонце": ["солнце"],
            "серце": ["сердце"],
            "лесница": ["лестница"],
            "гра": ["гора", "игра"],
            "стл": ["стол"],
        }.get(word, [])


class RussianOrthographyTests(unittest.TestCase):
    def make_checker(self, root):
        (root / "ru_RU.aff").write_text("SET UTF-8\n", encoding="utf-8")
        (root / "ru_RU.dic").write_text("1\nслово\n", encoding="utf-8")
        return RussianOrthographyChecker(root, lambda *_: Dictionary())

    def test_repairs_unique_single_edit_typos_and_keeps_valid_words(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.make_checker(Path(directory)).review(
                "вда, трва, сонце, серце, лесница; семя, семья"
            )
            self.assertEqual(
                result.corrected_text,
                "вода, трава, солнце, сердце, лестница; семя, семья",
            )
            self.assertFalse(result.unresolved)

    def test_repairs_capitalized_sentence_initial_typo(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.make_checker(Path(directory)).review("Сонце светит.")
            self.assertEqual(result.corrected_text, "Солнце светит.")
            self.assertFalse(result.unresolved)

    def test_accepts_capitalized_sentence_initial_dictionary_word(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.make_checker(Path(directory)).review("Солнце светит.")
            self.assertEqual(result.corrected_text, "Солнце светит.")
            self.assertFalse(result.unresolved)

    def test_preserves_unknown_capitalized_name_at_sentence_start(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.make_checker(Path(directory)).review("Серёга использует Gemma 3.")
            self.assertEqual(result.corrected_text, "Серёга использует Gemma 3.")
            self.assertFalse(result.unresolved)

    def test_does_not_guess_ambiguous_lowercase_word(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.make_checker(Path(directory)).review("гра")
            self.assertEqual(result.unresolved, ("гра",))

    def test_exposes_ambiguous_dictionary_candidates_without_guessing(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.make_checker(Path(directory)).review("гра")
            self.assertEqual(result.corrected_text, "гра")
            self.assertEqual(result.unresolved, ("гра",))
            self.assertEqual(result.suggestions, (("гра", ("гора", "игра")),))

    def test_preserves_proper_names_and_latin_product_names(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.make_checker(Path(directory)).review(
                "Серёга использует Gemma 3 и IvanAI"
            )
            self.assertEqual(
                result.corrected_text, "Серёга использует Gemma 3 и IvanAI"
            )
            self.assertFalse(result.unresolved)

    def test_spylls_factory_receives_dictionary_stem(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "ru_RU.aff").write_text("SET UTF-8\\n", encoding="utf-8")
            (root / "ru_RU.dic").write_text("1\\nслово\\n", encoding="utf-8")
            calls = []

            def factory(*args):
                calls.append(args)
                return Dictionary()

            checker = RussianOrthographyChecker(root, factory)
            checker.review("вода")
            self.assertEqual(calls, [(str(root / "ru_RU"),)])

    def test_missing_dictionary_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(RussianOrthographyError):
                RussianOrthographyChecker(directory).review("Проверка")


    def test_correct_complete_word_is_preserved_and_truncated_word_is_flagged_or_repaired(self):
        with tempfile.TemporaryDirectory() as directory:
            checker = self.make_checker(Path(directory))
            intact = checker.review("На столе лежит книга.")
            self.assertEqual(intact.corrected_text, "На столе лежит книга.")
            self.assertFalse(intact.unresolved)

            truncated = checker.review("На стл лежит книга.")
            self.assertEqual(truncated.corrected_text, "На стол лежит книга.")
            self.assertFalse(truncated.unresolved)

            severely_truncated = checker.review("На ст лежит книга.")
            self.assertEqual(severely_truncated.unresolved, ("ст",))

class BridgeOrthographyWiringTests(unittest.TestCase):
    def test_short_cyrillic_replies_still_activate_russian_language_detection(self):
        from app.ivan_ai import main as main_module

        self.assertEqual(main_module._language_instruction_for_message("Да"), "Отвечай по-русски.")
        self.assertEqual(main_module._language_instruction_for_message("Нет"), "Отвечай по-русски.")

    def test_dictionary_review_is_diagnostic_and_does_not_rewrite_model_output(self):
        from unittest.mock import Mock
        from app.ivan_ai import main as main_module
        from app.ivan_ai.russian_orthography import OrthographyReview

        checker = Mock()
        checker.review.return_value = OrthographyReview(
            "Исправленный словарём текст.", ("неизвестноеслово",), (("ошбка", "ошибка"),)
        )
        provider = Mock()
        provider.complete.return_value = "Ответ модели с ошбкой и неизвестноеслово."
        bridge = main_module.IvanBridge(
            chat_provider=provider, orthography_checker=checker
        )

        result = bridge.chat([{"role": "user", "content": "Проверь русский текст."}])

        self.assertTrue(result["ok"])
        self.assertEqual(result["answer"], "Ответ модели с ошбкой и неизвестноеслово.")
        checker.review.assert_called_once_with(provider.complete.return_value)
        provider.complete.assert_called_once()
        sent_messages = provider.complete.call_args.args[0]
        self.assertFalse(any(
            "орфографический словарь" in str(message.get("content", "")).casefold()
            for message in sent_messages if isinstance(message, dict)
        ))

    def test_missing_dictionary_does_not_block_or_retry_model_completion(self):
        from unittest.mock import Mock
        from app.ivan_ai import main as main_module
        from app.ivan_ai.russian_orthography import RussianOrthographyError

        checker = Mock()
        checker.review.side_effect = RussianOrthographyError("dictionary unavailable")
        provider = Mock()
        provider.complete.return_value = "Свободный ответ модели."
        bridge = main_module.IvanBridge(
            chat_provider=provider, orthography_checker=checker
        )

        result = bridge.chat([{"role": "user", "content": "Ответь по-русски."}])

        self.assertTrue(result["ok"])
        self.assertEqual(result["answer"], "Свободный ответ модели.")
        provider.complete.assert_called_once()
        checker.review.assert_called_once_with("Свободный ответ модели.")

    def test_masked_word_response_is_returned_exactly_as_generated(self):
        from unittest.mock import Mock
        from app.ivan_ai import main as main_module
        from app.ivan_ai.russian_orthography import OrthographyReview

        checker = Mock()
        checker.review.return_value = OrthographyReview(
            "Собака, трава, мороз.", ("Сбака", "морозы"), ()
        )
        provider = Mock()
        provider.complete.return_value = "Сбака, трава, морозы."
        bridge = main_module.IvanBridge(
            chat_provider=provider, orthography_checker=checker
        )

        result = bridge.chat([{
            "role": "user",
            "content": "Вставь пропущенные буквы: с_бака, тр_ва, м_роз.",
        }])

        self.assertTrue(result["ok"])
        self.assertEqual(result["answer"], "Сбака, трава, морозы.")
        checker.review.assert_called_once_with("Сбака, трава, морозы.")
        provider.complete.assert_called_once()


if __name__ == "__main__":
    unittest.main()
