from __future__ import annotations

import ast
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "voice_poc" / "qwen3_tts_cpu.py"


class VoicePocContractTests(unittest.TestCase):
    def test_script_compiles_without_importing_optional_model_dependencies(self):
        source = SCRIPT.read_text(encoding="utf-8")
        ast.parse(source)
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--help"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--speaker", result.stdout)
        self.assertIn("--threads", result.stdout)

    def test_cpu_only_poc_checks_reported_languages_and_speakers(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn('device_map="cpu"', source)
        self.assertIn("model.get_supported_languages()", source)
        self.assertIn("model.get_supported_speakers()", source)
        self.assertIn("missing_languages", source)
        self.assertIn("speaker_lookup", source)
        self.assertNotIn('device_map="cuda', source)
        self.assertNotIn("cloud", source.casefold())

    def test_peak_memory_metric_identifies_its_measurement_method(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn('"windows_peak_working_set"', source)
        self.assertIn('"rss_sample_fallback_not_peak"', source)
        self.assertIn('"peak_memory_method": peak_memory_method', source)


if __name__ == "__main__":
    unittest.main()
