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

    def test_completes_explicit_missing_vowels_from_unique_mask_matches(self):
        with tempfile.TemporaryDirectory() as directory:
            checker = self.make_checker(Path(directory))
            answer, fixes = checker.complete_masked_words(
                "вда, трва, гра.",
                "Вставь пропущенные гласные: в_да, тр_ва, г_ра.",
            )
            self.assertEqual(answer, "вода, трава, гора.")
            self.assertEqual(
                fixes,
                (("в_да", "вода"), ("тр_ва", "трава"), ("г_ра", "гора")),
            )
            review = checker.review(answer)
            self.assertFalse(review.unresolved)

    def test_completes_masked_words_and_removes_unrequested_suffixes(self):
        with tempfile.TemporaryDirectory() as directory:
            checker = self.make_checker(Path(directory))
            answer, fixes = checker.complete_masked_words(
                "Сбака, трава, морозы.",
                "Вставь пропущенные буквы: с_бака, тр_ва, м_роз.",
            )
            self.assertEqual(answer, "Собака, трава, мороз.")
            self.assertEqual(
                fixes,
                (("с_бака", "собака"), ("тр_ва", "трава"), ("м_роз", "мороз")),
            )
            review = checker.review(answer)
            self.assertFalse(review.unresolved)


    def test_does_not_rewrite_a_longer_unrelated_word_for_a_mask(self):
        with tempfile.TemporaryDirectory() as directory:
            checker = self.make_checker(Path(directory))
            answer, fixes = checker.complete_masked_words(
                "Собака, трава, морозильник.",
                "Вставь пропущенные буквы: с_бака, тр_ва, м_роз.",
            )
            self.assertEqual(answer, "Собака, трава, морозильник.")
            self.assertEqual(fixes, (("с_бака", "собака"), ("тр_ва", "трава")))

    def test_does_not_guess_when_a_mask_has_multiple_dictionary_matches(self):
        class AmbiguousDictionary(Dictionary):
            def suggest(self, word):
                if word == "лк":
                    return ["лак", "лук"]
                return super().suggest(word)

            def lookup(self, word):
                return word in {"лак", "лук"} or super().lookup(word)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "ru_RU.aff").write_text("SET UTF-8\\n", encoding="utf-8")
            (root / "ru_RU.dic").write_text("1\\nслово\\n", encoding="utf-8")
            checker = RussianOrthographyChecker(root, lambda *_: AmbiguousDictionary())
            answer, fixes = checker.complete_masked_words("лк", "Вставь букву: л_к.")
            self.assertEqual(answer, "лк")
            self.assertEqual(fixes, ())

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
            "орфографический словарь",
            provider.complete.call_args.args[0][0]["content"],
        )

    def test_repair_prompt_includes_dictionary_candidates_and_original_context(self):
        from unittest.mock import Mock
        from app.ivan_ai import main as main_module
        from app.ivan_ai.russian_orthography import OrthographyReview

        checker = Mock()
        checker.review.side_effect = [
            OrthographyReview(
                "вода, трава, гра.",
                ("гра",),
                (),
                (("гра", ("гора", "игра")),),
            ),
            OrthographyReview("вода, трава, гора.", (), (), ()),
        ]
        provider = Mock()
        provider.complete.side_effect = [
            "вда, трва, гра.",
            "вода, трава, гора.",
        ]
        bridge = main_module.IvanBridge(
            chat_provider=provider, orthography_checker=checker
        )
        result = bridge.chat([{
            "role": "user",
            "content": "Вставь пропущенные гласные: в_да, тр_ва, г_ра.",
        }])

        self.assertTrue(result["ok"])
        self.assertEqual(result["answer"], "вода, трава, гора.")
        repair_prompt = provider.complete.call_args_list[1].args[0][-1]["content"]
        self.assertIn("гра → гора, игра", repair_prompt)
        self.assertIn("исходное задание", repair_prompt)
        self.assertIn("не выбирай наугад", repair_prompt)

    def test_bridge_completes_masked_words_before_model_repair(self):
        from unittest.mock import Mock
        from app.ivan_ai import main as main_module

        from app.ivan_ai.russian_orthography import OrthographyReview

        class Checker:
            def complete_masked_words(self, answer, prompt):
                return (
                    "вода, трава, гора.",
                    (("в_да", "вода"), ("тр_ва", "трава"), ("г_ра", "гора")),
                )

            def review(self, text):
                return OrthographyReview(text, (), (), ())

        checker = Checker()
        checker.complete_masked_words = Mock(wraps=checker.complete_masked_words)
        checker.review = Mock(wraps=checker.review)
        provider = Mock()
        provider.complete.return_value = "вда, трва, гра."
        bridge = main_module.IvanBridge(
            chat_provider=provider, orthography_checker=checker
        )
        result = bridge.chat([{
            "role": "user",
            "content": "Вставь пропущенные гласные: в_да, тр_ва, г_ра.",
        }])
        self.assertTrue(result["ok"])
        self.assertEqual(result["answer"], "вода, трава, гора.")
        checker.complete_masked_words.assert_called_once_with(
            "вда, трва, гра.",
            "Вставь пропущенные гласные: в_да, тр_ва, г_ра.",
        )
        checker.review.assert_called_once_with("вода, трава, гора.")
        provider.complete.assert_called_once()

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



    def test_production_policy_contains_all_user_mandated_rules(self):
        from app.ivan_ai.russian_orthography import RUSSIAN_PROOFREADING_POLICY

        required_phrases = (
            "каждого русскоязычного ответа",
            "не пропускай, не переставляй",
            "«стол» в «стл» или «ст»",
            "грамматику и синтаксис",
            "пунктуацию",
            "«семя/семья»",
            "орфографический словарь",
            "не смешивай кириллицу и латиницу",
            "Сохраняй исходный смысл",
            "проверь весь текст повторно",
        )
        for phrase in required_phrases:
            with self.subTest(phrase=phrase):
                self.assertIn(phrase.casefold(), RUSSIAN_PROOFREADING_POLICY.casefold())

if __name__ == "__main__":
    unittest.main()
