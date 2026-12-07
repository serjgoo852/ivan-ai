"""Tests for safe persistent voice preference storage."""
import json
import tempfile
import unittest
from pathlib import Path

from app.ivan_ai.voice_settings import get_voice_settings, set_voice_settings


class VoiceSettingsTests(unittest.TestCase):
    def test_defaults_are_separate_for_russian_and_english(self):
        with tempfile.TemporaryDirectory() as folder:
            settings = get_voice_settings(folder)
        self.assertTrue(settings["auto_language"])
        self.assertEqual(settings["profiles"]["ru"]["speed"], 1.0)
        self.assertEqual(settings["profiles"]["en"]["speed"], 1.0)
        self.assertIsNone(settings["engine_id"])

    def test_settings_persist_and_reload(self):
        with tempfile.TemporaryDirectory() as folder:
            payload = get_voice_settings(folder)
            payload["engine_id"] = "retired-tts-engine"
            payload["profiles"]["ru"]["speed"] = 0.9
            payload["profiles"]["ru"]["voice_id"] = "voice-ru"
            payload["profiles"]["en"]["preset"] = "calm"
            saved = set_voice_settings(payload, folder)
            self.assertEqual(get_voice_settings(folder), saved)
            disk = json.loads((Path(folder) / "voice-settings.json").read_text(encoding="utf-8"))
            self.assertEqual(disk["profiles"]["ru"]["speed"], 0.9)

    def test_invalid_values_are_clamped_to_safe_defaults_not_trusted(self):
        with tempfile.TemporaryDirectory() as folder:
            bad = {
                "version": 1,
                "auto_language": "false",
                "engine_id": "../bad",
                "profiles": {
                    "ru": {"speed": 99, "voice_id": "x" * 200, "preset": "unknown"},
                    "en": {"speed": True, "voice_id": 7, "preset": "calm"},
                },
            }
            saved = set_voice_settings(bad, folder)
            self.assertTrue(saved["auto_language"])
            self.assertIsNone(saved["engine_id"])
            self.assertEqual(saved["profiles"]["ru"], {"voice_id": None, "speed": 1.0, "preset": "natural"})
            self.assertEqual(saved["profiles"]["en"], {"voice_id": None, "speed": 1.0, "preset": "calm"})

    def test_corrupt_file_returns_defaults(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "voice-settings.json").write_text("{broken", encoding="utf-8")
            self.assertEqual(get_voice_settings(folder), get_voice_settings(Path(folder) / "missing"))


if __name__ == "__main__":
    unittest.main()
