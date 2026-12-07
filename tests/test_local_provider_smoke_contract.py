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
        source = Path(main.__file__).read_text(encoding="utf-8")
        self.assertIn('LOCAL_TEMPERATURE_ENV = "IVAN_AI_LOCAL_TEMPERATURE"', source)
        self.assertIn('LOCAL_SEED_ENV = "IVAN_AI_LOCAL_SEED"', source)
        recorder = (Path(__file__).resolve().parents[1] / "tools" / "real_model_gui_recording.ps1").read_text(encoding="utf-8")
        self.assertIn('$env:IVAN_AI_LOCAL_TEMPERATURE = "0.75"', recorder)
        self.assertIn('$env:IVAN_AI_LOCAL_SEED = "42"', recorder)


if __name__ == "__main__":
    unittest.main()
