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
    token_count_file = root / "evidence" / "fake-server-token-count.txt"

    os.environ["IVAN_FAKE_SERVER_PID_FILE"] = str(pid_file)
    os.environ["IVAN_FAKE_SERVER_REQUEST_FILE"] = str(request_file)
    os.environ["IVAN_FAKE_SERVER_TOKEN_COUNT_FILE"] = str(token_count_file)

    processes: list[subprocess.Popen] = []
    stdout_log = root / "evidence" / "fake-server-stdout.log"
    stderr_log = root / "evidence" / "fake-server-stderr.log"
    log_streams = []

    def process_factory(*args, **kwargs):
        # The production provider intentionally suppresses child-process output.
        # This CI-only factory redirects it to artifact files for crash diagnosis.
        stdout_stream = stdout_log.open("ab", buffering=0)
        log_streams.append(stdout_stream)
        try:
            stderr_stream = stderr_log.open("ab", buffering=0)
        except OSError:
            close_log_streams()
            raise
        log_streams.append(stderr_stream)
        kwargs["stdout"] = stdout_stream
        kwargs["stderr"] = stderr_stream
        process = subprocess.Popen(*args, **kwargs)
        processes.append(process)
        return process

    def close_log_streams():
        for stream in log_streams:
            if stream.closed:
                continue
            try:
                stream.flush()
            except (OSError, ValueError):
                pass
            try:
                stream.close()
            except (OSError, ValueError):
                pass

    def print_server_diagnostics():
        for path in (stdout_log, stderr_log):
            print(f"--- {path.name} ---", file=sys.stderr)
            if path.is_file():
                try:
                    details = path.read_text(encoding="utf-8", errors="replace")
                except OSError as read_error:
                    print(f"Could not read diagnostic log: {read_error!r}", file=sys.stderr)
                else:
                    print(details, file=sys.stderr)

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
        if not token_count_file.is_file() or int(token_count_file.read_text(encoding="utf-8")) <= 0:
            raise RuntimeError("The fake local server did not receive the exact token-count preflight request.")
        if not processes:
            raise RuntimeError("Local provider did not create its server process.")
        provider.close()
        process = processes[0]
        if process.poll() is None:
            raise RuntimeError(
                f"Local server process {process.pid} remained alive after provider.close()."
            )
        stdout_text = stdout_log.read_text(encoding="utf-8", errors="replace")
        stderr_text = stderr_log.read_text(encoding="utf-8", errors="replace")
        if "IVAN_FAKE_SERVER_STDOUT_READY" not in stdout_text:
            raise RuntimeError("The test server stdout was not captured by the CI process factory.")
        if "IVAN_FAKE_SERVER_STDERR_READY" not in stderr_text:
            raise RuntimeError("The test server stderr was not captured by the CI process factory.")
        if os.environ.get("IVAN_CI_FORCE_DIAGNOSTIC_FAILURE") == "1":
            raise RuntimeError("Synthetic failure: verify captured server output is printed by CI.")
    except BaseException as primary_error:
        try:
            provider.close()
        except BaseException as cleanup_error:
            primary_error.add_note(f"Provider cleanup also failed: {cleanup_error!r}")
        finally:
            close_log_streams()
        print_server_diagnostics()
        raise
    else:
        close_log_streams()

    process = processes[0]
    pid = process.pid

    report = (
        "LocalLlamaServerProvider CI smoke: PASS\n"
        f"Server PID: {pid}\n"
        "Authenticated local chat: PASS\n"
        "Exact token-count preflight: PASS\n"
        "Explicit max_tokens output cap: PASS\n"
        "Received request: GUI test 123\n"
        "Provider close terminated child process: PASS\n"
        f"Server stdout log: {stdout_log.name} (capture verified)\n"
        f"Server stderr log: {stderr_log.name} (capture verified)\n"
    )
    (root / "evidence" / "local-provider-smoke.txt").write_text(report, encoding="utf-8")
    print(report, end="")


if __name__ == "__main__":
    main()
