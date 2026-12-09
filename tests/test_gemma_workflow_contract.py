import json
import unittest
from pathlib import Path


class GemmaWorkflowFfmpegSetupContractTests(unittest.TestCase):
    def test_q5_workflow_scenario_is_accepted_by_recorder(self):
        root = Path(__file__).resolve().parents[1]
        workflow = (root / ".github" / "workflows" / "gemma3-4b-q5-local-model-test.yml").read_text(encoding="utf-8")
        provider = (root / "app" / "ivan_ai" / "providers.py").read_text(encoding="utf-8")
        provider = (root / "app" / "ivan_ai" / "providers.py").read_text(encoding="utf-8")
        recorder = (root / "tools" / "real_model_gui_recording.ps1").read_text(encoding="utf-8")

        self.assertIn('-Scenario "gemma-q5-acceptance"', workflow)
        validate_set = next(
            line for line in recorder.splitlines() if "[ValidateSet(" in line
        )
        self.assertIn('"gemma-q5-acceptance"', validate_set)

    def test_ffmpeg_setup_does_not_call_unsupported_refreshenv(self):
        workflow = (
            Path(__file__).resolve().parents[1]
            / ".github"
            / "workflows"
            / "local-model-smoke-test.yml"
        ).read_text(encoding="utf-8")

        self.assertIn("choco install ffmpeg -y --no-progress", workflow)
        self.assertIn("$chocoExitCode = $LASTEXITCODE", workflow)
        self.assertIn('$chocoBin = Join-Path $env:ChocolateyInstall "bin"', workflow)
        self.assertIn('$env:Path = "$chocoBin;$env:Path"', workflow)
        self.assertIn("Get-Command ffmpeg.exe -ErrorAction Stop", workflow)
        self.assertNotIn("\n            refreshenv\n", workflow)


    def test_gemma4_live_conversation_has_one_turn_and_4096_output_budget(self):
        root = Path(__file__).resolve().parents[1]
        workflow = (root / ".github" / "workflows" / "gemma4-e4b-local-model-test.yml").read_text(encoding="utf-8")
        fixture = json.loads(
            (root / "tests" / "fixtures" / "gemma4_live_conversation_6_tasks.json").read_text(encoding="utf-8")
        )
        provider = (root / "app" / "ivan_ai" / "providers.py").read_text(encoding="utf-8")

        self.assertIn('-Temperature 0.3', workflow)
        self.assertIn('-ContextSize 4096', workflow)
        self.assertIn('-TopK 40', workflow)
        self.assertIn('-TopP 0.9', workflow)
        self.assertIn('-RepeatPenalty 1.02', workflow)
        self.assertIn('-Temperature 0.3', workflow)
        self.assertIn('-MaxOutputTokens 4096', workflow)
        recorder = (root / "tools" / "real_model_gui_recording.ps1").read_text(encoding="utf-8")
        self.assertIn("[ValidateRange(1,45)][int]$ResponseTimeoutMinutes = 8", recorder)
        self.assertIn("$deadline = [DateTime]::UtcNow.AddMinutes($ResponseTimeoutMinutes)", recorder)
        self.assertIn("-ResponseTimeoutMinutes 45", workflow)
        self.assertIn("timeout=2700.0", provider)
        self.assertIn('if ($MaxOutputTokens -gt $ContextSize)', (root / "tools" / "real_model_gui_recording.ps1").read_text(encoding="utf-8"))
        self.assertIn("output_ceiling_fills_context", provider)
        self.assertIn("available_output_tokens = self._context_size - input_tokens", provider)
        self.assertIn('-FixturePath "tests/fixtures/gemma4_live_conversation_6_tasks.json"', workflow)
        self.assertEqual(len(fixture), 1)
        self.assertEqual(fixture[0]["Name"], "01 — Живой собеседник: шесть заданий одним сообщением")
        self.assertEqual(fixture[0]["Prompt"].count("ЗАДАНИЕ "), 6)
        self.assertIn("обязательно сохрани суть проблемы и точный срок исполнения", fixture[0]["Prompt"])

    def test_math_diagnostic_fixture_has_four_independent_tasks(self):
        root = Path(__file__).resolve().parents[1]
        fixture = json.loads((root / "tests" / "fixtures" / "gemma4_math_diagnostic_4_tasks.json").read_text(encoding="utf-8"))
        self.assertEqual(len(fixture), 4)
        self.assertTrue(all(item["Category"] == "Математика: отдельная диагностика" for item in fixture))
        recorder = (root / "tools" / "real_model_gui_recording.ps1").read_text(encoding="utf-8")
        self.assertIn('"gemma4-math-diagnostic"', recorder)
        self.assertIn('"tests/fixtures/gemma4_math_diagnostic_4_tasks.json" { 4 }', recorder)
        math_workflow = (root / ".github" / "workflows" / "gemma4-e4b-math-diagnostic.yml").read_text(encoding="utf-8")
        self.assertIn('-Temperature 0.3', math_workflow)
        self.assertIn('-ContextSize 4096', math_workflow)
        self.assertIn('-MaxOutputTokens 4096', math_workflow)
        self.assertIn('-TopK 40', math_workflow)
        self.assertIn('-TopP 0.9', math_workflow)
        self.assertIn('-RepeatPenalty 1.02', math_workflow)


    def test_code_and_excel_file_workflows_have_context_headroom(self):
        root = Path(__file__).resolve().parents[1]
        for workflow_name in (
            "gemma4-e4b-code-generation-test.yml",
            "gemma4-e4b-excel-analysis-test.yml",
        ):
            workflow = (root / ".github" / "workflows" / workflow_name).read_text(encoding="utf-8")
            self.assertIn("-ContextSize 8192", workflow)
            self.assertIn("-MaxOutputTokens 4096", workflow)


    def test_recorder_scrolls_to_completed_answer_before_capturing_evidence(self):
        root = Path(__file__).resolve().parents[1]
        recorder = (root / "tools" / "real_model_gui_recording.ps1").read_text(encoding="utf-8")
        completion = recorder.index('Write-Report "Real $ModelDisplayName response returned successfully')
        scroll = recorder.index('[System.Windows.Forms.SendKeys]::SendWait("^{END}")')
        capture = recorder.index('$bitmap = New-Object System.Drawing.Bitmap($bounds.Width, $bounds.Height)', scroll)
        self.assertLess(completion, scroll)
        self.assertLess(scroll, capture)
        self.assertIn("Scrolled the conversation to the latest message", recorder)


if __name__ == "__main__":
    unittest.main()
