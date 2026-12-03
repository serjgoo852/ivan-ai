"""The supported local model catalog is intentionally restricted to Qwen3-4B."""
import unittest

from app.ivan_ai.model_manifest import MODEL_CANDIDATES, QWEN3_4B_Q4_K_M


class ModelManifestTests(unittest.TestCase):
    def test_qwen3_4b_is_the_only_candidate(self):
        self.assertEqual(list(MODEL_CANDIDATES), ["qwen3-4b-q4_k_m"])
        self.assertIs(MODEL_CANDIDATES["qwen3-4b-q4_k_m"], QWEN3_4B_Q4_K_M)

    def test_qwen3_4b_asset_is_pinned(self):
        self.assertEqual(QWEN3_4B_Q4_K_M.filename, "Qwen3-4B-Q4_K_M.gguf")
        self.assertEqual(QWEN3_4B_Q4_K_M.size_bytes, 2497280256)
        self.assertEqual(
            QWEN3_4B_Q4_K_M.sha256,
            "7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5",
        )
        self.assertEqual(QWEN3_4B_Q4_K_M.license_id, "Apache-2.0")


if __name__ == "__main__":
    unittest.main()
