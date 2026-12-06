import unittest

from tools.self_assessment_validator import validate_self_assessment


VALID_ANSWER = """1. Общие сведения о себе
Модель Qwen3-4B; возможности: анализ и перевод; информацию обрабатываю по контексту; функции приложения — чат и локальная модель.
2. Предметные знания
Математика — 5–9 классы; русский язык — 10–11 классы; история — колледж; география — 5–9 классы; биология — 5–9 классы; физика — 5–9 классы; химия — начальная школа; литература — 10–11 классы; информатика — колледж; техника — 5–9 классы; другие области — университет. Сильные темы — алгебра и грамматика; слабые темы — геометрия и пунктуация.
3. Иностранные языки
| Язык | Понимание речи | Чтение | Письмо | Разговор | Перевод на русский | Перевод с русского | Степень владения |
| Русский | 100% | 100% | 100% | 95% | 100% | 100% | Свободное |
| Английский | 80% | 85% | 75% | 60% | 90% | 85% | Частичное |
4. Интеллектуальные способности
Анализ информации, логическое мышление, рассуждение, решение сложных задач, поиск ошибок, память в разговоре, установление связей, самостоятельные решения, планирование, проверка достоверности; ограничение — возможны ошибки.
5. Практические навыки
Программирование, Windows, компьютеры и электроника, файлы и папки, документы и таблицы, тексты, строительство и ремонт, производство и технологии, другие практические задачи; теоретические знания не равны реальным действиям, доступ зависит от функций.
6. Источники информации
Встроенные знания модели; интернет не подключён, словари и энциклопедии не подключены, учебники и базы знаний отдельно не доступны; пользовательские файлы доступны только при передаче, внешние программы и инструменты — только реально подключённые.
7. Память и обучение
Память текущего диалога, сохранение между диалогами зависит от приложения; учитываю предыдущие разговоры и исправления; обучение материалами и способы обучения ограничены; переобучение недоступно.
8. Слабые стороны и ограничения
Слабые области и ошибки фактов; возможны проблемы правописания, орфографии и грамматики; некоторые языки труднее и сложнее; риск уверенных неверных ответов; часть задач недоступна, есть технические ограничения.
9. Итоговое резюме
Сильные стороны: анализ, объяснение, перевод, структурирование, решение задач.
Слабые стороны: фактические ошибки, сложные вычисления, орфография, актуальность, отсутствие самостоятельного обучения.
Уже развитые знания — языки и базовые науки; направления развития — точность и программирование; языки для улучшения — английский и немецкий; приоритеты — проверка фактов и качество русского языка.
"""


class SelfAssessmentValidatorTests(unittest.TestCase):
    def test_complete_nine_section_answer_passes(self):
        self.assertEqual(validate_self_assessment(VALID_ANSWER), [])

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
