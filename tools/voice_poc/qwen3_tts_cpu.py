#!/usr/bin/env python3
"""Opt-in CPU-only Qwen3-TTS proof of concept; never imported by the app."""
from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time
import wave
from pathlib import Path

MODEL_ID = "Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice"


def peak_memory_bytes(process):
    """Return the process high-water memory where the OS exposes it."""
    info = process.memory_info()
    if sys.platform == "win32":
        peak = getattr(info, "peak_wset", None)
        if peak is not None:
            return int(peak), "windows_peak_working_set"
    try:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        # macOS reports bytes; Linux and most other Unix platforms report KiB.
        if sys.platform == "darwin":
            return int(peak), "process_peak_rss"
        return int(peak * 1024), "process_peak_rss"
    except (ImportError, AttributeError, OSError):
        return int(info.rss), "rss_sample_fallback_not_peak"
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
        peak_memory, peak_memory_method = peak_memory_bytes(process)
        supported_languages = model.get_supported_languages()
        supported_speakers = model.get_supported_speakers()
        language_lookup = {str(item).casefold() for item in supported_languages}
        speaker_lookup = {str(item).casefold() for item in supported_speakers}
        missing_languages = [language for _, language, _ in SAMPLES if language.casefold() not in language_lookup]
        if missing_languages:
            raise RuntimeError(f"Model does not report support for languages: {missing_languages}")
        if args.speaker.casefold() not in speaker_lookup:
            raise RuntimeError(f"Unsupported speaker {args.speaker!r}; available: {supported_speakers}")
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
            current_peak, current_method = peak_memory_bytes(process)
            peak_memory = max(peak_memory, current_peak)
            peak_memory_method = current_method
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
            "peak_memory_mb": round(peak_memory / (1024 * 1024), 1),
            "peak_memory_method": peak_memory_method,
            "supported_languages": supported_languages,
            "supported_speakers": supported_speakers,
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
