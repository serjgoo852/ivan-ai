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
    def test_required_ui_files_exist(self):
        for name in ("index.html", "styles.css", "app.js"):
            self.assertTrue((ROOT / "ui" / name).is_file(), name)

    def test_html_has_required_controls_and_assets(self):
        parser = InterfaceParser()
        parser.feed((ROOT / "ui" / "index.html").read_text(encoding="utf-8"))
        for required in ("conversation", "chatForm", "messageInput", "attachButton", "newChat"):
            self.assertIn(required, parser.ids)
        self.assertIn("app.js", parser.scripts)
        self.assertIn("styles.css", parser.styles)
        self.assertEqual(len(parser.ids), len(set(parser.ids)), "HTML element IDs must be unique")

    def test_attachment_button_has_accessible_paperclip_label(self):
        html = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="attachButton"', html)
        self.assertIn('aria-label="Прикрепить файл"', html)
        self.assertIn("Загрузка файлов пока не подключена", html)

    def test_ui_uses_clean_light_theme_and_sequential_messages(self):
        html = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")
        css = (ROOT / "ui" / "styles.css").read_text(encoding="utf-8")
        self.assertIn('content="light"', html)
        self.assertIn("background:#fff", css)
        self.assertIn("color:#111", css)
        self.assertIn(".message-row.assistant-row", css)
        self.assertIn('content:"Вы"', css)
        self.assertIn('content:"Иван"', css)
        self.assertIn("flex-direction:column", css)
        self.assertIn(".message-bubble,.assistant-row .message-bubble", css)

    def test_settings_and_conversation_spacing_are_comfortable(self):
        css = (ROOT / "ui" / "styles.css").read_text(encoding="utf-8")
        self.assertIn(".settings-panel{padding:28px 30px}", css)
        self.assertIn(".message-row:not(.assistant-row){margin-bottom:4px}", css)
        self.assertIn(".message-row.assistant-row{margin-bottom:16px}", css)
        self.assertIn(".message-row::before{margin-bottom:2px}", css)
        self.assertIn("@media(max-width:700px){.settings-panel{padding:18px}}", css)

    def test_ui_is_local_and_does_not_load_remote_assets(self):
        html = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("https://", html)
        self.assertNotIn("http://", html)


    def test_startup_splash_and_independent_collapsible_sidebars_exist(self):
        html = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")
        css = (ROOT / "ui" / "styles.css").read_text(encoding="utf-8")
        js = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
        for required in ("startupSplash", "leftSidebar", "characterPanel", "toggleLeftSidebar", "toggleRightSidebar"):
            self.assertIn(f'id="{required}"', html)
        self.assertIn('aria-controls="leftSidebar"', html)
        self.assertIn('aria-controls="characterPanel"', html)
        self.assertIn(".sidebar.is-collapsed", css)
        self.assertIn(".character-panel.is-collapsed", css)
        self.assertIn("@keyframes ivan-float", css)
        self.assertIn("PANEL_STATE_KEY", js)
        self.assertIn("savePanelState()", js)
        self.assertIn("dismissStartupSplash()", js)


if __name__ == "__main__":
    unittest.main()
