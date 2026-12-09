from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from PIL import Image

from tools.create_multimodal_test_fixtures import create_image


class MultimodalFixtureGeneratorTests(unittest.TestCase):
    def test_synthetic_image_fixture_is_real_png_with_known_values(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "image.png"
            create_image(output)
            self.assertTrue(output.is_file())
            with Image.open(output) as image:
                self.assertEqual(image.format, "PNG")
                self.assertEqual(image.size, (1280, 720))

    def test_manual_multimodal_workflow_uses_real_files_and_matching_projector(self):
        root = Path(__file__).resolve().parents[1]
        workflow = (root / ".github" / "workflows" / "gemma4-e4b-multimodal-local-test.yml").read_text(encoding="utf-8")
        self.assertIn("workflow_dispatch:", workflow)
        self.assertNotIn("schedule:", workflow)
        self.assertNotIn("\n, '')\n", workflow)
        self.assertIn("--target llama-mtmd-cli", workflow)
        self.assertIn("-DMTMD_VIDEO=ON", workflow)
        self.assertIn("--mmproj", workflow)
        self.assertIn("7498a37cb619e55f2fcf87eb931f56e99389ed6d432e4c5c66110694c0d65578", workflow)
        self.assertIn("--image", workflow)
        self.assertIn("--audio", workflow)
        self.assertIn("--video", workflow)
        self.assertIn("espeak-ng", workflow)
        self.assertIn("Get-ItemProperty -Path $registryRoot", workflow)
        self.assertIn("InstallLocation", workflow)
        self.assertIn("ProgramFiles(x86)", workflow)
        self.assertIn("eSpeak NG/command_line/espeak-ng.exe", workflow)
        self.assertIn("Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Leaf) }", workflow)
        self.assertIn("eSpeak NG 1.52.0 was installed, but espeak-ng.exe was not found", workflow)
        self.assertEqual(workflow.count("- name: Build pinned llama.cpp multimodal CLI with video support"), 1)
        self.assertEqual(workflow.count("- name: Download and verify official Gemma 4 E4B QAT model and matching projector"), 1)
        self.assertEqual(workflow.count("- name: Run real image input through Gemma 4 E4B and mmproj"), 1)
        self.assertEqual(workflow.count("- name: Run real Russian audio input through Gemma 4 E4B and mmproj"), 1)
        self.assertEqual(workflow.count("- name: Run real video input through Gemma 4 E4B and mmproj"), 1)
        self.assertEqual(workflow.count("- name: Upload original media, hashes, three model outputs and runtime diagnostics"), 1)
        self.assertIn("""$iconPath = ($entry.DisplayIcon -replace '^"([^"]+)".*', '')""", workflow)
        self.assertIn("$espeakCandidates += $iconPath", workflow)
        self.assertNotIn("\\n, '')\\n", workflow)
        self.assertIn("tools/create_multimodal_test_fixtures.py", workflow)
        self.assertLess(workflow.index("Install local media fixture tools"), workflow.index("Build pinned llama.cpp multimodal CLI with video support"))
        self.assertIn("image-result.txt", workflow)
        self.assertIn("audio-result.txt", workflow)
        self.assertIn("video-result.txt", workflow)

    def test_generator_contains_local_russian_audio_and_video_contracts(self):
        source = (Path(__file__).resolve().parents[1] / "tools" / "create_multimodal_test_fixtures.py").read_text(encoding="utf-8")
        self.assertIn('"-v", "ru"', source)
        self.assertIn("Ирина Смирнова", source)
        self.assertIn("video_sequence_acceptance.mp4", source)
        self.assertIn("multimodal-fixture-manifest.json", source)


if __name__ == "__main__":
    unittest.main()
