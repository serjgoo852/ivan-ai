"""Tests for validated speech engine capability contracts."""
import unittest

from app.ivan_ai.providers import UnconfiguredSpeechProvider
from app.ivan_ai.speech_capabilities import (
    SpeechEngineCapabilities, SpeechLanguageCapability,
    SpeechNumericControl, SpeechVoiceOption,
)


class SpeechCapabilityTests(unittest.TestCase):
    def test_ru_en_voices_and_controls_serialize(self):
        capabilities = SpeechEngineCapabilities(
            engine_id="demo-tts", display_name="Demo TTS", available=True,
            languages=(
                SpeechLanguageCapability("ru", (SpeechVoiceOption("ru-neutral", "Русский нейтральный"),)),
                SpeechLanguageCapability("en-US", (SpeechVoiceOption("en-us-1", "English voice"),)),
            ),
            numeric_controls=(
                SpeechNumericControl("speed", "Скорость", 0.7, 1.3, 1.0, 0.05, "x"),
                SpeechNumericControl("pitch", "Высота", -2, 2, 0, 0.1, "st"),
            ),
            presets=("natural", "calm"), supports_streaming=True,
            supports_sample_generation=True, engine_version="1.2.0",
        )
        payload = capabilities.to_dict()
        self.assertEqual(payload["languages"][0]["locale"], "ru")
        self.assertEqual(payload["languages"][1]["locale"], "en-US")
        self.assertEqual(payload["languages"][0]["voices"][0]["voice_id"], "ru-neutral")
        self.assertEqual(payload["numeric_controls"][0]["default"], 1.0)
        self.assertTrue(payload["supports_streaming"])
        self.assertEqual(payload["presets"], ["natural", "calm"])

    def test_locale_normalization_and_duplicate_rejection(self):
        self.assertEqual(SpeechLanguageCapability("EN_us").locale, "en-US")
        for malformed in ("en-US-extra", "en--US", "-US", "en-"):
            with self.subTest(locale=malformed):
                with self.assertRaisesRegex(ValueError, "language code"):
                    SpeechLanguageCapability(malformed)
        with self.assertRaisesRegex(ValueError, "unique"):
            SpeechEngineCapabilities(
                "demo", "Demo", True,
                languages=(SpeechLanguageCapability("ru"), SpeechLanguageCapability("RU")),
            )

    def test_invalid_ranges_and_non_finite_numbers_rejected(self):
        with self.assertRaisesRegex(ValueError, "range"):
            SpeechNumericControl("speed", "Speed", 1.0, 1.0, 1.0)
        with self.assertRaisesRegex(ValueError, "finite"):
            SpeechNumericControl("speed", "Speed", 0.5, 2.0, float("nan"))

    def test_unconfigured_provider_has_no_fake_capabilities(self):
        capabilities = UnconfiguredSpeechProvider("local-tts", "Синтез речи").capabilities()
        self.assertFalse(capabilities.available)
        self.assertEqual(capabilities.languages, ())
        self.assertEqual(capabilities.numeric_controls, ())
        self.assertFalse(capabilities.supports_sample_generation)
        self.assertEqual(capabilities.to_dict()["languages"], [])

    def test_unsafe_identifiers_rejected(self):
        with self.assertRaisesRegex(ValueError, "safe identifier"):
            SpeechEngineCapabilities("../escape", "Bad", True)


if __name__ == "__main__":
    unittest.main()
