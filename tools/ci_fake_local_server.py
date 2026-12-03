"""CI-only local chat server used to verify packaged desktop shutdown.

This is a test fixture, not a production model runtime. It accepts the same
minimal llama-server arguments used by LocalLlamaServerProvider and serves
only authenticated requests on IPv4 loopback.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--model", required=True)
    parser.add_argument("--host", required=True)
    parser.add_argument("--port", required=True, type=int)
    parser.add_argument("--api-key", required=True)
    parser.add_argument("--ctx-size")
    parser.add_argument("--n-gpu-layers")
    parser.add_argument("--reasoning")
    args, _ = parser.parse_known_args()

    if args.host != "127.0.0.1":
        raise SystemExit("CI fake server must bind to 127.0.0.1")

    pid_path = os.environ.get("IVAN_FAKE_SERVER_PID_FILE")
    if pid_path:
        target = Path(pid_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(str(os.getpid()), encoding="utf-8")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, _format: str, *_args) -> None:
            return

        def _send(self, status: int, payload: dict[str, object]) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path == "/health":
                self._send(200, {"status": "ok"})
            else:
                self._send(404, {"error": "not found"})

        def do_POST(self) -> None:
            if self.path not in (
                "/v1/chat/completions/input_tokens",
                "/v1/chat/completions",
            ):
                self._send(404, {"error": "not found"})
                return
            if self.headers.get("Authorization") != f"Bearer {args.api_key}":
                self._send(401, {"error": "unauthorized"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                request = json.loads(self.rfile.read(length).decode("utf-8"))
            except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
                self._send(400, {"error": "bad request"})
                return

            messages = request.get("messages", [])
            if not isinstance(messages, list):
                self._send(400, {"error": "messages must be a list"})
                return
            if request.get("max_tokens") != 512:
                self._send(400, {"error": "explicit max_tokens=512 is required"})
                return

            if self.path.endswith("/input_tokens"):
                # Deterministic fixture count: enough to exercise the exact
                # preflight contract; real tokenizer accuracy is tested by the
                # separate Qwen3 Local Model Smoke workflow.
                input_tokens = sum(
                    max(1, len(str(item.get("content", "")).split())) + 4
                    for item in messages
                )
                count_path = os.environ.get("IVAN_FAKE_SERVER_TOKEN_COUNT_FILE")
                if count_path:
                    target = Path(count_path)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(str(input_tokens), encoding="utf-8")
                self._send(200, {"input_tokens": input_tokens})
                return

            last_user = next(
                (item.get("content", "") for item in reversed(messages)
                 if item.get("role") == "user"),
                "",
            )
            request_path = os.environ.get("IVAN_FAKE_SERVER_REQUEST_FILE")
            if request_path:
                target = Path(request_path)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(str(last_user), encoding="utf-8")

            self._send(200, {
                "choices": [{
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": "Локальный тестовый сервер Ивана ответил.",
                    },
                    "finish_reason": "stop",
                }]
            })

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    server.daemon_threads = True
    # Stable markers prove that the CI-only process factory captures both pipes.
    print("IVAN_FAKE_SERVER_STDOUT_READY", flush=True)
    print("IVAN_FAKE_SERVER_STDERR_READY", file=sys.stderr, flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
