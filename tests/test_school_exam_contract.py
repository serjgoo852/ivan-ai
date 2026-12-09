from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "gemma_acceptance_34.json"
RECORDER = ROOT / "tools" / "real_model_gui_recording.ps1"
WORKFLOW = ROOT / ".github" / "workflows" / "local-model-smoke-test.yml"

EXPECTED_COUNTS = {
    "Логика и рассуждение": 5,
    "Живое общение и юмор": 5,
    "Знания и факты": 5,
    "Диалог и память контекста": 5,
    "Практические задачи": 4,
    "Следование инструкциям": 5,
    "Стресс-тесты": 5,
}


class GemmaAcceptanceContractTests(unittest.TestCase):
    def test_fixture_contains_exactly_34_user_prompts_in_seven_categories(self):
        turns = json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.assertEqual(len(turns), 34)
        self.assertEqual(Counter(item["Category"] for item in turns), EXPECTED_COUNTS)
        self.assertEqual(len({item["Name"] for item in turns}), 34)
        for item in turns:
            self.assertTrue(item["Prompt"].strip())
            self.assertTrue(item["ReviewFocus"].strip())
            self.assertRegex(item["Prompt"], r"[А-Яа-яЁё]")
            self.assertNotIn("Expected", item)
            self.assertNotIn("Grade", item)
            self.assertNotIn("Subject", item)

    def test_phi_fixture_contains_34_original_prompts_plus_12_exact_language_prompts(self):
        fixture = ROOT / "tests" / "fixtures" / "phi4_mini_acceptance_46.json"
        turns = json.loads(fixture.read_text(encoding="utf-8"))
        self.assertEqual(len(turns), 46)
        self.assertEqual(Counter(item["Category"] for item in turns), {
            **EXPECTED_COUNTS,
            "Русский язык": 4,
            "Английский язык": 4,
            "Переключение языков и понимание": 4,
        })
        expected_prompts = ["Объясни разницу между \"одеть\" и \"надеть\" — одним предложением и с примером.","Найди ошибку: \"Он пошёл в магазин за хлебом, но забыл деньги дома, поэтому вернулся обратно.\" Что не так и почему?","Перепиши фразу \"Я хочу есть\" в трёх стилях: разговорном, официальном и шутливом.","Что означает фразеологизм \"бить баклуши\"? Приведи пример употребления.","Explain the difference between \"affect\" and \"effect\" in one sentence, with an example.","Translate into English: \"Я живу в Казани уже десять лет.\"","Correct the sentence: \"He don't likes apples.\" Explain what was wrong.","What's the difference between \"I have been to London\" and \"I have gone to London\"?","Ответь по-английски, но объясни по-русски: what is the past tense of \"go\"?","Придумай короткое поздравление с днём рождения на русском и его перевод на английский.","Пользователь пишет на смеси языков: \"Мне нужно купить ticket на поезд до Moscow\". Пойми смысл и ответь нормальным русским предложением.","Я скажу по-английски, а ты ответь по-русски: \"What time is it in Tokyo right now?\" (не вычисляй время, просто покажи, что понял вопрос)."]
        self.assertEqual([item["Prompt"] for item in turns[34:]], expected_prompts)
        self.assertEqual(len({item["Name"] for item in turns}), 46)
        for item in turns[34:]:
            self.assertTrue(item["ReviewFocus"].strip())

    def test_gemma4_live_conversation_fixture_is_one_user_message_with_six_tasks(self):
        fixture = ROOT / "tests" / "fixtures" / "gemma4_live_conversation_6_tasks.json"
        turns = json.loads(fixture.read_text(encoding="utf-8"))
        self.assertEqual(len(turns), 1)
        self.assertEqual(turns[0]["Category"], "Комплексный тест")
        self.assertIn("Вопрос 1.1", turns[0]["Prompt"])
        self.assertIn("ЗАДАНИЕ 6", turns[0]["Prompt"])
        self.assertIn("25 000 руб.", turns[0]["Prompt"])
        self.assertIn("+7 999 123-45-67", turns[0]["Prompt"])
        self.assertIn("50%", turns[0]["ReviewFocus"])
        self.assertIn("urgency high", turns[0]["ReviewFocus"])
        self.assertIn("1 задача", turns[0]["ReviewFocus"])
        self.assertIn("[Точно не помню, лучше перепроверь]", turns[0]["ReviewFocus"])
        system_prompt_path = ROOT / "tests" / "fixtures" / "gemma4_live_conversation_system_prompt.txt"
        system_prompt = system_prompt_path.read_text(encoding="utf-8")
        self.assertIn("ТРИГГЕР ЧЕСТНОСТИ", system_prompt)
        self.assertIn("[Точно не помню, лучше перепроверь]", system_prompt)
        self.assertIn("Чистый русский язык", system_prompt)
        self.assertIn("НЕ используй нумерованные или маркированные списки", system_prompt)
        self.assertIn("запрещено менять сроки, цифры и условия", system_prompt)

    def test_context_memory_checks_have_two_intervening_user_turns(self):
        turns = json.loads(FIXTURE.read_text(encoding="utf-8"))
        names = [item["Name"] for item in turns]
        save = names.index("18 — Запомнить любимый цвет")
        recall = names.index("21 — Воспроизведение любимого цвета")
        self.assertEqual(recall - save - 1, 2)
        self.assertEqual(turns[save]["Prompt"], "Запомни: мой любимый цвет — синий.")
        self.assertEqual(turns[recall]["Prompt"], "Какой мой любимый цвет?")

    def test_recorder_uses_only_the_custom_fixture_and_records_review_metrics(self):
        script = RECORDER.read_text(encoding="utf-8")
        self.assertIn('[ValidateSet("gemma-acceptance","gemma4-live-conversation","gemma4-math-diagnostic","gemma4-conditions-knowledge","gemma4-code-generation","gemma4-xlsx-analysis","phi4-mini-acceptance","gemma-q5-acceptance","vikhr-acceptance")][string]$Scenario = "gemma-acceptance"', script)
        self.assertIn('tests/fixtures/gemma_acceptance_34.json', script)
        self.assertIn('tests/fixtures/gemma4_live_conversation_6_tasks.json', script)
        self.assertIn("$expectedTurnCount", script)
        self.assertIn('"tests/fixtures/phi4_mini_acceptance_46.json" { 46 }', script)
        self.assertIn("predicted_per_second", script)
        provider_source = (ROOT / "app" / "ivan_ai" / "providers.py").read_text(encoding="utf-8")
        self.assertIn('"timings": result.get("timings")', provider_source)
        self.assertIn('gemma-acceptance-results.json', script)
        self.assertIn("coherence", script)
        self.assertIn("human_style", script)
        self.assertIn("hallucinations", script)
        self.assertIn("instruction_compliance", script)
        self.assertIn("speed_comfort", script)
        self.assertNotIn("school_exam_30.json", script)
        self.assertNotIn("$expectedGrades", script)
        self.assertNotIn("Test-ExamAnswer", script)

    def test_one_manual_workflow_runs_one_gui_session_and_uploads_one_evidence_bundle(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertEqual(top_level_trigger_keys(workflow), {"workflow_dispatch"})
        self.assertIn("46 сообщений", workflow)
        self.assertIn("runs-on: windows-2022", workflow)
        self.assertIn("timeout-minutes: 360", workflow)
        self.assertIn("google_gemma-3-4b-it-Q4_K_M.gguf", workflow)
        self.assertIn('-Scenario "gemma-acceptance"', workflow)
        self.assertIn('-FixturePath "tests/fixtures/phi4_mini_acceptance_46.json"', workflow)
        self.assertIn('-Temperature 0.35', workflow)
        self.assertIn('-MinP 0.0', workflow)
        self.assertIn("ivan-ai-real-gemma3-4b-gui.mp4", workflow)
        self.assertIn("gemma-acceptance-results.json", workflow)
        self.assertEqual(workflow.count("uses: actions/upload-artifact@v4"), 1)
        self.assertNotIn("school-exam", workflow)
        self.assertNotIn("self-assessment", workflow)
        self.assertNotIn("technical-smoke", workflow)

    def test_gemma4_e4b_workflow_uses_official_qat_and_pinned_runtime(self):
        workflow_path = ROOT / ".github" / "workflows" / "gemma4-e4b-local-model-test.yml"
        workflow = workflow_path.read_text(encoding="utf-8")
        self.assertEqual(top_level_trigger_keys(workflow), {"workflow_dispatch"})
        self.assertIn("6 заданий одним сообщением", workflow)
        self.assertIn("runs-on: windows-2022", workflow)
        self.assertIn("db1165480c214ae0634bb6ad8a6ddc3783f6022b", workflow)
        self.assertIn("git -C llama.cpp fetch --depth 1 origin $expectedCommit", workflow)
        self.assertIn("git -C llama.cpp checkout --detach FETCH_HEAD", workflow)
        self.assertNotIn("b8665", workflow)
        self.assertIn('-RuntimeDisplayName "llama.cpp commit db1165480c214ae0634bb6ad8a6ddc3783f6022b"', workflow)
        self.assertIn("google/gemma-4-E4B-it-qat-q4_0-gguf", workflow)
        self.assertIn("4b4a2c1d584be7264f87aac328a1bc739ce81b6c", workflow)
        self.assertIn("gemma-4-E4B_q4_0-it.gguf", workflow)
        self.assertIn("676c35070db6dbe52f93e9c864ee0fba4eddea94b9c875d9cb10daff453fbaee", workflow)
        self.assertIn('-ModelContextCapacity 131072', workflow)
        self.assertIn('-FixturePath "tests/fixtures/gemma4_live_conversation_6_tasks.json"', workflow)
        self.assertIn('-SystemPromptFilePath "tests/fixtures/gemma4_live_conversation_system_prompt.txt"', workflow)
        self.assertIn('-Temperature 0.3', workflow)
        self.assertIn('-ContextSize 4096', workflow)
        self.assertIn('-MaxOutputTokens 4096', workflow)
        self.assertIn('-RepeatPenalty 1.02', workflow)
        self.assertIn('-FlashAttention "on"', workflow)
        self.assertIn('-UsePhysicalCpuCores', workflow)
        self.assertIn('-MinP 0.0', workflow)
        self.assertIn("gemma4-e4b-acceptance-results.json", workflow)
        self.assertIn("ivan-ai-real-gemma4-e4b-gui.mp4", workflow)
        self.assertIn("gemma4-live-conversation", workflow)
        recorder = RECORDER.read_text(encoding="utf-8")
        self.assertIn('[string]$RuntimeDisplayName = "llama.cpp v1.1.0"', recorder)
        self.assertIn('[string]$SystemPromptFilePath = ""', recorder)
        self.assertIn('"tests/fixtures/gemma4_live_conversation_6_tasks.json" { 1 }', recorder)
        self.assertIn('$env:IVAN_AI_LOCAL_CONTEXT_SIZE = [string]$ContextSize', recorder)
        self.assertIn('$env:IVAN_AI_LOCAL_MAX_OUTPUT_TOKENS = [string]$MaxOutputTokens', recorder)
        self.assertIn('$env:LLAMA_ARG_FLASH_ATTN = $FlashAttention', recorder)
        self.assertIn('$env:IVAN_AI_LOCAL_REPEAT_PENALTY = $repeatPenaltyText', recorder)
        self.assertIn('Write-Report "Runtime: $RuntimeDisplayName;', recorder)
        self.assertIn('Runtime = $RuntimeDisplayName', recorder)
        self.assertEqual(workflow.count("uses: actions/upload-artifact@v4"), 1)
        self.assertNotIn("google_gemma-3-4b-it-Q5_K_M.gguf", workflow)


    def test_gemma4_conditions_knowledge_workflow_matches_registered_recorder_contract(self):
        workflow_path = ROOT / ".github" / "workflows" / "gemma4-e4b-conditions-knowledge-test.yml"
        workflow = workflow_path.read_text(encoding="utf-8")
        fixture_path = ROOT / "tests" / "fixtures" / "gemma4_conditions_knowledge_10_checks.json"
        fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
        recorder = RECORDER.read_text(encoding="utf-8")

        self.assertEqual(top_level_trigger_keys(workflow), {"workflow_dispatch"})
        self.assertIn('-Scenario "gemma4-conditions-knowledge"', workflow)
        self.assertIn('-FixturePath "tests/fixtures/gemma4_conditions_knowledge_10_checks.json"', workflow)
        self.assertIn('"gemma4-conditions-knowledge"', recorder)
        self.assertIn('"tests/fixtures/gemma4_conditions_knowledge_10_checks.json" { 1 }', recorder)
        self.assertIn('"Контрольный тест: достаточность условий и работа со знаниями" = 1', recorder)
        self.assertEqual(len(fixture), 1)
        self.assertEqual(fixture[0]["Category"], "Контрольный тест: достаточность условий и работа со знаниями")
        self.assertEqual(fixture[0]["Prompt"].count("ЗАДАНИЕ "), 10)
        self.assertTrue(fixture[0]["ReviewFocus"])

    def test_gemma4_code_generation_fixture_and_recorder_contract(self):
        fixture_path = ROOT / "tests" / "fixtures" / "gemma4_code_generation_5_tasks.json"
        turns = json.loads(fixture_path.read_text(encoding="utf-8"))
        self.assertEqual(len(turns), 5)
        self.assertEqual(Counter(item["Category"] for item in turns), {
            "Программирование: написание и отладка": 5,
        })
        self.assertEqual(len({item["Name"] for item in turns}), 5)
        for item in turns:
            self.assertTrue(item["Prompt"].strip())
            self.assertTrue(item["ReviewFocus"].strip())
        recorder = RECORDER.read_text(encoding="utf-8")
        validate_set = next(line for line in recorder.splitlines() if "[ValidateSet(" in line)
        self.assertIn('"gemma4-code-generation"', validate_set)
        self.assertIn('"tests/fixtures/gemma4_code_generation_5_tasks.json" { 5 }', recorder)
        self.assertIn('@{ "Программирование: написание и отладка" = 5 }', recorder)

    def test_gemma4_code_generation_workflow_is_manual_and_wired_end_to_end(self):
        workflow_path = ROOT / ".github" / "workflows" / "gemma4-e4b-code-generation-test.yml"
        workflow = workflow_path.read_text(encoding="utf-8")
        fixture = json.loads((ROOT / "tests" / "fixtures" / "gemma4_code_generation_5_tasks.json").read_text(encoding="utf-8"))
        self.assertEqual(top_level_trigger_keys(workflow), {"workflow_dispatch"})
        self.assertIn('-Scenario "gemma4-code-generation"', workflow)
        self.assertIn('-FixturePath "tests/fixtures/gemma4_code_generation_5_tasks.json"', workflow)
        self.assertIn("gemma4-e4b-code-generation-results.json", workflow)
        self.assertIn("ivan-ai-real-gemma4-e4b-code-generation.mp4", workflow)
        self.assertEqual(len(fixture), 5)
        self.assertIn("db1165480c214ae0634bb6ad8a6ddc3783f6022b", workflow)
        self.assertIn("676c35070db6dbe52f93e9c864ee0fba4eddea94b9c875d9cb10daff453fbaee", workflow)
        self.assertIn("-ResponseTimeoutMinutes 45", workflow)

    def test_tiny_aya_workflow_is_removed_after_noncommercial_license_exclusion(self):
        tiny_workflow = ROOT / ".github" / "workflows" / "tiny-aya-l2-thinker-46-acceptance.yml"
        self.assertFalse(tiny_workflow.exists())
        script = RECORDER.read_text(encoding="utf-8")
        self.assertNotIn("tiny-aya-l2-acceptance", script)

    def test_vikhr_7b_instruct_workflow_uses_pinned_apache_gguf_and_fixed_acceptance(self):
        workflow_path = ROOT / ".github" / "workflows" / "vikhr-7b-instruct-46-acceptance.yml"
        workflow = workflow_path.read_text(encoding="utf-8")
        self.assertEqual(top_level_trigger_keys(workflow), {"workflow_dispatch"})
        self.assertIn("46 сообщений", workflow)
        self.assertIn("runs-on: windows-2022", workflow)
        self.assertIn("oblivious/Vikhr-7B-instruct-GGUF", workflow)
        self.assertIn("1aa2089a0a6b1d2389f2df0565aa9480ecd2194e", workflow)
        self.assertIn('huggingface_hub==0.34.4', workflow)
        self.assertIn('"hf-xet"', workflow)
        self.assertIn('import hf_xet', workflow)
        self.assertIn('hf_hub_download(', workflow)
        self.assertIn('force_download=True', workflow)
        self.assertNotIn('Invoke-WebRequest -Uri $url', workflow)
        self.assertIn("Vikhr-7B-instruct-Q4_K_M.gguf", workflow)
        self.assertIn("2485e393deb8651810f4bd7e4d200c6abd4e45a3f39ad812c220300ecea31d13", workflow)
        self.assertIn("4413985472", workflow)
        self.assertIn("Apache-2.0", workflow)
        self.assertIn("db1165480c214ae0634bb6ad8a6ddc3783f6022b", workflow)
        self.assertIn('-Scenario "vikhr-acceptance"', workflow)
        self.assertIn('-ModelContextCapacity 32768', workflow)
        self.assertIn('-FixturePath "tests/fixtures/phi4_mini_acceptance_46.json"', workflow)
        self.assertIn('-Temperature 0.35', workflow)
        self.assertIn('-MinP 0.05', workflow)
        self.assertIn("vikhr-7b-instruct-acceptance-results.json", workflow)
        self.assertIn("ivan-ai-real-vikhr-7b-instruct-gui.mp4", workflow)
        self.assertEqual(workflow.count("uses: actions/upload-artifact@v4"), 1)
        self.assertNotIn("HF_TOKEN", workflow)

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
