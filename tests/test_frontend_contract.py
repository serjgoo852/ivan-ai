from html.parser import HTMLParser
from pathlib import Path
import ast
import json
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ContractParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.elements = []
        self.ids = set()
        self.nav_panels = set()
        self.external_urls = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.elements.append((tag, attrs))
        if attrs.get("id"):
            self.ids.add(attrs["id"])
        if attrs.get("data-panel"):
            self.nav_panels.add(attrs["data-panel"])
        for key in ("src", "href"):
            value = attrs.get(key, "")
            if value.startswith(("http://", "https://")):
                self.external_urls.append(value)


class FrontendContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")
        cls.css = (ROOT / "ui" / "styles.css").read_text(encoding="utf-8")
        cls.js = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
        cls.parser = ContractParser()
        cls.parser.feed(cls.html)

    def test_primary_navigation_contract(self):
        self.assertTrue({"chats", "plugins", "tools", "settings"} <= self.parser.nav_panels)
        self.assertTrue({"conversation", "chatForm", "messageInput", "attachButton", "newChat", "chatHistory", "topTitle"} <= self.parser.ids)

    def test_accessibility_basics(self):
        self.assertIn('aria-live="polite"', self.html)
        self.assertIn('aria-label="Сообщение"', self.html)
        self.assertIn('aria-label="Прикрепить файл"', self.html)
        self.assertIn('aria-label="Отправить"', self.html)

    def test_attachment_control_is_honest_and_not_a_fake_upload(self):
        attach = next(attrs for tag, attrs in self.parser.elements if attrs.get("id") == "attachButton")
        self.assertEqual(attach.get("type"), "button")
        self.assertIn("Загрузка файлов пока не подключена", attach.get("title", ""))
        self.assertIn("<svg", self.html)
        self.assertNotIn("micButton", self.html)
        self.assertNotIn('$("micButton")', self.js)

    def test_assets_are_local_and_present(self):
        self.assertFalse(self.parser.external_urls)
        self.assertTrue((ROOT / "ui" / "styles.css").is_file())
        self.assertTrue((ROOT / "ui" / "app.js").is_file())
        self.assertTrue((ROOT / "ui" / "assets" / "ivan-approved-mascot.webp").is_file())
        self.assertIn('src="assets/ivan-approved-mascot.webp"', self.html)
        self.assertIn('href="styles.css"', self.html)
        self.assertIn('src="app.js"', self.html)

    def test_responsive_layout_contract(self):
        self.assertIn("@media(max-width:780px)", self.css)
        self.assertIn("@media(max-width:520px)", self.css)
        self.assertIn("min-width:320px", self.css)
        self.assertIn("height:100vh", self.css)

    def test_chat_messages_stack_vertically_in_one_conversation(self):
        self.assertIn(
            ".conversation{flex:1;min-height:0;display:flex;flex-direction:column;justify-content:flex-start;align-items:stretch",
            self.css,
        )
        self.assertIn(
            ".message-row{width:min(820px,100%);margin:0 auto 17px;display:flex;justify-content:flex-start;align-items:flex-start;flex:0 0 auto}",
            self.css,
        )
        self.assertNotIn("justify-content:flex-end", self.css.split(".message-row{", 1)[1].split("}", 1)[0])
        self.assertIn(".assistant-row{justify-content:flex-start;gap:10px}", self.css)
        self.assertIn('id="conversation"', self.html)
        self.assertIn('row.className = "message-row"', self.js)
        self.assertIn('" assistant-row" : ""', self.js)

    def test_settings_show_actual_provider_status(self):
        self.assertIn("Подключение ИИ определяется текущей конфигурацией", self.js)
        self.assertIn("status?.mode", self.js)
        self.assertIn("status?.model", self.js)
        self.assertNotIn("Настоящая модель, голос и сетевые подключения пока не активированы", self.js)
        self.assertNotIn("Локальная модель не установлена; автоматической загрузки и облачного переключения нет.", self.js)

    def test_successful_chat_restores_actual_provider_status(self):
        self.assertIn("if (result?.ok) refreshBridgeStatus();", self.js)
        self.assertNotIn('setStatus(result?.ok ? "ИИ подключён" : "ИИ не настроен");', self.js)

    def test_speech_module_is_not_part_of_the_visual_prototype(self):
        self.assertIn('class="icon-button voice-placeholder" type="button" disabled', self.html)
        self.assertIn("Голосовой модуль не входит в эту версию", self.html)
        self.assertNotIn('t("Голос и речь")', self.js)
        self.assertNotIn("api.get_speech_capabilities()", self.js)
        self.assertNotIn("api.get_voice_settings()", self.js)
        self.assertNotIn("api.set_voice_settings(updated)", self.js)
        self.assertNotIn("loadVoiceSettings", self.js)

    def test_settings_controls_have_accessible_labels_and_status_regions(self):
        for phrase in (
            'localeLabel.htmlFor="uiLocaleSelect"',
            'localeSelect.id="uiLocaleSelect"',
            'modelStatus.setAttribute("aria-live", "polite")',
            'modelProgress.setAttribute("aria-label", t("Загрузка модели…"))',
        ):
            self.assertIn(phrase, self.js)

    def test_model_settings_keep_action_feedback_across_catalog_polling(self):
        for phrase in (
            'let modelActionMessage = "";',
            'if (download.state !== lastDownloadState)',
            'modelStatus.textContent = modelActionMessage || t(download.message || "Загрузки нет.")',
            'Не удалось запустить загрузку модели.',
            'Не удалось изменить выбранную модель.',
            'Не удалось удалить файл модели.',
        ):
            self.assertIn(phrase, self.js)
        self.assertIn(".settings-panel{width:min(760px,100%);padding:24px}", self.css)

    def test_chat_interaction_contract(self):
        for token in ('addEventListener("submit"', 'input.value.trim()', 'safeText(bubble, text)', '$("newChat").addEventListener("click"', 'ivan-ai.chat-state.v1', 'renderHistory()', 'initialize_chat_state_json', 'api.save_chat_state(snapshot)'):
            self.assertIn(token, self.js)
        self.assertIn("const SQLITE_HISTORY_ENABLED = false;", self.js)
        self.assertIn("if (!SQLITE_HISTORY_ENABLED)", self.js)
        self.assertIn("localStorage.setItem(STORAGE_KEY, JSON.stringify(state))", self.js)

    def test_sqlite_history_startup_barrier_and_serialized_writes(self):
        self.assertIn("let historyReady = false;", self.js)
        self.assertIn("async function initializeHistory()", self.js)
        self.assertIn("if (!SQLITE_HISTORY_ENABLED || historyInitializing", self.js)
        self.assertIn("function initializeLegacyHistory()", self.js)
        self.assertIn("if (!historyReady) return;", self.js)
        self.assertIn("let historySaveQueue = Promise.resolve();", self.js)
        self.assertIn("historySaveQueue.then(async () =>", self.js)
        self.assertIn("if (!result?.ok || !result.state || !Array.isArray(result.state.chats))", self.js)
        self.assertIn("showHistoryError(error?.message", self.js)
        self.assertIn("initializeHistory();", self.js)

    def test_grade_three_exam_fixture_has_31_distinct_questions_and_books_regression(self):
        fixture = json.loads((ROOT / "tests" / "fixtures" / "grade3_exam_31.json").read_text(encoding="utf-8"))
        self.assertEqual(len(fixture), 31)
        self.assertEqual(len({item["Name"] for item in fixture}), 31)
        self.assertIn("книгами", fixture[30]["Name"])
        self.assertIn("4", fixture[30]["Expected"])
        self.assertIn("3 книги", fixture[30]["Prompt"])

    def test_enter_submits_shift_enter_inserts_newline_and_ime_is_preserved(self):
        self.assertIn('input.addEventListener("keydown"', self.js)
        self.assertIn('event.key !== "Enter" || event.shiftKey || event.isComposing', self.js)
        self.assertIn("form.requestSubmit(sendButton)", self.js)
        self.assertIn("input.focus();", self.js)

    def test_real_model_recorder_validates_complete_multiline_answers(self):
        recorder = (ROOT / "tools" / "real_model_gui_recording.ps1").read_text(encoding="utf-8")
        main = (ROOT / "app" / "ivan_ai" / "main.py").read_text(encoding="utf-8")
        self.assertIn("IvanBridge.chat CI answer JSON: ", main)
        self.assertIn("json.dumps(str(answer), ensure_ascii=False)", main)
        self.assertIn("IvanBridge.chat CI answer JSON: (.+)", recorder)
        self.assertIn("ConvertFrom-Json -InputObject", recorder)
        self.assertNotIn('IvanBridge.chat CI answer: (.*)', recorder)

    def test_keyboard_submission_does_not_depend_on_screen_coordinates(self):
        recorder = (ROOT / "tools" / "real_model_gui_recording.ps1").read_text(encoding="utf-8")
        self.assertNotIn("[IvanRealModelWindow]::mouse_event", recorder)
        self.assertNotIn("[IvanRealModelWindow]::SetCursorPos", recorder)
        self.assertIn('SendWait("{ENTER}")', recorder)

    def test_chat_submission_prevents_overlapping_requests_and_restores_send_state(self):
        self.assertIn("let chatRequestInFlight = false;", self.js)
        self.assertIn("if (chatRequestInFlight) return;", self.js)
        self.assertIn("chatRequestInFlight = true;", self.js)
        self.assertIn("if (sendButton) sendButton.disabled = true;", self.js)
        self.assertIn("} finally {\n      chatRequestInFlight = false;", self.js)
        self.assertIn("if (sendButton) sendButton.disabled = !bridgeReady;", self.js)

    def test_interrupted_pending_messages_are_recovered_on_restart(self):
        self.assertIn("if (message.pending)", self.js)
        self.assertIn("message.pending = false;", self.js)
        self.assertIn("Запрос не был завершён. Отправьте сообщение повторно.", self.js)
        self.assertIn("if (recoveredPendingMessages)", self.js)

    def test_chat_response_does_not_replace_another_active_panel(self):
        self.assertIn("if (document.querySelector('.nav-item[data-panel=\"chats\"].active')) renderChat();", self.js)

    def test_deleting_history_item_preserves_non_chat_panel(self):
        self.assertIn("persist(); renderHistory(); if (document.querySelector(", self.js)

    def test_desktop_host_is_valid_python_and_points_to_local_ui(self):
        source = (ROOT / "app" / "ivan_ai" / "main.py").read_text(encoding="utf-8")
        ast.parse(source)
        self.assertIn(' / "ui" / "index.html"', source)
        self.assertIn("webview.create_window", source)

    def test_javascript_avoids_array_at_for_older_webviews(self):
        self.assertNotIn(".at(", self.js)

    def test_ru_en_locale_selector_and_persistence_contract(self):
        self.assertIn("function applyLocale(locale)", self.js)
        self.assertIn("function loadLocale()", self.js)
        self.assertIn("get_ui_locale", self.js)
        self.assertIn("set_ui_locale", self.js)
        self.assertIn('["ru","Русский"]', self.js)
        self.assertIn('["en","Английский"]', self.js)
        self.assertIn("Interface language", self.js)
        self.assertIn('document.documentElement.lang = uiLocale', self.js)


    def test_english_hardware_diagnostics_translate_labels_and_dynamic_status(self):
        for phrase in (
            '"ОС: ":"OS: "',
            '"Архитектура: ":"Architecture: "',
            '"Логических процессоров: ":"Logical processors: "',
            '"ОЗУ: ":"RAM: "',
            '"Свободно на диске: ":"Free disk space: "',
            '"Видеокарта: ":"Graphics card: "',
            '"Графические адаптеры: ":"Graphics adapters: "',
            '"Инструкции CPU: ":"CPU instructions: "',
            '"Состояние ИИ: ":"AI status: "',
            't("ОС: ") +',
            't("Автоматическая загрузка модели и самопроизвольное переключение режима не выполняются.")',
            '"Подготовка загрузки…":"Preparing download…"',
            '"Модель загружена и проверена SHA-256.":"Model downloaded and SHA-256 verified."',
            't(download.message)',
            't(result?.error ||',
        ):
            self.assertIn(phrase, self.js)

    def test_response_language_policy_remains_separate_from_ui_locale(self):
        localization = (ROOT / "app" / "ivan_ai" / "localization.py").read_text(encoding="utf-8")
        self.assertIn("SUPPORTED_UI_LOCALES", localization)
        self.assertIn("get_ui_locale", self.js)
        self.assertIn("set_ui_locale", self.js)
        main = (ROOT / "app" / "ivan_ai" / "main.py").read_text(encoding="utf-8")
        self.assertIn(
            '"Отвечай на языке последнего сообщения пользователя, "',
            main,
        )
        self.assertIn('"если пользователь явно не попросил другой язык."', main)


    def test_english_dynamic_model_and_confirmation_strings_are_translated(self):
        for phrase in (
            '"Модель: ":"Model: "',
            '"Удалить диалог":"Delete chat"',
            '"Загрузить ":"Download "',
            '"?\\\\nРазмер: ":"?\\\\nSize: "',
            '"\\\\nЛицензия: ":"\\\\nLicense: "',
            '"\\\\nИсточник: ":"\\\\nSource: "',
            '"Удалить файл модели ":"Delete model file "',
            '"Не удалось запустить загрузку модели.":"Could not start the model download."',
            '"Не удалось изменить выбранную модель.":"Could not change the selected model."',
            '"Не удалось удалить файл модели.":"Could not remove the model file."',
            '"Не удалось остановить загрузку.":"Could not stop the model download."',
            't(result?.error ||',
            'remove.setAttribute("aria-label", t("Удалить диалог"))',
        ):
            self.assertIn(phrase, self.js)


    def test_approved_panel_and_splash_behavior_contract(self):
        for element_id in ("startupSplash", "leftSidebar", "characterPanel", "toggleLeftSidebar", "toggleRightSidebar"):
            self.assertIn(f'id="{element_id}"', self.html)
        self.assertIn('aria-controls="leftSidebar"', self.html)
        self.assertIn('aria-controls="characterPanel"', self.html)
        self.assertIn("PANEL_STATE_KEY", self.js)
        self.assertIn("leftCollapsed", self.js)
        self.assertIn("rightCollapsed", self.js)
        self.assertIn("savePanelState()", self.js)
        self.assertIn("window.setTimeout(dismissStartupSplash, 1700)", self.js)
        self.assertIn("conversation.innerHTML = welcomeMarkup();", self.js)
        self.assertIn("empty-state", self.js)
        self.assertIn(".sidebar.is-collapsed", self.css)
        self.assertIn(".character-panel.is-collapsed", self.css)
        self.assertIn("@media(prefers-reduced-motion:reduce)", self.css)


    def test_demo_plugin_tool_and_attachment_controls_are_interactive_and_honest(self):
        for phrase in (
            'function showDemoDialog(titleText, bodyText)',
            'dialog.showModal()',
            'button.addEventListener("click", () => showDemoDialog(dialogTitle, detail))',
            'name === "plugins" || name === "tools"',
            'attachButton")?.addEventListener("click"',
            'Демонстрационный режим — реальные действия пока не подключены.',
            'Прикрепление файлов',
        ):
            self.assertIn(phrase, self.js)
        self.assertIn(".demo-card-grid", self.css)
        self.assertIn(".demo-dialog::backdrop", self.css)
        self.assertIn('"Каталог плагинов":"Plugin catalog"', self.js)


if __name__ == "__main__":
    unittest.main()
