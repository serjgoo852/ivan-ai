"""Minimal desktop host for the Ivan AI interface."""
from pathlib import Path
import sys

import webview


# PyInstaller extracts bundled resources into _MEIPASS; source runs use repo root.
APP_ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
UI_FILE = APP_ROOT / "ui" / "index.html"


class IvanBridge:
    def app_status(self) -> dict[str, str]:
        return {
            "name": "Иван",
            "version": "0.1.0",
            "mode": "Основа приложения",
            "message": "Я пока только начинаю. Новые возможности будут подключаться постепенно.",
        }


def main() -> None:
    if not UI_FILE.is_file():
        raise FileNotFoundError(f"Interface file not found: {UI_FILE}")
    webview.create_window(
        "Иван",
        UI_FILE.as_uri(),
        js_api=IvanBridge(),
        width=1180,
        height=780,
        min_size=(760, 560),
        background_color="#17191f",
    )
    webview.start(debug=False)


if __name__ == "__main__":
    main()
