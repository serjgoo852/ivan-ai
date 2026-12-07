import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "ivan_self_assessment_8_sections.json"
GUI_SCRIPT = ROOT / "tools" / "real_model_gui_recording.ps1"
VALIDATOR = ROOT / "tools" / "self_assessment_validator.py"
VALIDATOR_RUNNER = ROOT / "tools" / "SelfAssessmentValidatorRunner.psm1"
VALIDATOR_TESTS = ROOT / "tests" / "test_self_assessment_validator.py"
WORKFLOW = ROOT / ".github" / "workflows" / "local-model-smoke-test.yml"


class IvanSelfAssessmentContractTests(unittest.TestCase):
    def test_fixture_contains_one_complete_interview_prompt(self):
        items = json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["Name"], "Самооценка Ивана: восемь разделов")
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
        ):
            self.assertIn(heading, prompt)
        self.assertNotIn("9. Итоговое резюме", prompt)
        self.assertIn("каждый явно перечисленный подпункт", prompt)
        self.assertIn("без пропусков", prompt)
        self.assertIn("это не ограничение на весь раздел или ответ", prompt)
        self.assertIn("Общего ограничения по количеству слов или символов нет", prompt)
        self.assertIn("Ответь на все восемь разделов", prompt)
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

    def test_gui_runner_delegates_to_the_python_completeness_validator(self):
        script = GUI_SCRIPT.read_text(encoding="utf-8")
        self.assertIn('"self-assessment"', script)
        self.assertIn("ivan_self_assessment_8_sections.json", script)
        self.assertIn("ivan-self-assessment.md", script)
        self.assertIn("tools/self_assessment_validator.py", script)
        self.assertIn('$prompts[0].Prompt -match "9\\. Итоговое резюме"', script)
        self.assertNotIn('$prompts[0].Prompt -notmatch "9\\. Итоговое резюме"', script)
        self.assertIn("tools/SelfAssessmentValidatorRunner.psm1", script)
        self.assertIn("Invoke-IvanSelfAssessmentValidator", script)
        self.assertIn("if ([int]$validatorResult.ExitCode -ne 0) { return $false }", script)
        self.assertIn("Self-assessment validator process exit code:", script)
        self.assertIn('Get-Command python.exe -CommandType Application', script)
        self.assertIn("$pythonExecutable = [string]$pythonCommand.Path", script)
        self.assertIn("Could not resolve the Python executable path for self-assessment validation.", script)
        self.assertNotIn("(Get-Command python -CommandType Application -ErrorAction Stop).Source", script)
        self.assertIn("$ffmpeg = [string]$ffmpegCommand.Path", script)
        self.assertIn("$ffprobe = [string]$ffprobeCommand.Path", script)
        self.assertIn('python -m pip install --disable-pip-version-check -r requirements.txt\n  if ($LASTEXITCODE -ne 0) { throw "Application runtime dependencies could not be installed for packaged GUI." }', script)
        self.assertIn('python -m pip install --disable-pip-version-check "pyinstaller>=6.10,<7"\n  if ($LASTEXITCODE -ne 0) { throw "PyInstaller could not be installed for packaged GUI." }', script)
        runner = VALIDATOR_RUNNER.read_text(encoding="utf-8")
        self.assertIn("ProcessStartInfo", runner)
        self.assertIn("process.ExitCode", runner)
        self.assertIn("StandardOutput", runner)
        self.assertIn("StandardError", runner)
        validator = VALIDATOR.read_text(encoding="utf-8")
        self.assertIn("def validate_self_assessment", validator)
        self.assertIn("Не найдены обязательные разделы", validator)

    def test_completeness_validator_has_positive_negative_and_no_length_cap_regressions(self):
        tests = VALIDATOR_TESTS.read_text(encoding="utf-8")
        self.assertIn("test_complete_eight_section_answer_passes", tests)
        self.assertIn("test_missing_section_fails", tests)
        self.assertIn("test_duplicate_section_fails", tests)
        self.assertIn("test_long_complete_answer_is_not_rejected_by_total_length", tests)
        self.assertIn("test_fewer_than_five_strengths_fails", tests)
        self.assertIn("test_fewer_than_five_weaknesses_fails", tests)

    def test_manual_workflow_launches_self_assessment_without_extra_choices(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("workflow_dispatch:", workflow)
        self.assertNotIn("inputs:", workflow)
        self.assertIn('-Scenario "self-assessment"', workflow)
        self.assertIn('test_ivan_self_assessment.py', workflow)
        self.assertIn('test_self_assessment_validator.py', workflow)


    def test_workflow_guards_native_build_metadata_provider_and_recorder_exit_codes(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        for guard in (
            "if ($LASTEXITCODE -ne 0) { throw \"Pinned llama.cpp v1.1.0 clone failed.\" }",
            "if ($LASTEXITCODE -ne 0) { throw \"llama.cpp CMake configuration failed.\" }",
            "if ($LASTEXITCODE -ne 0) { throw \"llama.cpp CPU CLI/server build failed.\" }",
            "if ($LASTEXITCODE -ne 0) { throw \"GGUF metadata extraction failed.\" }",
            "if ($LASTEXITCODE -ne 0) { throw \"Gemma 3 4B architecture metadata validation failed.\" }",
            "if ($LASTEXITCODE -ne 0) { throw \"LocalLlamaServerProvider end-to-end smoke test failed.\" }",
            "if ($LASTEXITCODE -ne 0) { throw \"FFmpeg executable version check failed.\" }",
            "if ($LASTEXITCODE -ne 0) { throw \"FFprobe executable version check failed.\" }",
        ):
            self.assertIn(guard, workflow)
        self.assertNotIn("$ffmpeg.Source", workflow)
        self.assertNotIn("$ffprobe.Source", workflow)
        self.assertIn("if: always()", workflow)
        self.assertIn("real-model-gui-evidence/", workflow)
        self.assertIn("smoke-test.txt", workflow)
        self.assertIn("llama-cli --help", workflow)
        self.assertIn("cli-help.txt", workflow)
        self.assertIn("'--offline'", workflow)
        self.assertIn("'--single-turn'", workflow)


if __name__ == "__main__":
    unittest.main()
