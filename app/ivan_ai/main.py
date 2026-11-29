"""Minimal desktop host and secure bridge for Ivan AI."""
from pathlib import Path
from dataclasses import asdict
import sys

from .hardware import detect_hardware

import webview
from .providers import ChatProviderError, OpenAICompatibleChatProvider

APP_ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
UI_FILE = APP_ROOT / "ui" / "index.html"


class IvanBridge:
    def __init__(self):
        self.chat_provider = OpenAICompatibleChatProvider()

    def app_status(self) -> dict[str, object]:
        config = self.chat_provider.configuration()
        hardware = detect_hardware()
        hardware_data = asdict(hardware)
        hardware_data["cpu_features"] = sorted(hardware.cpu_features) if hardware.cpu_features is not None else None
        return {
            "name": "Иван",
            "hardware": hardware_data,
            "version": "0.2.0",
            "mode": "ИИ подключён" if config["configured"] else "Ожидает настройки ИИ",
            "chat_configured": config["configured"],
            "model": config["model"],
            "message": "Готов к диалогу" if config["configured"] else
                "Укажите настройки совместимого ИИ-сервера в окружении Windows.",
        }

    def chat(self, messages: list[dict[str, str]]) -> dict[str, object]:
        try:
            answer = self.chat_provider.complete(messages)
            return {"ok": True, "answer": answer}
        except ChatProviderError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            return {"ok": False, "error": "Внутренняя ошибка Ивана. Подробности не записаны в чат."}


def main() -> None:
    if not UI_FILE.is_file():
        raise FileNotFoundError(f"Interface file not found: {UI_FILE}")
    webview.create_window(
        "Иван", UI_FILE.as_uri(), js_api=IvanBridge(),
        width=1180, height=780, min_size=(760, 560),
        background_color="#17191f",
    )
    webview.start(debug=False)


if __name__ == "__main__":
    main()
