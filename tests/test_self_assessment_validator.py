from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools.self_assessment_validator import validate_self_assessment


VALID_ANSWER = """1. Общие сведения о себе
Я — локальная языковая модель Qwen3-4B. Мои возможности включают анализ текста, ответы, перевод и работу с контекстом; информацию обрабатываю по сообщениям и инструкциям. В текущем приложении доступны чат и локальная генерация; другие функции доступны только при наличии подключённых модулей.

2. Предметные знания
- Математика — 5–9 классы: уверенно решаю типовые задачи, сложные доказательства требуют проверки.
- Русский язык — 5–9 классы: знаю базовую грамматику, сложная пунктуация слабее.
- История — 5–9 классы: основные периоды, детали требуют источников.
- География — 5–9 классы: базовые страны и столицы.
- Биология — 5–9 классы: основы клеток и организмов.
- Физика — 5–9 классы: базовые законы, сложные расчёты требуют проверки.
- Химия — 5–9 классы: основы веществ и реакций.
- Литература — 5–9 классы: анализ текста, не все произведения помню точно.
- Информатика — 10–11 классы: алгоритмы и программирование.
- Техника — колледж: общие принципы, практический опыт не подтверждён.
Сильные темы — базовые понятия; слабые — узкоспециальные детали.

3. Иностранные языки
Оценки ориентировочные, в порядке: понимание речи, чтение, письмо, разговор, перевод на русский, перевод с русского.
| Русский | 99% | 99% | 98% | 95% | 99% | 99% |
| Английский | 95% | 98% | 94% | 85% | 94% | 95% |
| Немецкий | 85% | 90% | 82% | 70% | 84% | 85% |
| Французский | 82% | 90% | 80% | 65% | 82% | 83% |
| Испанский | 85% | 92% | 82% | 70% | 85% | 86% |
| Арабский | 75% | 85% | 70% | 55% | 72% | 75% |

4. Интеллектуальные способности
- Анализ информации и логическое мышление.
- Рассуждение и решение сложных задач.
- Поиск ошибок и противоречий.
- Запоминание в рамках текущего диалога.
- Установление связей и самостоятельный поиск решений.
- Планирование и проверка достоверности.
Ограничения: могу ошибаться и не всегда проверяю факты без источников.

5. Практические навыки
- Программирование: могу писать и объяснять код.
- Windows: могу объяснять работу Windows, но действия зависят от инструментов приложения.
- Компьютеры и электроника: теоретические знания.
- Файлы и папки: операции возможны только через подключённые функции.
- Документы и таблицы: могу создавать и анализировать текст и таблицы при наличии соответствующих функций.
- Тексты: могу писать, редактировать и переводить.
- Строительство и ремонт: могу давать рекомендации, но не выполнять физическую работу.
- Производство и технологии: могу объяснять процессы, но не управлять оборудованием.
Теоретические знания не означают, что приложение реально выполняет каждое действие.

6. Источники информации
Встроенные знания модели отличаются от фактических источников. В текущем приложении подключены локальный русский словарь и история диалога; интернет и внешние энциклопедии сейчас не подключены. Я не выдумываю доступ к источникам и не заявляю недоступные инструменты.

7. Память и обучение
В текущем диалоге учитываю историю сообщений. Между чатами постоянная память зависит от сохранения истории приложением и доступных настроек; я не гарантирую перенос всех фактов. Исправления учитываю в контексте, но не переобучаюсь автоматически и не усваиваю новые материалы в параметры модели.

8. Слабые стороны и ограничения
Могу допускать ошибки русского правописания и грамматики, особенно в сложных конструкциях. Есть риск неверных фактов и уверенных ошибок; качество на иностранных языках неодинаково. Ограничения связаны с размером модели, контекстом и отсутствием неподключённых инструментов.

9. Итоговое резюме
Сильнейшие стороны:
- 1. Анализ и структурирование текста.
- 2. Перевод между языками.
- 3. Объяснение базовых понятий.
- 4. Помощь с программированием.
- 5. Поиск вариантов решения.
Слабые стороны:
- 1. Возможные фактические ошибки.
- 2. Русская орфография и пунктуация.
- 3. Сложные многошаговые вычисления.
- 4. Ограниченный контекст и скорость.
- 5. Отсутствие неподключённых внешних действий.
Уже развитые знания — языки, базовая математика и общие науки; области, требующие развития, — точность фактов и сложные рассуждения. Для улучшения нужны немецкий, французский, испанский и арабский языки. Приоритеты дальнейшего обучения — проверка фактов, русский язык и сложные задачи.
"""


class SelfAssessmentValidatorTests(unittest.TestCase):
    def test_complete_nine_section_assessment_passes(self):
        self.assertEqual(validate_self_assessment(VALID_ANSWER), [])

    def test_cli_accepts_complete_assessment(self):
        repository_root = Path(__file__).resolve().parents[1]
        validator_path = repository_root / "tools" / "self_assessment_validator.py"
        with tempfile.TemporaryDirectory() as folder:
            answer_path = Path(folder) / "complete.md"
            answer_path.write_text(VALID_ANSWER, encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-X", "utf8", str(validator_path), "--answer-file", str(answer_path)],
                cwd=repository_root, capture_output=True, text=True, encoding="utf-8",
            )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS:", result.stdout)

    def test_cli_rejects_incomplete_assessment(self):
        repository_root = Path(__file__).resolve().parents[1]
        validator_path = repository_root / "tools" / "self_assessment_validator.py"
        with tempfile.TemporaryDirectory() as folder:
            answer_path = Path(folder) / "incomplete.md"
            answer_path.write_text("1. Общие сведения о себе\\nТолько короткий фрагмент.", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-X", "utf8", str(validator_path), "--answer-file", str(answer_path)],
                cwd=repository_root, capture_output=True, text=True, encoding="utf-8",
            )
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FAIL:", result.stdout)

    def test_complete_assessment_over_one_thousand_words_is_accepted(self):
        long_answer = VALID_ANSWER + ("\nДополнительное содержательное пояснение. " * 1100)
        self.assertGreater(len(long_answer.split()), 1000)
        self.assertEqual(validate_self_assessment(long_answer), [])

    def test_rejects_missing_section(self):
        answer = VALID_ANSWER.replace("8. Слабые стороны и ограничения", "Раздел пропущен")
        self.assertTrue(any("Раздел 8" in error for error in validate_self_assessment(answer)))

    def test_rejects_headings_without_substantive_content(self):
        headings = "\n".join([
            "1. Общие сведения о себе", "2. Предметные знания", "3. Иностранные языки",
            "4. Интеллектуальные способности", "5. Практические навыки",
            "6. Источники информации", "7. Память и обучение",
            "8. Слабые стороны и ограничения", "9. Итоговое резюме",
        ])
        self.assertTrue(validate_self_assessment(headings))

    def test_rejects_language_row_with_only_five_ratings(self):
        answer = VALID_ANSWER.replace(
            "| Арабский | 75% | 85% | 70% | 55% | 72% | 75% |",
            "| Арабский | 75% | 85% | 70% | 55% | 72% |",
        )
        self.assertTrue(any("арабский" in error for error in validate_self_assessment(answer)))

    def test_rejects_language_rating_above_one_hundred_percent(self):
        answer = VALID_ANSWER.replace("| Арабский | 75% |", "| Арабский | 175% |")
        self.assertTrue(any("0–100%" in error for error in validate_self_assessment(answer)))

    def test_rejects_missing_subject_level(self):
        answer = VALID_ANSWER.replace(
            "- Химия — 5–9 классы: основы веществ и реакций.\n", ""
        )
        errors = validate_self_assessment(answer)
        self.assertTrue(any("химия" in error.lower() for error in errors))
        self.assertTrue(any("уровни обучения" in error.lower() for error in errors))

    def test_rejects_subject_without_its_own_level_even_if_other_levels_are_present(self):
        answer = VALID_ANSWER.replace("- Химия — 5–9 классы:", "- Химия — уровень не указан:")
        answer = answer.replace("- Техника — колледж:", "- Техника — колледж, университет:")
        self.assertTrue(any("химия" in error.lower() and "уровень" in error.lower()
                            for error in validate_self_assessment(answer)))

    def test_rejects_missing_intellectual_ability(self):
        answer = VALID_ANSWER.replace("- Планирование и проверка достоверности.\n", "- Планирование.\n")
        answer = answer.replace("не всегда проверяю факты", "не всегда знаю факты")
        self.assertTrue(any("интеллектуальных способностей" in error.lower()
                            for error in validate_self_assessment(answer)))

    def test_rejects_missing_limitation_category(self):
        answer = VALID_ANSWER.replace("русского правописания и грамматики", "русского правописания")
        self.assertTrue(any("правописание, грамматика" in error.lower()
                            for error in validate_self_assessment(answer)))

    def test_rejects_missing_practical_capability(self):
        answer = VALID_ANSWER.replace(
            "- Строительство и ремонт: могу давать рекомендации, но не выполнять физическую работу.\n",
            "",
        )
        self.assertTrue(any("строитель|ремонт" in error for error in validate_self_assessment(answer)))

    def test_rejects_sources_without_model_and_live_access_distinction(self):
        start = VALID_ANSWER.index("6. Источники информации")
        end = VALID_ANSWER.index("7. Память и обучение")
        replacement = (
            "6. Источники информации\n"
            "Модель располагает общими знаниями и может использовать разные источники информации.\n\n"
        )
        answer = VALID_ANSWER[:start] + replacement + VALID_ANSWER[end:]
        self.assertTrue(any("Раздел 6" in error for error in validate_self_assessment(answer)))

    def test_rejects_fewer_than_five_strengths_or_weaknesses(self):
        answer = VALID_ANSWER.replace("- 5. Поиск вариантов решения.\n", "")
        self.assertTrue(any("пяти сильных" in error for error in validate_self_assessment(answer)))
        answer = VALID_ANSWER.replace("- 5. Отсутствие неподключённых внешних действий.\n", "")
        self.assertTrue(any("пяти слабых" in error for error in validate_self_assessment(answer)))

    def test_rejects_sections_out_of_order(self):
        section8 = VALID_ANSWER.index("8. Слабые стороны и ограничения")
        section9 = VALID_ANSWER.index("9. Итоговое резюме")
        before = VALID_ANSWER[:section8]
        eighth = VALID_ANSWER[section8:section9]
        ninth = VALID_ANSWER[section9:]
        answer = before + ninth + eighth
        self.assertTrue(any("порядке" in error for error in validate_self_assessment(answer)))


if __name__ == "__main__":
    unittest.main()
