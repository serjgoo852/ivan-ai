#!/usr/bin/env python3
"""Opt-in CPU-only Qwen3-TTS proof of concept; never imported by the app."""
from __future__ import annotations

import argparse
import json
import math
import os
import platform
import sys
import time
import wave
from pathlib import Path

MODEL_ID = "Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice"
SAMPLES = [
    ("ru", "Russian", "Здравствуйте. Давайте спокойно разберём этот вопрос и посмотрим, что можно сделать."),
    ("en", "English", "Hello. Let's take a careful look at this question and work through the available options."),
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("voice-poc-output"))
    parser.add_argument("--speaker", default="Ryan", help="Qwen CustomVoice speaker; verify language quality by listening")
    parser.add_argument("--threads", type=int, default=max(1, min(4, os.cpu_count() or 1)))
    args = parser.parse_args()
    if args.threads < 1:
        parser.error("--threads must be >= 1")

    try:
        import numpy as np
        import psutil
        import soundfile as sf
        import torch
        from qwen_tts import Qwen3TTSModel
    except ImportError as exc:
        print(f"Missing optional voice-POC dependency: {exc}. See tools/voice_poc/README.md", file=sys.stderr)
        return 2

    args.output.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(args.threads)
    process = psutil.Process()
    rss_before = process.memory_info().rss
    started = time.perf_counter()
    print(f"Loading {MODEL_ID} on CPU; this downloads model weights on first run.", flush=True)
    try:
        model = Qwen3TTSModel.from_pretrained(
            MODEL_ID,
            device_map="cpu",
            dtype=torch.float32,
        )
        load_seconds = time.perf_counter() - started
        peak_rss = max(rss_before, process.memory_info().rss)
        results = []
        for code, language, text in SAMPLES:
            gen_start = time.perf_counter()
            audio_list, sample_rate = model.generate_custom_voice(
                text=text,
                language=language,
                speaker=args.speaker,
            )
            generation_seconds = time.perf_counter() - gen_start
            if not audio_list:
                raise RuntimeError(f"No audio returned for {language}")
            audio = np.asarray(audio_list[0], dtype=np.float32).squeeze()
            if audio.ndim != 1 or audio.size == 0:
                raise RuntimeError(f"Unexpected audio shape for {language}: {audio.shape}")
            if not np.isfinite(audio).all():
                raise RuntimeError(f"Audio contains NaN/Inf for {language}")
            peak = float(np.max(np.abs(audio)))
            clipped = int(np.count_nonzero(np.abs(audio) >= 0.999))
            duration = float(audio.size / sample_rate)
            if duration <= 0 or peak == 0:
                raise RuntimeError(f"Empty or silent audio for {language}")
            out_file = args.output / f"qwen3_{code}.wav"
            sf.write(str(out_file), audio, int(sample_rate), subtype="PCM_16")
            # Re-open independently to verify the produced WAV container.
            with wave.open(str(out_file), "rb") as wav:
                wav_info = {
                    "channels": wav.getnchannels(),
                    "sample_rate": wav.getframerate(),
                    "frames": wav.getnframes(),
                    "sample_width_bytes": wav.getsampwidth(),
                }
            peak_rss = max(peak_rss, process.memory_info().rss)
            results.append({
                "language": language,
                "speaker": args.speaker,
                "file": out_file.name,
                "duration_seconds": round(duration, 3),
                "generation_seconds": round(generation_seconds, 3),
                "real_time_factor": round(generation_seconds / duration, 3),
                "peak_amplitude": round(peak, 6),
                "clipped_samples": clipped,
                "wav": wav_info,
            })
            print(f"{language}: {out_file} ({duration:.1f}s audio; {generation_seconds:.1f}s generation)", flush=True)

        report = {
            "model": MODEL_ID,
            "device": "cpu",
            "dtype": "float32",
            "speaker": args.speaker,
            "threads": args.threads,
            "python": sys.version,
            "platform": platform.platform(),
            "load_seconds": round(load_seconds, 3),
            "peak_rss_mb": round(peak_rss / (1024 * 1024), 1),
            "samples": results,
            "limitations": [
                "CI/host metrics do not predict performance on the user's ASUS laptop.",
                "Numeric WAV checks cannot judge naturalness, pronunciation, prosody, or listening comfort.",
                "No ASR, microphone capture, playback, or application integration is included.",
            ],
        }
        report_path = args.output / "report.json"
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Report: {report_path}")
        return 0
    except Exception as exc:
        print(f"Voice POC failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
