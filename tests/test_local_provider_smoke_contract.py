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
        self.assertEqual(GEMMA_PRODUCTION_SAMPLING, expected)
        self.assertEqual(GEMMA_PRODUCTION_SAMPLING["temperature"], 0.8)
        self.assertIsNone(GEMMA_PRODUCTION_SAMPLING["seed"])


if __name__ == "__main__":
    unittest.main()
