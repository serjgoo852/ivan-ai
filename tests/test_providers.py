import unittest

from app.ivan_ai.providers import (
    ProviderStatus,
    ProviderUnavailable,
    SpeechRecognizer,
    SpeechSynthesizer,
    UnconfiguredSpeechProvider,
)


class ProviderContractTests(unittest.TestCase):
    def test_unconfigured_tts_reports_unavailable_without_claiming_to_speak(self):
        provider = UnconfiguredSpeechProvider("local-tts", "Синтез речи")
        self.assertIsInstance(provider, SpeechSynthesizer)
        self.assertEqual(
            provider.status(),
            ProviderStatus("local-tts", False, "Синтез речи ещё не настроен"),
        )
        with self.assertRaises(ProviderUnavailable):
            provider.speak("Проверка")

    def test_unconfigured_asr_reports_unavailable_without_claiming_to_listen(self):
        provider = UnconfiguredSpeechProvider("local-asr", "Распознавание речи")
        self.assertIsInstance(provider, SpeechRecognizer)
        self.assertFalse(provider.status().available)
        with self.assertRaises(ProviderUnavailable):
            provider.start()
        with self.assertRaises(ProviderUnavailable):
            provider.stop()

    def test_status_is_immutable(self):
        status = ProviderStatus("test", False, "not configured")
        with self.assertRaises((AttributeError, TypeError)):
            status.available = True


if __name__ == "__main__":
    unittest.main()
