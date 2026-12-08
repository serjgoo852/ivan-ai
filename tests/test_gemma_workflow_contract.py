import json
import unittest
from pathlib import Path


class GemmaWorkflowFfmpegSetupContractTests(unittest.TestCase):
    def test_q5_workflow_scenario_is_accepted_by_recorder(self):
        root = Path(__file__).resolve().parents[1]
        workflow = (root / ".github" / "workflows" / "gemma3-4b-q5-local-model-test.yml").read_text(encoding="utf-8")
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

        self.assertIn('-ContextSize 8192', workflow)
        self.assertIn('-MaxOutputTokens 4096', workflow)
        self.assertIn('-FixturePath "tests/fixtures/gemma4_live_conversation_6_tasks.json"', workflow)
        self.assertEqual(len(fixture), 1)
        self.assertEqual(fixture[0]["Name"], "01 — Живой собеседник: шесть заданий одним сообщением")
        self.assertEqual(fixture[0]["Prompt"].count("ЗАДАНИЕ "), 6)


if __name__ == "__main__":
    unittest.main()
