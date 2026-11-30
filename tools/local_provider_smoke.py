"""Real llama-server integration smoke test for the pinned Windows CI workflow."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# GitHub Windows runners may default to cp1252; Russian model output must remain printable.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

from app.ivan_ai.providers import LocalLlamaServerProvider  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runtime", required=True, type=Path)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--managed-root", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument(
        "--transcript",
        type=Path,
        default=Path("provider-conversation-smoke.json"),
    )
    args = parser.parse_args()

    provider = LocalLlamaServerProvider(
        runtime_exe=args.runtime,
        model_path=args.model,
        managed_root=args.managed_root,
        model_sha256=args.sha256,
        context_size=2048,
        startup_timeout=240,
    )
    transcript: list[dict[str, object]] = []
    try:
        arithmetic_messages = [
            {"role": "user", "content": "Ответь строго одним числом: сколько будет 6 умножить на 7?"}
        ]
        arithmetic_answer = provider.complete(arithmetic_messages)
        if "42" not in arithmetic_answer:
            raise RuntimeError(
                f"Local provider returned an unexpected arithmetic answer: {arithmetic_answer!r}"
            )
        transcript.append({
            "case": "arithmetic",
            "messages": arithmetic_messages,
            "assistant": arithmetic_answer,
        })
        if not provider.status().available:
            raise RuntimeError("Provider did not report a running local server after completion")
        print("PASS: LocalLlamaServerProvider started llama-server and completed an authenticated local chat request.")
        print(f"Arithmetic response: {arithmetic_answer}")

        # Reproduce the exact arithmetic prompt used by the packaged GUI.
        # Sweep sampling temperatures against the same running, authenticated local server.
        from urllib.request import Request, urlopen

        gui_messages = [
            {
                "role": "system",
                "content": (
                    "Reply in the language used in the user's latest message, "
                    "unless the user explicitly requests another language. "
                    "The application interface language is independent and must "
                    "not determine the reply language. Never change application "
                    "language settings because of a message."
                ),
            },
            {
                "role": "user",
                "content": "Ответь только числом: сколько будет 17 + 25?",
            },
        ]
        low_temperature_passes = 0
        for temperature in (0.0, 0.2, 0.7):
            for repetition in range(1, 4):
                payload = json.dumps({
                    "model": "local-model",
                    "messages": gui_messages,
                    "temperature": temperature,
                    "max_tokens": 48,
                }).encode("utf-8")
                request = Request(
                    provider._base_url + "/v1/chat/completions",
                    data=payload,
                    headers={
                        "Content-Type": "application/json",
                        "Authorization": "Bearer " + provider._api_key,
                    },
                    method="POST",
                )
                with urlopen(request, timeout=120) as response:
                    result = json.loads(response.read().decode("utf-8"))
                answer = str(result["choices"][0]["message"]["content"]).strip()
                passed = "42" in answer and "32" not in answer
                if temperature == 0.0 and passed:
                    low_temperature_passes += 1
                transcript.append({
                    "case": "gui_arithmetic_temperature_probe",
                    "temperature": temperature,
                    "repetition": repetition,
                    "messages": gui_messages,
                    "assistant": answer,
                    "expected_42": passed,
                })
                print(
                    f"GUI arithmetic probe temperature={temperature}, "
                    f"run={repetition}: {'PASS' if passed else 'MISMATCH'}; "
                    f"answer={answer!r}"
                )
        if low_temperature_passes != 3:
            raise RuntimeError(
                "The exact GUI arithmetic prompt did not return 42 in all "
                f"three temperature=0 runs ({low_temperature_passes}/3)."
            )
        print("PASS: exact packaged-GUI arithmetic prompt returned 42 in 3/3 temperature=0 runs.")

        conversation = [
            {
                "role": "user",
                "content": "Запомни кодовое слово этой беседы: БЕРЁЗА. Ответь только словом ПРИНЯТО.",
            }
        ]
        acknowledgement = provider.complete(conversation)
        if "ПРИНЯТО" not in acknowledgement.upper():
            raise RuntimeError(
                f"Model did not acknowledge the conversation fact: {acknowledgement!r}"
            )
        transcript.append({
            "case": "conversation_memory_acknowledgement",
            "messages": list(conversation),
            "assistant": acknowledgement,
        })

        conversation.append({"role": "assistant", "content": acknowledgement})
        conversation.append({
            "role": "user",
            "content": "Какое кодовое слово я назвал? Ответь только одним словом.",
        })
        recalled = provider.complete(conversation)
        if "БЕРЁЗА" not in recalled.upper():
            raise RuntimeError(
                f"Model did not retain the fact across turns: {recalled!r}"
            )
        transcript.append({
            "case": "conversation_memory_recall",
            "messages": list(conversation),
            "assistant": recalled,
        })
        print("PASS: two-turn Russian conversation retained and recalled the user-provided code word.")
        print(f"Conversation recall response: {recalled}")

        args.transcript.parent.mkdir(parents=True, exist_ok=True)
        args.transcript.write_text(
            json.dumps(transcript, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"PASS: secret-free conversation transcript saved to {args.transcript}.")
    finally:
        provider.close()
    if provider.status().available:
        raise RuntimeError("LocalLlamaServerProvider still reports a running process after close()")
    print("PASS: LocalLlamaServerProvider closed the server process.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
