from html.parser import HTMLParser
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class InterfaceParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.scripts = []
        self.styles = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if tag == "script" and attrs.get("src"):
            self.scripts.append(attrs["src"])
        if tag == "link" and attrs.get("rel") == "stylesheet":
            self.styles.append(attrs.get("href"))


class InterfaceStructureTests(unittest.TestCase):
    def test_required_ui_files_and_static_mascot_exist(self):
        for name in ("index.html", "styles.css", "app.js"):
            self.assertTrue((ROOT / "ui" / name).is_file(), name)
        self.assertTrue((ROOT / "ui" / "assets" / "ivan-approved-mascot.webp").is_file())

    def test_html_has_required_controls_and_local_assets(self):
        parser = InterfaceParser()
        html = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")
        parser.feed(html)
        for required in ("startupSplash", "leftSidebar", "characterPanel", "conversation",
                         "chatForm", "messageInput", "attachButton", "newChat",
                         "chatHistory", "toggleLeftSidebar", "toggleRightSidebar"):
            self.assertIn(required, parser.ids)
        self.assertIn("app.js", parser.scripts)
        self.assertIn("styles.css", parser.styles)
        self.assertEqual(len(parser.ids), len(set(parser.ids)), "HTML IDs must be unique")
        self.assertIn('src="assets/ivan-approved-mascot.webp"', html)
        self.assertNotIn("https://", html)
        self.assertNotIn("http://", html)

    def test_attachment_button_is_honest_and_accessible(self):
        html = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="attachButton"', html)
        self.assertIn('aria-label="Прикрепить файл"', html)
        self.assertIn("Загрузка файлов пока не подключена", html)

    def test_approved_light_blue_visual_system_is_present(self):
        html = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")
        css = (ROOT / "ui" / "styles.css").read_text(encoding="utf-8")
        self.assertIn('content="light"', html)
        self.assertIn("--navy:#092b58", css)
        self.assertIn("linear-gradient", css)
        self.assertIn(".sidebar{", css)
        self.assertIn(".assistant-row .message-bubble", css)
        self.assertIn("border-radius:16px", css)
        self.assertIn("box-shadow:", css)
        self.assertIn(".composer-box{display:flex", css)

    def test_chat_and_character_panels_are_independently_collapsible(self):
        html = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")
        css = (ROOT / "ui" / "styles.css").read_text(encoding="utf-8")
        js = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
        for required in ('aria-controls="leftSidebar"', 'aria-controls="characterPanel"'):
            self.assertIn(required, html)
        self.assertIn(".sidebar.is-collapsed", css)
        self.assertIn(".character-panel.is-collapsed", css)
        self.assertIn("PANEL_STATE_KEY", js)
        self.assertIn("savePanelState()", js)
        self.assertIn("dismissStartupSplash()", js)

    def test_character_is_static_and_voice_controls_are_disabled(self):
        html = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")
        js = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
        self.assertIn('alt="Статичный образ Ивана"', html)
        self.assertIn('class="icon-button voice-placeholder" type="button" disabled', html)
        self.assertNotIn("get_speech_capabilities", js)
        self.assertNotIn("set_voice_settings", js)
        self.assertNotIn("loadVoiceSettings", js)

    def test_responsive_layout_and_reduced_motion_are_present(self):
        css = (ROOT / "ui" / "styles.css").read_text(encoding="utf-8")
        self.assertIn("min-width:320px", css)
        self.assertIn("@media(max-width:780px)", css)
        self.assertIn("@media(max-width:520px)", css)
        self.assertIn("@media(prefers-reduced-motion:reduce)", css)


if __name__ == "__main__":
    unittest.main()
