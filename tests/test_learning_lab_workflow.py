from __future__ import annotations

from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "windows-checks.yml"
LOCAL_MODEL_WORKFLOW = ROOT / ".github" / "workflows" / "local-model-smoke-test.yml"
PACKAGE_WORKFLOW = ROOT / ".github" / "workflows" / "windows-package.yml"
REAL_MODEL_SCRIPT = ROOT / "tools" / "real_model_gui_recording.ps1"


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


class LearningLabWorkflowTests(unittest.TestCase):
    def test_lab_workflow_has_manual_trigger_and_least_privilege(self):
        source = WORKFLOW.read_text(encoding="utf-8")
        self.assertEqual(top_level_trigger_keys(source), {"workflow_dispatch"})
        self.assertIn("name: Ivan AI Learning Lab", source)
        self.assertRegex(source, r"(?m)^permissions:\n  contents: read\n  actions: write$")
        self.assertIn("GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}", source)
        self.assertIn("--repo \"${{ github.repository }}\"", source)
        self.assertIn("--ref \"${{ github.ref_name }}\"", source)
        self.assertIn("--sha \"${{ github.sha }}\"", source)

    def test_package_workflow_never_cancels_an_active_run(self):
        source = PACKAGE_WORKFLOW.read_text(encoding="utf-8")
        self.assertRegex(source, r"(?m)^  cancel-in-progress: false$")

    def test_manual_real_model_run_uses_self_assessment_and_keeps_grade_three_gated(self):
        workflow = LOCAL_MODEL_WORKFLOW.read_text(encoding="utf-8")
        script = REAL_MODEL_SCRIPT.read_text(encoding="utf-8")
        self.assertIn('-Scenario "self-assessment"', workflow)
        self.assertNotIn('-Scenario "orthography-training"', workflow)
        self.assertIn('("technical-smoke", "orthography-training", "grade3-exam", "self-assessment")', script)
        self.assertIn('if ($Scenario -eq "self-assessment")', script)
        self.assertIn("ivan_self_assessment_9_sections.json", script)
        self.assertIn("ivan-self-assessment.md", script)
        self.assertIn("dedicated Python self-assessment validator unit tests", script)
        self.assertIn('test_self_assessment_validator.py', workflow)
        self.assertIn("tools/self_assessment_validator.py", workflow)
        self.assertIn('$env:IVAN_AI_LOCAL_CONTEXT_SIZE = "8192"', script)
        self.assertIn('$env:IVAN_AI_LOCAL_MAX_OUTPUT_TOKENS = "3072"', script)
        self.assertIn("tools/self_assessment_validator.py", script)
        self.assertIn("SELF-ASSESSMENT VALIDATOR", script)
        self.assertIn('$responseTimeoutMinutes = if ($Scenario -eq "self-assessment") { 8 } else { 4 }', script)
        self.assertIn("no word/character cap", script)
        providers = (ROOT / "app" / "ivan_ai" / "providers.py").read_text(encoding="utf-8")
        self.assertIn("timeout=300.0", providers)
        self.assertIn('"preflight_failed": True', providers)
        main_source = (ROOT / "app" / "ivan_ai" / "main.py").read_text(encoding="utf-8")
        self.assertIn("IvanBridge.chat CI request diagnostics JSON", main_source)
        main_test = (ROOT / "tests" / "test_main.py").read_text(encoding="utf-8")
        self.assertIn('LOCAL_CONTEXT_SIZE_ENV: "8192"', main_test)
        self.assertIn('LOCAL_MAX_OUTPUT_TOKENS_ENV: "3072"', main_test)
        fixture = (ROOT / "tests" / "fixtures" / "ivan_self_assessment_9_sections.json").read_text(encoding="utf-8")
        self.assertNotIn("не более чем на 1000 слов", fixture)
        self.assertNotRegex(fixture, r"(?i)(?:не превышай|ограничь(?:ся)? до)\s*\d+\s*(?:слов|символ)")
        self.assertIn("Общего ограничения по количеству слов или символов нет", fixture)
        self.assertIn("арабский", fixture)
        self.assertIn("шестью явными оценками", fixture)
        self.assertIn("строго по порядку, без пропусков", fixture)
        self.assertIn("уровень в той же строке", fixture)
        self.assertNotIn("$wordCount", script)
        self.assertNotIn("$wordCount -gt 1000", script)
        self.assertIn('[string]$Scenario = "technical-smoke"', script)
        self.assertIn('if ($Scenario -eq "grade3-exam")', script)
        self.assertIn('$env:IVAN_AI_ORTHOGRAPHY_GATE_PASSED -ne "1"', script)
        self.assertIn('$env:IVAN_AI_GRADE3_EXAM_APPROVED -ne "1"', script)
        self.assertIn('Technical smoke selected; grade-three exam fixture was not loaded.', script)

    def test_local_model_workflow_checks_each_test_exit_code_immediately(self):
        source = LOCAL_MODEL_WORKFLOW.read_text(encoding="utf-8")
        main = 'python -m unittest discover -s tests -p "test_main.py" -v'
        provider = 'python -m unittest discover -s tests -p "test_providers.py" -v'
        orthography = 'python -m unittest discover -s tests -p "test_russian_orthography.py" -v'
        assessment = 'python -m unittest discover -s tests -p "test_self_assessment_validator.py" -v'
        self.assertIn("$parseErrors.Count -gt 0", source)
        self.assertIn("Real-model GUI recording script has PowerShell parse errors.", source)
        self.assertIn(
            main + '\n          if ($LASTEXITCODE -ne 0) { throw "Main provider configuration and Bridge tests failed." }',
            source,
        )
        self.assertIn(
            provider + '\n          if ($LASTEXITCODE -ne 0) { throw "Provider context-memory regression tests failed." }',
            source,
        )
        self.assertIn(
            orthography + '\n          if ($LASTEXITCODE -ne 0) { throw "Russian orthography runtime and Bridge wiring tests failed." }',
            source,
        )
        self.assertIn(
            assessment + '\n          if ($LASTEXITCODE -ne 0) { throw "Nine-section self-assessment validator tests failed." }',
            source,
        )

    def test_lab_workflow_always_uploads_its_reports(self):
        source = WORKFLOW.read_text(encoding="utf-8")
        self.assertRegex(source, r"(?s)name: Upload Learning Lab reports.*?if: always\(\).*?actions/upload-artifact@v4")
        self.assertIn("artifacts/learning-lab/", source)


if __name__ == "__main__":
    unittest.main()
