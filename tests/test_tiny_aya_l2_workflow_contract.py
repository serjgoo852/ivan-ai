import json
import unittest
from pathlib import Path


class TinyAyaL2WorkflowContractTests(unittest.TestCase):
    def test_workflow_uses_official_gated_l2_checkpoint_and_pinned_runtime(self):
        root = Path(__file__).resolve().parents[1]
        workflow = (root / ".github" / "workflows" / "tiny-aya-l2-thinker-46-acceptance.yml").read_text(encoding="utf-8")
        recorder = (root / "tools" / "real_model_gui_recording.ps1").read_text(encoding="utf-8")

        self.assertIn("workflow_dispatch:", workflow)
        self.assertIn("CohereLabs/tiny-aya-l2-thinker", workflow)
        self.assertIn('HF_MODEL_REVISION: "868bc91"', workflow)
        self.assertIn("HF_TOKEN: ${{ secrets.HF_TOKEN }}", workflow)
        self.assertIn("CC-BY-NC-4.0", workflow)
        self.assertIn("Cohere2ForCausalLM", workflow)
        self.assertIn("convert_hf_to_gguf.py", workflow)
        self.assertIn("llama-quantize.exe", workflow)
        self.assertIn("Q4_K_M", workflow)
        self.assertIn("db1165480c214ae0634bb6ad8a6ddc3783f6022b", workflow)
        self.assertIn('-Scenario "tiny-aya-l2-acceptance"', workflow)
        self.assertIn('"tiny-aya-l2-acceptance"', next(
            line for line in recorder.splitlines() if "[ValidateSet(" in line
        ))

    def test_workflow_keeps_the_unchanged_46_question_baseline(self):
        root = Path(__file__).resolve().parents[1]
        workflow = (root / ".github" / "workflows" / "tiny-aya-l2-thinker-46-acceptance.yml").read_text(encoding="utf-8")
        fixture = json.loads((root / "tests" / "fixtures" / "phi4_mini_acceptance_46.json").read_text(encoding="utf-8"))

        self.assertEqual(len(fixture), 46)
        self.assertIn('tests/fixtures/phi4_mini_acceptance_46.json', workflow)
        self.assertIn('-Temperature 0.35', workflow)
        self.assertIn('-MinP 0.05', workflow)
        self.assertIn('-ModelContextCapacity 32768', workflow)
        recorder = (root / "tools" / "real_model_gui_recording.ps1").read_text(encoding="utf-8")
        self.assertIn('top_k=64; top_p=0.95; min_p=', recorder)
        self.assertIn('seed=42', recorder)
        self.assertIn('repeat_penalty=1.0', recorder)


if __name__ == "__main__":
    unittest.main()
