"""The supported local model catalog is restricted to Gemma 3 4B IT."""
import unittest

from app.ivan_ai.model_manifest import MODEL_CANDIDATES, GEMMA3_4B_IT_Q4_K_M


class ModelManifestTests(unittest.TestCase):
    def test_gemma3_4b_is_the_only_candidate(self):
        self.assertEqual(list(MODEL_CANDIDATES), ["gemma-3-4b-it-q4_k_m"])
        self.assertIs(MODEL_CANDIDATES["gemma-3-4b-it-q4_k_m"], GEMMA3_4B_IT_Q4_K_M)

    def test_gemma3_4b_asset_is_pinned(self):
        self.assertEqual(GEMMA3_4B_IT_Q4_K_M.filename, "google_gemma-3-4b-it-Q4_K_M.gguf")
        self.assertEqual(GEMMA3_4B_IT_Q4_K_M.size_bytes, 2489758112)
        self.assertEqual(
            GEMMA3_4B_IT_Q4_K_M.sha256,
            "4996030242583a40aa151ff93f49ed787ac8c25e4120c3ae4588b2e2a7d1ae94",
        )
        self.assertEqual(GEMMA3_4B_IT_Q4_K_M.license_id, "Gemma Terms of Use")
        self.assertEqual(GEMMA3_4B_IT_Q4_K_M.recommended_context_size, 16384)
        self.assertEqual(GEMMA3_4B_IT_Q4_K_M.chat_template_family, "gemma3")
        self.assertEqual(GEMMA3_4B_IT_Q4_K_M.license_url, "https://gemma.ai/resources/terms/")
        self.assertEqual(GEMMA3_4B_IT_Q4_K_M.use_policy_url, "https://gemma.ai/resources/prohibited_use_policy/")


if __name__ == "__main__":
    unittest.main()
