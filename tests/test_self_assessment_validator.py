import unittest
from pathlib import Path

from tools.self_assessment_validator import validate_self_assessment


VALID_ANSWER = (Path(__file__).resolve().parent / "fixtures" / "self_assessment_validator_valid.md").read_text(encoding="utf-8")


class SelfAssessmentValidatorTests(unittest.TestCase):
    def test_complete_eight_section_answer_passes(self):
        self.assertEqual(validate_self_assessment(VALID_ANSWER), [])

    def test_removed_summary_section_is_rejected(self):
        answer = VALID_ANSWER + "\\n9. Итоговое резюме\\nНе требуется."
        self.assertTrue(any("итоговое резюме не входит" in e.lower() for e in validate_self_assessment(answer)))

    def test_long_complete_answer_is_not_rejected_by_total_length(self):
        long_answer = VALID_ANSWER + ("Дополнительное пояснение без изменения структуры. " * 1100)
        self.assertEqual(validate_self_assessment(long_answer), [])

    def test_missing_section_fails(self):
        answer = VALID_ANSWER.replace("7. Память и обучение", "7. Раздел пропущен")
        self.assertTrue(any("обязательные разделы" in e for e in validate_self_assessment(answer)))

    def test_duplicate_section_fails(self):
        answer = VALID_ANSWER.replace("2. Предметные знания", "1. Общие сведения о себе\nПовторный заголовок.\n2. Предметные знания")
        self.assertTrue(any("Повторяются разделы" in e for e in validate_self_assessment(answer)))

    def test_missing_subject_level_fails(self):
        answer = VALID_ANSWER.replace("химия — начальная школа", "химия — знания есть")
        self.assertTrue(any("химия" in e and "уровень" in e for e in validate_self_assessment(answer)))

    def test_incomplete_language_rating_row_fails(self):
        answer = VALID_ANSWER.replace("| Английский | 80% | 85% | 75% | 60% | 90% | 85% |", "| Английский | 80% | 85% | 75% | 60% | 90% |")
        self.assertTrue(any("меньше шести" in e for e in validate_self_assessment(answer)))

    def test_every_listed_language_row_must_have_six_ratings(self):
        answer = VALID_ANSWER.replace("4. Интеллектуальные способности", "| Французский | 90% | 90% | 90% | 90% | 90% |\n4. Интеллектуальные способности")
        self.assertTrue(any("меньше шести" in e for e in validate_self_assessment(answer)))


    def test_missing_strong_and_weak_subject_topics_fails(self):
        answer = VALID_ANSWER.replace("Сильные темы — алгебра и грамматика; слабые темы — геометрия и пунктуация.", "Темы — алгебра и геометрия.")
        self.assertTrue(any("сильные и слабые темы" in e for e in validate_self_assessment(answer)))

    def test_missing_language_proficiency_label_fails(self):
        answer = VALID_ANSWER.replace("| Английский | 80% | 85% | 75% | 60% | 90% | 85% | Частичное |", "| Английский | 80% | 85% | 75% | 60% | 90% | 85% |")
        self.assertTrue(any("степень владения" in e for e in validate_self_assessment(answer)))


    def test_prompt_memory_synonym_is_accepted(self):
        answer = VALID_ANSWER.replace("память в разговоре", "запоминание в разговоре")
        self.assertFalse(any("Раздел 4" in error for error in validate_self_assessment(answer)))

    def test_unconnected_source_must_not_be_claimed_as_available(self):
        answer = VALID_ANSWER.replace("интернет не подключён", "Интернет: доступен")
        self.assertTrue(any("не подключён в текущей локальной сборке" in error for error in validate_self_assessment(answer)))

    def test_missing_requested_source_category_fails(self):
        answer = VALID_ANSWER.replace("энциклопедии не подключены", "справочные материалы не подключены")
        self.assertTrue(any("Раздел 6" in e for e in validate_self_assessment(answer)))

    def test_fewer_than_five_strengths_fails(self):
        answer = VALID_ANSWER.replace("анализ, объяснение, перевод, структурирование, решение задач", "анализ, объяснение, перевод")
        self.assertTrue(any("пяти сильных" in e for e in validate_self_assessment(answer)))

    def test_fewer_than_five_weaknesses_fails(self):
        answer = VALID_ANSWER.replace("фактические ошибки, сложные вычисления, орфография, актуальность, отсутствие самостоятельного обучения", "фактические ошибки, сложные вычисления, орфография")
        self.assertTrue(any("пяти слабых" in e for e in validate_self_assessment(answer)))


if __name__ == "__main__":
    unittest.main()
