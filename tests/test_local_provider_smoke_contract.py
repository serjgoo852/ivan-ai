import inspect
import unittest

from app.ivan_ai.providers import LocalLlamaServerProvider
from tools.local_provider_smoke import GEMMA_PRODUCTION_SAMPLING


class GemmaProductionSamplingContractTests(unittest.TestCase):
    def test_real_model_smoke_uses_exact_production_provider_defaults(self):
        parameters = inspect.signature(LocalLlamaServerProvider.__init__).parameters
        expected = {
            "temperature": parameters["temperature"].default,
            "seed": parameters["seed"].default,
            "top_k": parameters["top_k"].default,
            "top_p": parameters["top_p"].default,
            "min_p": parameters["min_p"].default,
            "repeat_penalty": parameters["repeat_penalty"].default,
        }
        expected["temperature"] = 0.9
        expected["seed"] = 42
        self.assertEqual(GEMMA_PRODUCTION_SAMPLING, expected)
        self.assertEqual(GEMMA_PRODUCTION_SAMPLING["temperature"], 0.9)
        self.assertEqual(GEMMA_PRODUCTION_SAMPLING["seed"], 42)

    def test_gui_test_sampling_overrides_are_opt_in_and_keep_app_defaults(self):
        from pathlib import Path
        from app.ivan_ai import main

        parameters = inspect.signature(LocalLlamaServerProvider.__init__).parameters
        self.assertEqual(parameters["temperature"].default, 0.8)
        self.assertIsNone(parameters["seed"].default)
        self.assertEqual(parameters["min_p"].default, 0.0)
        source = Path(main.__file__).read_text(encoding="utf-8")
        self.assertIn('LOCAL_TEMPERATURE_ENV = "IVAN_AI_LOCAL_TEMPERATURE"', source)
        self.assertIn('LOCAL_TOP_K_ENV = "IVAN_AI_LOCAL_TOP_K"', source)
        self.assertIn('LOCAL_TOP_P_ENV = "IVAN_AI_LOCAL_TOP_P"', source)
        self.assertIn('LOCAL_SEED_ENV = "IVAN_AI_LOCAL_SEED"', source)
        self.assertIn('LOCAL_MIN_P_ENV = "IVAN_AI_LOCAL_MIN_P"', source)
        self.assertIn('LOCAL_REPEAT_PENALTY_ENV = "IVAN_AI_LOCAL_REPEAT_PENALTY"', source)
        self.assertEqual(source.count('min_p=float(source.get(LOCAL_MIN_P_ENV, "0.0"))'), 2)
        self.assertEqual(source.count('repeat_penalty=float(source.get(LOCAL_REPEAT_PENALTY_ENV, "1.0"))'), 2)
        self.assertIn('IVAN_AI_CI_SYSTEM_PROMPT', source)
        recorder = (Path(__file__).resolve().parents[1] / "tools" / "real_model_gui_recording.ps1").read_text(encoding="utf-8")
        self.assertIn('$env:IVAN_AI_LOCAL_TEMPERATURE = $temperatureText', recorder)
        self.assertIn('$env:IVAN_AI_LOCAL_TOP_K = $topKText', recorder)
        self.assertIn('$env:IVAN_AI_LOCAL_TOP_P = $topPText', recorder)
        self.assertIn('$env:IVAN_AI_LOCAL_MIN_P = $minPText', recorder)
        self.assertIn('$env:IVAN_AI_LOCAL_REPEAT_PENALTY = $repeatPenaltyText', recorder)
        self.assertIn('$env:IVAN_AI_LOCAL_SEED = "42"', recorder)
        self.assertIn('$env:LLAMA_ARG_FLASH_ATTN = $FlashAttention', recorder)
        self.assertIn('$env:LLAMA_ARG_THREADS = [string]$physicalCoreCount', recorder)
        self.assertIn('$env:IVAN_AI_CI_SYSTEM_PROMPT = $testSystemPrompt.Trim()', recorder)


    def test_gemma4_live_conversation_workflow_uses_user_sampling_and_memory_profile(self):
        from pathlib import Path

        root = Path(__file__).resolve().parents[1]
        workflow = (root / ".github" / "workflows" / "gemma4-e4b-local-model-test.yml").read_text(encoding="utf-8")
        recorder = (root / "tools" / "real_model_gui_recording.ps1").read_text(encoding="utf-8")

        self.assertIn('-Temperature 0.75', workflow)
        self.assertIn('-ContextSize 8192', workflow)
        self.assertIn('-MaxOutputTokens 2048', workflow)
        self.assertIn('-TopK 64', workflow)
        self.assertIn('-TopP 0.95', workflow)
        self.assertIn('-RepeatPenalty 1.05', workflow)
        self.assertIn('-FlashAttention "on"', workflow)
        self.assertIn('-UsePhysicalCpuCores', workflow)
        self.assertIn('gemma4_live_conversation_6_tasks.json', workflow)
        self.assertIn('gemma4_live_conversation_system_prompt.txt', workflow)
        self.assertIn('$env:IVAN_AI_LOCAL_CONTEXT_SIZE = [string]$ContextSize', recorder)
        self.assertIn('$env:IVAN_AI_LOCAL_MAX_OUTPUT_TOKENS = [string]$MaxOutputTokens', recorder)
        self.assertIn('$repeatPenaltyText = $RepeatPenalty.ToString', recorder)
        self.assertIn('$env:LLAMA_ARG_FLASH_ATTN = $FlashAttention', recorder)
        self.assertIn('$env:LLAMA_ARG_THREADS = [string]$physicalCoreCount', recorder)

    def test_gemma_46_turn_workflow_uses_fixed_cross_model_sampling_profile(self):
        from pathlib import Path

        root = Path(__file__).resolve().parents[1]
        workflow = (root / ".github" / "workflows" / "local-model-smoke-test.yml").read_text(encoding="utf-8")

        self.assertIn("google_gemma-3-4b-it-Q4_K_M.gguf", workflow)
        self.assertIn("4996030242583a40aa151ff93f49ed787ac8c25e4120c3ae4588b2e2a7d1ae94", workflow)
        self.assertIn('-FixturePath "tests/fixtures/phi4_mini_acceptance_46.json"', workflow)
        self.assertIn("-Temperature 0.35", workflow)
        self.assertIn("-MinP 0.05", workflow)
        self.assertIn('-ModelContextCapacity 131072', workflow)
        self.assertIn("46 сообщений", workflow)

    def test_phi4_mini_acceptance_workflow_is_pinned_and_reuses_gemma_suite(self):
        from pathlib import Path

        root = Path(__file__).resolve().parents[1]
        workflow = (root / ".github" / "workflows" / "phi4-mini-local-model-test.yml").read_text(encoding="utf-8")
        recorder = (root / "tools" / "real_model_gui_recording.ps1").read_text(encoding="utf-8")

        self.assertIn("bartowski/microsoft_Phi-4-mini-instruct-GGUF/resolve/7ff82c2aaa4dde30121698a973765f39be5288c0/", workflow)
        self.assertIn("microsoft_Phi-4-mini-instruct-Q4_K_M.gguf", workflow)
        self.assertIn("01999f17c39cc3074afae5e9c539bc82d45f2dd7faa3917c66cbef76fce8c0c2", workflow)
        self.assertIn("$expectedSize = 2491874688", workflow)
        self.assertIn('-Scenario "phi4-mini-acceptance"', workflow)
        self.assertIn('-FixturePath "tests/fixtures/phi4_mini_acceptance_46.json"', workflow)
        self.assertIn("46 сообщений", workflow)
        self.assertIn("-ModelContextCapacity 131072", workflow)
        self.assertIn("-Temperature 0.35", workflow)
        self.assertIn("-MinP 0.05", workflow)
        self.assertIn('$env:IVAN_AI_LOCAL_TEMPERATURE = $temperatureText', recorder)
        self.assertIn('$env:IVAN_AI_LOCAL_MIN_P = $minPText', recorder)
        self.assertIn('$env:IVAN_AI_LOCAL_SEED = "42"', recorder)
        self.assertIn('"phi4-mini-acceptance"', recorder)
        self.assertIn("Model = $ModelDisplayName", recorder)

    def test_recorder_defaults_to_shared_46_turn_acceptance_profile(self):
        from pathlib import Path

        recorder = (Path(__file__).resolve().parents[1] / "tools" / "real_model_gui_recording.ps1").read_text(encoding="utf-8")
        self.assertIn('[string]$FixturePath = "tests/fixtures/phi4_mini_acceptance_46.json"', recorder)
        self.assertIn('[ValidateRange(0.0,2.0)][double]$Temperature = 0.35', recorder)
        self.assertIn('[ValidateRange(0.0,1.0)][double]$MinP = 0.05', recorder)
        self.assertIn('[ValidateRange(512,40960)][int]$ContextSize = 16384', recorder)
        self.assertIn('[ValidateRange(1,40959)][int]$MaxOutputTokens = 4096', recorder)


if __name__ == "__main__":
    unittest.main()
