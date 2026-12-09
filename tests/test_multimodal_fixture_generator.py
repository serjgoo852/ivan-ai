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

    def test_generator_contains_local_russian_audio_and_video_contracts(self):
        source = (Path(__file__).resolve().parents[1] / "tools" / "create_multimodal_test_fixtures.py").read_text(encoding="utf-8")
        self.assertIn('"-v", "ru"', source)
        self.assertIn("Ирина Смирнова", source)
        self.assertIn("video_sequence_acceptance.mp4", source)
        self.assertIn("multimodal-fixture-manifest.json", source)


if __name__ == "__main__":
    unittest.main()
