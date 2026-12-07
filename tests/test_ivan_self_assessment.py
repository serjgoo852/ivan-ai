import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "ivan_self_assessment_9_sections.json"
GUI_SCRIPT = ROOT / "tools" / "real_model_gui_recording.ps1"
WORKFLOW = ROOT / ".github" / "workflows" / "local-model-smoke-test.yml"


class IvanSelfAssessmentContractTests(unittest.TestCase):
    def test_fixture_contains_one_complete_interview_prompt(self):
        items = json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["Name"], "Самооценка Ивана: девять разделов")
        prompt = items[0]["Prompt"]
        for heading in (
            "1. Общие сведения о себе",
            "2. Предметные знания",
            "3. Иностранные языки",
            "4. Интеллектуальные способности",
            "5. Практические навыки",
            "6. Источники информации",
            "7. Память и обучение",
            "8. Слабые стороны и ограничения",
            "9. Итоговое резюме",
        ):
            self.assertIn(heading, prompt)
        self.assertIn("каждый явно перечисленный подпункт", prompt)
        self.assertIn("без пропусков", prompt)
        self.assertIn("это не ограничение на весь раздел или ответ", prompt)
        self.assertIn("Общего ограничения по количеству слов или символов нет", prompt)
        self.assertNotIn("не более чем на 1000 слов", prompt)
        self.assertIn("шесть отдельных оценок от 0 до 100", prompt)
        self.assertIn("символ %", prompt)
        self.assertIn("отдельные строки как минимум для русского и английского", prompt)
        self.assertIn("Текущая тестовая среда", prompt)
        self.assertIn("Не сокращай содержание ради краткости", prompt)
        self.assertNotIn("кратко и конкретно", prompt)
        self.assertIn("реально подключённые", prompt)
        self.assertIn("Плагины не подключены в этой сборке", prompt)
        self.assertIn("системные команды сейчас не выполняются", prompt)
        self.assertIn("Загрузка файлов не подключена", prompt)
        self.assertIn("теоретические знания", prompt)
        self.assertNotIn("реши пример", prompt.lower())

    def test_gui_runner_exposes_and_validates_self_assessment(self):
        script = GUI_SCRIPT.read_text(encoding="utf-8")
        self.assertIn('"self-assessment"', script)
        self.assertIn("ivan_self_assessment_9_sections.json", script)
        self.assertIn("ivan-self-assessment.md", script)
        self.assertIn("Self-assessment accepts all nine sections", script)
        self.assertIn("Self-assessment rejects a missing section", script)
        self.assertIn("$hasForbiddenLengthCap", script)

    def test_manual_workflow_launches_self_assessment_without_extra_choices(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("workflow_dispatch:", workflow)
        self.assertNotIn("inputs:", workflow)
        self.assertIn('-Scenario "self-assessment"', workflow)


if __name__ == "__main__":
    unittest.main()
