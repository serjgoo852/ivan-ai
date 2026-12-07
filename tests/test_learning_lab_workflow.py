from __future__ import annotations

from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "windows-checks.yml"
LOCAL_MODEL_WORKFLOW = ROOT / ".github" / "workflows" / "local-model-smoke-test.yml"
PACKAGE_WORKFLOW = ROOT / ".github" / "workflows" / "windows-package.yml"
REAL_MODEL_SCRIPT = ROOT / "tools" / "real_model_gui_recording.ps1"
SELF_ASSESSMENT_VALIDATOR = ROOT / "tools" / "self_assessment_validator.py"
SELF_ASSESSMENT_TESTS = ROOT / "tests" / "test_self_assessment_validator.py"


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

    def test_local_model_workflow_has_manual_trigger_only(self):
        source = LOCAL_MODEL_WORKFLOW.read_text(encoding="utf-8")
        self.assertEqual(top_level_trigger_keys(source), {"workflow_dispatch"})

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
        self.assertIn("self_assessment_validator.py", script)
        self.assertIn("SelfAssessmentValidatorRunner.psm1", script)
        self.assertIn("Invoke-IvanSelfAssessmentValidator", script)
        self.assertIn("$validatorResult.ExitCode", script)
        self.assertNotIn("& python -X utf8 $validatorPath $assessmentPath 2>&1 | Tee-Object", script)
        self.assertIn('tests/test_self_assessment_validator_exit_code.ps1', LOCAL_MODEL_WORKFLOW.read_text(encoding="utf-8"))
        self.assertIn('$env:IVAN_AI_LOCAL_CONTEXT_SIZE = "16384"', script)
        self.assertIn('$env:IVAN_AI_LOCAL_MAX_OUTPUT_TOKENS = "4096"', script)
        self.assertIn("$deadline = [DateTime]::UtcNow.AddMinutes(47)", script)
        self.assertNotIn('$env:IVAN_AI_LOCAL_CONTEXT_SIZE = "4096"', script)
        self.assertNotIn('$env:IVAN_AI_LOCAL_MAX_OUTPUT_TOKENS = "1024"', script)
        validator = SELF_ASSESSMENT_VALIDATOR.read_text(encoding="utf-8")
        validator_tests = SELF_ASSESSMENT_TESTS.read_text(encoding="utf-8")
        self.assertIn("validate_self_assessment", validator)
        self.assertIn("SUBJECTS", validator)
        self.assertIn("PERCENT_PATTERN", validator)
        self.assertIn(r"сильн\w* темы", validator)
        self.assertIn("свободн|частичн|слаб", validator)
        self.assertIn("рассужд", validator)
        self.assertIn("практическ", validator)
        self.assertIn("test_long_complete_answer_is_not_rejected_by_total_length", validator_tests)
        self.assertIn("1100", validator_tests)
        self.assertIn("test_missing_subject_level_fails", validator_tests)
        self.assertIn("test_every_listed_language_row_must_have_six_ratings", validator_tests)
        self.assertIn('"gemma3.context_length": 131072', workflow)
        self.assertIn('google_gemma-3-4b-it-Q4_K_M.gguf', workflow)
        self.assertIn('aacc4e309559a829f07b79687968a3a4b003b212', workflow)
        self.assertIn('4996030242583a40aa151ff93f49ed787ac8c25e4120c3ae4588b2e2a7d1ae94', workflow)
        self.assertIn('"gemma3.block_count": 34', workflow)
        self.assertIn('"gemma3.attention.head_count": 8', workflow)
        self.assertIn('"gemma3.attention.head_count_kv": 4', workflow)
        fixture = (ROOT / "tests" / "fixtures" / "ivan_self_assessment_9_sections.json").read_text(encoding="utf-8")
        self.assertNotIn("не более чем на 1000 слов", fixture)
        self.assertNotRegex(fixture, r"(?i)(?:не превышай|ограничь(?:ся)? до)\s*\d+\s*(?:слов|символ)")
        self.assertIn("Общего ограничения по количеству слов или символов нет", fixture)
        self.assertIn("Ответь на все девять разделов без пропусков", fixture)
        self.assertNotIn("$wordCount", script)
        self.assertNotIn("$wordCount -gt 1000", script)
        self.assertIn('[string]$Scenario = "technical-smoke"', script)
        self.assertIn('if ($Scenario -eq "grade3-exam")', script)
        self.assertIn('$env:IVAN_AI_ORTHOGRAPHY_GATE_PASSED -ne "1"', script)
        self.assertIn('$env:IVAN_AI_GRADE3_EXAM_APPROVED -ne "1"', script)
        self.assertIn('Technical smoke selected; grade-three exam fixture was not loaded.', script)

    def test_local_model_workflow_checks_each_test_exit_code_immediately(self):
        source = LOCAL_MODEL_WORKFLOW.read_text(encoding="utf-8")
        provider = 'python -m unittest discover -s tests -p "test_providers.py" -v'
        orthography = 'python -m unittest discover -s tests -p "test_russian_orthography.py" -v'
        learning_lab = 'python -m unittest discover -s tests -p "test_learning_lab_workflow.py" -v'
        self_assessment = 'python -m unittest discover -s tests -p "test_self_assessment_validator.py" -v'
        self.assertIn(
            provider + '\n          if ($LASTEXITCODE -ne 0) { throw "Provider context-memory regression tests failed." }',
            source,
        )
        self.assertIn(
            orthography + '\n          if ($LASTEXITCODE -ne 0) { throw "Russian orthography runtime and Bridge wiring tests failed." }',
            source,
        )
        self.assertIn(
            learning_lab + '\n          if ($LASTEXITCODE -ne 0) { throw "Learning Lab workflow contract tests failed." }',
            source,
        )
        self.assertIn(
            self_assessment + '\n          if ($LASTEXITCODE -ne 0) { throw "Self-assessment completeness contract tests failed." }',
            source,
        )

    def test_ffmpeg_install_retries_transient_feed_failures_and_verifies_recorder_tools(self):
        source = LOCAL_MODEL_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("$maxAttempts = 5", source)
        self.assertIn("for ($attempt = 1; $attempt -le $maxAttempts; $attempt++)", source)
        self.assertIn("choco install ffmpeg -y --no-progress", source)
        self.assertIn("Chocolatey FFmpeg installation attempt", source)
        self.assertIn("Start-Sleep -Seconds $delaySeconds", source)
        self.assertIn('throw "FFmpeg installation failed after $maxAttempts attempts', source)
        self.assertIn('Get-Command ffmpeg.exe -CommandType Application -ErrorAction Stop', source)
        self.assertIn('$ffmpeg = [string]$ffmpegCommand.Path', source)
        self.assertNotIn('$ffmpeg.Source', source)
        self.assertIn('Get-Command ffprobe.exe -CommandType Application -ErrorAction Stop', source)
        self.assertIn('$ffprobe = [string]$ffprobeCommand.Path', source)
        self.assertNotIn('$ffprobe.Source', source)
        self.assertIn('$env:Path = "$env:Path;$machinePath;$userPath"', source)
        self.assertIn('& $ffmpeg -hide_banner -version', source)
        self.assertIn('& $ffprobe -hide_banner -version', source)
        self.assertIn("FFmpeg and FFprobe are installed and executable.", source)

    def test_gui_server_logs_are_copied_from_provider_managed_root(self):
        script = REAL_MODEL_SCRIPT.read_text(encoding="utf-8")
        self.assertIn('$dataRoot = Join-Path $root "dist/IvanAI/_internal"', script)
        self.assertIn('$env:IVAN_AI_DATA_ROOT = $dataRoot', script)
        self.assertIn('$managedDir = Join-Path $dataRoot "local-model"', script)
        self.assertIn('$sourceLog = Join-Path $dataRoot $logName', script)
        self.assertNotIn('$sourceLog = Join-Path $managedDir $logName', script)

    def test_lab_workflow_always_uploads_its_reports(self):
        source = WORKFLOW.read_text(encoding="utf-8")
        self.assertRegex(source, r"(?s)name: Upload Learning Lab reports.*?if: always\(\).*?actions/upload-artifact@v4")
        self.assertIn("artifacts/learning-lab/", source)


    def test_local_model_workflow_parses_gui_recording_script_before_expensive_steps(self):
        source = LOCAL_MODEL_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("[System.Management.Automation.Language.Parser]::ParseFile(", source)
        self.assertIn('(Join-Path $PWD "tools/real_model_gui_recording.ps1")', source)
        self.assertIn("[ref]$tokens", source)
        self.assertIn("[ref]$parseErrors", source)
        self.assertIn('throw "PowerShell GUI recording script contains syntax errors."', source)


    def test_gemma_russian_gate_separates_raw_model_from_post_generation_checker(self):
        smoke = (ROOT / "tools" / "local_provider_smoke.py").read_text(encoding="utf-8")
        self.assertIn("baseline_model_results", smoke)
        self.assertIn("baseline_application_results", smoke)
        self.assertIn("Gemma 3 failed baseline Russian output checks", smoke)
        self.assertIn("IvanBridge post-generation Russian orthography gate failed", smoke)
        self.assertIn('bridge_messages = [{"role": "user", "content": prompt_text}]', smoke)
        self.assertIn('"assistant_raw": raw_answer', smoke)
        self.assertIn('"application_passed": application_passed', smoke)


if __name__ == "__main__":
    unittest.main()
