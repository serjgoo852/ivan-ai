"""End-to-end CI smoke for LocalLlamaServerProvider using a test-only server."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys


def main() -> None:
    root = Path.cwd().resolve()
    sys.path.insert(0, str(root))
    from app.ivan_ai.providers import LocalLlamaServerProvider

    runtime = root / "fake-server-dist" / "IvanFakeLocalServer" / "IvanFakeLocalServer.exe"
    model = root / "evidence" / "ci-placeholder.gguf"
    expected_hash = os.environ["IVAN_CI_MODEL_SHA256"]
    pid_file = root / "evidence" / "fake-server.pid"
    request_file = root / "evidence" / "fake-server-request.txt"

    os.environ["IVAN_FAKE_SERVER_PID_FILE"] = str(pid_file)
    os.environ["IVAN_FAKE_SERVER_REQUEST_FILE"] = str(request_file)

    processes: list[subprocess.Popen] = []

    def process_factory(*args, **kwargs):
        process = subprocess.Popen(*args, **kwargs)
        processes.append(process)
        return process

    provider = LocalLlamaServerProvider(
        runtime_exe=runtime,
        model_path=model,
        managed_root=root,
        model_sha256=expected_hash,
        context_size=2048,
        process_factory=process_factory,
    )
    try:
        answer = provider.complete([{"role": "user", "content": "GUI test 123"}])
        if answer != "Локальный тестовый сервер Ивана ответил.":
            raise RuntimeError(f"Unexpected local provider response: {answer!r}")
        if not request_file.is_file() or request_file.read_text(encoding="utf-8") != "GUI test 123":
            raise RuntimeError("The fake local server did not receive the expected user message.")
        if not processes:
            raise RuntimeError("Local provider did not create its server process.")
    finally:
        provider.close()

    process = processes[0]
    pid = process.pid
    if process.poll() is None:
        raise RuntimeError(f"Local server process {pid} remained alive after provider.close().")

    report = (
        "LocalLlamaServerProvider CI smoke: PASS\n"
        f"Server PID: {pid}\n"
        "Authenticated local chat: PASS\n"
        "Received request: GUI test 123\n"
        "Provider close terminated child process: PASS\n"
    )
    (root / "evidence" / "local-provider-smoke.txt").write_text(report, encoding="utf-8")
    print(report, end="")


if __name__ == "__main__":
    main()
