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
            "семя", "семья", "использует", "и", "светит",
        }

    def suggest(self, word):
        return {
            "вда": ["вода"],
            "трва": ["трава"],
            "сонце": ["солнце"],
            "серце": ["сердце"],
            "лесница": ["лестница"],
            "гра": ["гора", "игра"],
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
            result = self.make_checker(Path(directory)).review("Серёга использует Qwen3.")
            self.assertEqual(result.corrected_text, "Серёга использует Qwen3.")
            self.assertFalse(result.unresolved)

    def test_does_not_guess_ambiguous_lowercase_word(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.make_checker(Path(directory)).review("гра")
            self.assertEqual(result.unresolved, ("гра",))

    def test_preserves_proper_names_and_latin_product_names(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.make_checker(Path(directory)).review(
                "Серёга использует Qwen3 и IvanAI"
            )
            self.assertEqual(
                result.corrected_text, "Серёга использует Qwen3 и IvanAI"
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


class BridgeOrthographyWiringTests(unittest.TestCase):
    def test_short_cyrillic_replies_still_activate_russian_policy(self):
        from app.ivan_ai import main as main_module

        self.assertEqual(
            main_module._language_instruction_for_message("Да"),
            "Отвечай по-русски.",
        )
        self.assertEqual(
            main_module._language_instruction_for_message("Нет"),
            "Отвечай по-русски.",
        )

    def test_russian_response_is_checked_and_corrected_before_return(self):
        from unittest.mock import Mock
        from app.ivan_ai import main as main_module
        from app.ivan_ai.russian_orthography import OrthographyReview

        checker = Mock()
        checker.review.return_value = OrthographyReview(
            "Исправленный ответ.", (), (("ошбка", "ошибка"),)
        )
        provider = Mock()
        provider.complete.return_value = "Ответ с ошбкой."
        bridge = main_module.IvanBridge(
            chat_provider=provider, orthography_checker=checker
        )
        result = bridge.chat([{"role": "user", "content": "Проверь русский текст."}])
        self.assertTrue(result["ok"])
        self.assertEqual(result["answer"], "Исправленный ответ.")
        checker.review.assert_called_once_with("Ответ с ошбкой.")
        self.assertIn(
            "орфографическому словарю",
            provider.complete.call_args.args[0][0]["content"],
        )

    def test_unresolved_dictionary_words_block_delivery_after_one_repair(self):
        from unittest.mock import Mock
        from app.ivan_ai import main as main_module
        from app.ivan_ai.russian_orthography import OrthographyReview

        checker = Mock()
        checker.review.return_value = OrthographyReview(
            "текст с непонятнымсловом", ("непонятнымсловом",), ()
        )
        provider = Mock()
        provider.complete.side_effect = [
            "текст с непонятнымсловом",
            "текст с непонятнымсловом",
        ]
        bridge = main_module.IvanBridge(
            chat_provider=provider, orthography_checker=checker
        )
        result = bridge.chat([{"role": "user", "content": "Ответь по-русски."}])
        self.assertFalse(result["ok"])
        self.assertIn("не подтверждённые словарём", result["error"])
        self.assertEqual(provider.complete.call_count, 2)


if __name__ == "__main__":
    unittest.main()
