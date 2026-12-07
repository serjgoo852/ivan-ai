"""Tests for persisted UI locale and per-message response language."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from app.ivan_ai.localization import get_ui_locale, set_ui_locale
from app.ivan_ai.main import IvanBridge


class UILocaleTests(unittest.TestCase):
    def test_missing_or_invalid_locale_defaults_to_russian(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.assertEqual(get_ui_locale(root), "ru")
            (root / "ui-locale.json").write_text('{"locale":"zh"}', encoding="utf-8")
            self.assertEqual(get_ui_locale(root), "ru")
            (root / "ui-locale.json").write_text("{broken", encoding="utf-8")
            self.assertEqual(get_ui_locale(root), "ru")

    def test_supported_locale_is_saved_and_reloaded(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.assertEqual(set_ui_locale("en", root), "en")
            self.assertEqual(get_ui_locale(root), "en")
            payload = json.loads((root / "ui-locale.json").read_text(encoding="utf-8"))
            self.assertEqual(payload, {"locale": "en"})
            self.assertEqual(set_ui_locale("ru", root), "ru")
            self.assertEqual(get_ui_locale(root), "ru")

    def test_unsupported_locale_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):
                set_ui_locale("zh", Path(folder))

    def test_bridge_exposes_locale_getter_and_setter(self):
        bridge = IvanBridge(chat_provider=Mock())
        with patch("app.ivan_ai.main.get_ui_locale", return_value="en"):
            self.assertEqual(bridge.get_ui_locale(), "en")
        with patch("app.ivan_ai.main.set_ui_locale", return_value="ru") as setter:
            self.assertEqual(bridge.set_ui_locale("ru"), {"ok": True, "locale": "ru"})
            setter.assert_called_once_with("ru")

    def test_chat_policy_uses_latest_user_message_and_keeps_ui_separate(self):
        provider = Mock()
        provider.complete.return_value = "Hello"
        bridge = IvanBridge(chat_provider=provider)
        result = bridge.chat([
            {"role": "user", "content": "Привет"},
            {"role": "assistant", "content": "Здравствуйте"},
            {"role": "user", "content": "Hello again"},
        ])
        self.assertEqual(result, {"ok": True, "answer": "Hello"})
        sent = provider.complete.call_args.args[0]
        self.assertEqual(sent[-1], {"role": "user", "content": "Hello again"})
        self.assertEqual(sent[0]["role"], "system")
        self.assertEqual(sent[-1], {"role": "user", "content": "Hello again"})
        policy = sent[0]["content"]
        self.assertTrue(policy.startswith("Answer in English."))
        self.assertTrue(policy.startswith("Answer in English."))
        self.assertIn("Give a complete, well-reasoned answer", policy)


if __name__ == "__main__":
    unittest.main()
