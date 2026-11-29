"""Real llama-server integration smoke test for the pinned Windows CI workflow."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.ivan_ai.providers import LocalLlamaServerProvider  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runtime", required=True, type=Path)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--managed-root", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()

    provider = LocalLlamaServerProvider(
        runtime_exe=args.runtime,
        model_path=args.model,
        managed_root=args.managed_root,
        model_sha256=args.sha256,
        context_size=2048,
        startup_timeout=240,
    )
    try:
        answer = provider.complete([
            {"role": "user", "content": "Ответь строго одним числом: сколько будет 6 умножить на 7?"}
        ])
        if "42" not in answer:
            raise RuntimeError(f"Local provider returned an unexpected answer: {answer!r}")
        if not provider.status().available:
            raise RuntimeError("Provider did not report a running local server after completion")
        print("PASS: LocalLlamaServerProvider started llama-server and completed an authenticated local chat request.")
        print("PASS: provider status reports the server running.")
    finally:
        provider.close()
    if provider.status().available:
        raise RuntimeError("Provider still reports a running process after close()")
    print("PASS: LocalLlamaServerProvider closed the server process.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
