from __future__ import annotations

import json
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "school_exam_30.json"
RECORDER = ROOT / "tools" / "real_model_gui_recording.ps1"
WORKFLOW = ROOT / ".github" / "workflows" / "local-model-smoke-test.yml"


class SchoolExamContractTests(unittest.TestCase):
    def test_fixture_has_exactly_thirty_questions_in_the_requested_grade_order(self):
        questions = json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.assertEqual(len(questions), 30)
        self.assertEqual(list(dict.fromkeys(item["Grade"] for item in questions)), [3, 5, 7, 9, 11])
        self.assertEqual(len({item["Name"] for item in questions}), 30)
        for grade in (3, 5, 7, 9, 11):
            grade_items = [item for item in questions if item["Grade"] == grade]
            self.assertEqual(len(grade_items), 6)
            for subject in ("Русский язык", "Математика", "История"):
                self.assertEqual(sum(item["Subject"] == subject for item in grade_items), 2)
        for item in questions:
            self.assertTrue(item["Prompt"].strip())
            self.assertTrue(item["Expected"].strip())
            self.assertRegex(item["Prompt"], r"[А-Яа-яЁё]")
            re.compile(item["Expected"])

    def test_recorder_is_restricted_to_the_single_school_exam_scenario(self):
        script = RECORDER.read_text(encoding="utf-8")
        self.assertIn('[ValidateSet("school-exam")][string]$Scenario = "school-exam"', script)
        self.assertIn('tests/fixtures/school_exam_30.json', script)
        self.assertIn("$prompts.Count -ne 30", script)
        self.assertIn('$expectedGrades = @(3, 5, 7, 9, 11)', script)
        self.assertIn('foreach ($subject in @("Русский язык", "Математика", "История"))', script)
        self.assertIn("AddMinutes(8)", script)
        self.assertNotIn("grade3_exam_31.json", script)
        self.assertNotIn("self-assessment", script)
        self.assertNotIn("orthography-training", script)
        self.assertNotIn("technical-smoke", script)
        self.assertNotIn("validatorCases", script)
        self.assertNotIn('"-t", "5400"', script)

    def test_only_one_manual_workflow_runs_the_real_gui_and_uploads_one_mp4(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertEqual(top_level_trigger_keys(workflow), {"workflow_dispatch"})
        self.assertIn("name: Иван AI — школьный тест (30 вопросов, видеозапись)", workflow)
        self.assertIn("runs-on: windows-2022", workflow)
        self.assertIn("timeout-minutes: 360", workflow)
        self.assertIn('llama-server', workflow)
        self.assertIn("google_gemma-3-4b-it-Q4_K_M.gguf", workflow)
        self.assertIn('-Scenario "school-exam"', workflow)
        self.assertIn("ivan-ai-real-gemma3-4b-gui.mp4", workflow)
        self.assertEqual(workflow.count("uses: actions/upload-artifact@v4"), 1)
        self.assertNotIn("unittest", workflow)
        self.assertNotIn("compileall", workflow)
        self.assertNotIn("local_provider_smoke.py", workflow)
        self.assertNotIn("self-assessment", workflow)
        self.assertNotIn("technical-smoke", workflow)

    def test_video_capture_has_no_fixed_duration_cutoff(self):
        script = RECORDER.read_text(encoding="utf-8")
        recorder_line = next(line for line in script.splitlines() if "$recorderArgs =" in line)
        self.assertIn('"gdigrab"', recorder_line)
        self.assertIn('"libx264"', recorder_line)
        self.assertNotIn('"-t"', recorder_line)


def top_level_trigger_keys(source: str) -> set[str]:
    lines = source.splitlines()
    start = next(index for index, line in enumerate(lines) if line == "on:")
    keys = set()
    for line in lines[start + 1:]:
        if line and not line.startswith(" ") and not line.startswith("#"):
            break
        match = re.match(r"^  ([A-Za-z0-9_-]+):", line)
        if match:
            keys.add(match.group(1))
    return keys


if __name__ == "__main__":
    unittest.main()
