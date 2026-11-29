import io
import json
import unittest
from unittest.mock import patch

from app.ivan_ai.providers import (
    ChatProviderError,
    OpenAICompatibleChatProvider,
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


class ChatProviderTests(unittest.TestCase):
    def test_missing_configuration_fails_clearly(self):
        provider = OpenAICompatibleChatProvider(environ={})
        self.assertFalse(provider.configuration()["configured"])
        with self.assertRaisesRegex(ChatProviderError, "ещё не настроен"):
            provider.complete([{"role": "user", "content": "Привет"}])

    @patch("app.ivan_ai.providers.urlopen")
    def test_openai_compatible_request_returns_real_content(self, urlopen):
        body = {"choices": [{"message": {"content": "Здравствуйте. Я на связи."}}]}
        response = io.BytesIO(json.dumps(body).encode("utf-8"))
        response.__enter__ = lambda: response
        response.__exit__ = lambda *args: False
        urlopen.return_value = response
        provider = OpenAICompatibleChatProvider(environ={
            "IVAN_AI_BASE_URL": "https://example.invalid/v1/",
            "IVAN_AI_MODEL": "test-model",
            "IVAN_AI_API_KEY": "test-secret",
        })
        answer = provider.complete([
            {"role": "user", "content": "Привет"},
        ])
        self.assertEqual(answer, "Здравствуйте. Я на связи.")
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "https://example.invalid/v1/chat/completions")
        self.assertEqual(request.get_header("Authorization"), "Bearer test-secret")
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(payload["model"], "test-model")
        self.assertEqual(payload["messages"][-1]["content"], "Привет")
        self.assertEqual(urlopen.call_args.kwargs["timeout"], 45.0)

    @patch("app.ivan_ai.providers.urlopen")
    def test_malformed_provider_response_is_reported_safely(self, urlopen):
        response = io.BytesIO(b'{"unexpected": true}')
        response.__enter__ = lambda: response
        response.__exit__ = lambda *args: False
        urlopen.return_value = response
        provider = OpenAICompatibleChatProvider(environ={
            "IVAN_AI_BASE_URL": "http://127.0.0.1:11434/v1",
            "IVAN_AI_MODEL": "local-model",
        })
        with self.assertRaisesRegex(ChatProviderError, "не содержит текста"):
            provider.complete([{"role": "user", "content": "Проверка"}])


if __name__ == "__main__":
    unittest.main()
