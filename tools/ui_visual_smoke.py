from __future__ import annotations

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
UI_DIR = ROOT / "ui"
OUTPUT = ROOT / "dist" / "ui-screenshots"


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(
        ("127.0.0.1", 0),
        partial(QuietHandler, directory=str(UI_DIR)),
    )
    Thread(target=server.serve_forever, daemon=True).start()
    errors: list[str] = []

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1534, "height": 864}, device_scale_factor=1)
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.add_init_script("""
                (() => {
                  const nativeSetTimeout = window.setTimeout.bind(window);
                  window.setTimeout = (callback, delay, ...args) =>
                    nativeSetTimeout(callback, delay === 1700 ? 60000 : delay, ...args);
                })();
            """)
            page.goto(f"http://127.0.0.1:{server.server_port}/index.html", wait_until="domcontentloaded")
            page.locator(".splash-window").wait_for()
            image_ok = page.locator(".splash-illustration img").evaluate(
                "image => image.complete && image.naturalWidth > 0"
            )
            if not image_ok:
                raise AssertionError("Approved local mascot image did not load on the startup splash")
            page.screenshot(path=str(OUTPUT / "01-startup-splash.png"), full_page=True)

            page.locator("#startupSplash").evaluate("element => element.remove()")
            page.locator(".empty-state").wait_for()
            if page.locator(".voice-placeholder:not([disabled])").count():
                raise AssertionError("Voice controls must remain disabled in the UI-only build")
            page.screenshot(path=str(OUTPUT / "02-clean-chat.png"), full_page=True)

            page.locator("#toggleRightSidebar").click()
            page.wait_for_function(
                "parseFloat(getComputedStyle(document.getElementById('characterPanel')).width) > 100"
            )
            if not page.locator("#characterPanel img").evaluate(
                "image => image.complete && image.naturalWidth > 0"
            ):
                raise AssertionError("Static character image did not load in the optional right panel")
            page.screenshot(path=str(OUTPUT / "03-chat-with-static-character.png"), full_page=True)

            page.locator("#toggleRightSidebar").click()
            page.wait_for_function(
                "parseFloat(getComputedStyle(document.getElementById('characterPanel')).width) === 0"
            )
            page.locator("#toggleLeftSidebar").click()
            page.wait_for_function(
                "parseFloat(getComputedStyle(document.getElementById('leftSidebar')).width) === 0"
            )
            page.screenshot(path=str(OUTPUT / "04-both-panels-collapsed.png"), full_page=True)

            page.locator("#toggleLeftSidebar").click()
            page.locator('[data-panel="settings"]').click()
            if page.locator(".voice-settings").count():
                raise AssertionError("Speech module settings must not be present")
            page.locator('[data-panel="tools"]').click()
            page.locator(".demo-feature-card").first.wait_for()
            page.locator(".demo-action").first.click()
            page.locator("#demoDialog[open]").wait_for()
            page.screenshot(path=str(OUTPUT / "05-tools-demo-dialog.png"), full_page=True)
            page.locator(".demo-dialog .demo-action").click()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()

    if errors:
        raise AssertionError("Browser JavaScript errors: " + " | ".join(errors))
    expected = (
        "01-startup-splash.png",
        "02-clean-chat.png",
        "03-chat-with-static-character.png",
        "04-both-panels-collapsed.png",
        "05-tools-demo-dialog.png",
    )
    missing = [name for name in expected if not (OUTPUT / name).is_file()]
    if missing:
        raise AssertionError("Missing visual smoke screenshots: " + ", ".join(missing))
    print("PASS: splash, clean chat, optional static character, independent sidebar collapse, and demo dialog.")
    print("Screenshots: " + str(OUTPUT))


if __name__ == "__main__":
    main()
