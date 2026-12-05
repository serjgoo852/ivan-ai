import tempfile
import unittest
from pathlib import Path
from app.ivan_ai.russian_orthography import RussianOrthographyChecker, RussianOrthographyError

class Dictionary:
    def lookup(self, word):
        return word in {"вода","трава","солнце","сердце","лестница","семя","семья"}
    def suggest(self, word):
        return {"вда":["вода"],"трва":["трава"],"сонце":["солнце"],"серце":["сердце"],"лесница":["лестница"],"гра":["гора","игра"]}.get(word,[])

class RussianOrthographyTests(unittest.TestCase):
    def make_checker(self, root):
        (root/"ru_RU.aff").write_text("SET UTF-8\n",encoding="utf-8")
        (root/"ru_RU.dic").write_text("1\nслово\n",encoding="utf-8")
        return RussianOrthographyChecker(root,lambda *_:Dictionary())
    def test_repairs_unique_single_edit_typos_and_keeps_valid_words(self):
        with tempfile.TemporaryDirectory() as d:
            result=self.make_checker(Path(d)).review("вда, трва, сонце, серце, лесница; семя, семья")
            self.assertEqual(result.corrected_text,"вода, трава, солнце, сердце, лестница; семя, семья")
            self.assertFalse(result.unresolved)
    def test_does_not_guess_ambiguous_word(self):
        with tempfile.TemporaryDirectory() as d:
            result=self.make_checker(Path(d)).review("гра")
            self.assertEqual(result.unresolved,("гра",))
    def test_preserves_proper_names_and_latin_product_names(self):
        with tempfile.TemporaryDirectory() as d:
            result=self.make_checker(Path(d)).review("Серёга использует Qwen3 и IvanAI")
            self.assertEqual(result.corrected_text,"Серёга использует Qwen3 и IvanAI")
            self.assertFalse(result.unresolved)
    def test_missing_dictionary_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(RussianOrthographyError):
                RussianOrthographyChecker(d).review("Проверка")
