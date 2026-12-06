import json
import re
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
        self.assertIn("не более чем на 1000 слов", prompt)
        self.assertIn("проценты от 0 до 100", prompt)
        self.assertIn("реально подключённые", prompt)
        self.assertIn("теоретические знания", prompt)
        self.assertNotIn("реши пример", prompt.lower())

    def test_gui_runner_exposes_and_validates_self_assessment(self):
        script = GUI_SCRIPT.read_text(encoding="utf-8")
        self.assertIn('"self-assessment"', script)
        self.assertIn("ivan_self_assessment_9_sections.json", script)
        self.assertIn("ivan-self-assessment.md", script)
        self.assertIn("Self-assessment accepts all nine sections", script)
        self.assertIn("Self-assessment rejects a missing section", script)

    def test_manual_workflow_defaults_to_self_assessment(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("workflow_dispatch:", workflow)
        self.assertIn("default: self-assessment", workflow)
        self.assertIn("- self-assessment", workflow)
        self.assertIn("-Scenario \"\${{ inputs.gui_scenario || 'orthography-training' }}\"", workflow)


if __name__ == "__main__":
    unittest.main()
