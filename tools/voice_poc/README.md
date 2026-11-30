# Qwen3-TTS CPU proof of concept (opt-in)

This folder is an isolated experiment. It is **not** imported by Ivan AI, is not part of the installer, and does not change the app's runtime dependencies. No model is downloaded by normal CI.

## Purpose

Generate one Russian and one English WAV using the Qwen3-TTS 0.6B CustomVoice checkpoint on CPU. Record model load time, generation time, real-time factor, process peak RSS, WAV metadata, peak amplitude and clipped-sample count.

The default speaker is `Ryan` as a starting point only. It is not assumed to be the right Russian voice or a suitable shared RU/EN persona. Compare other supported speakers and listen to each language separately.

## Run on a disposable Windows or Linux test environment

Use Python 3.12 in a separate virtual environment. Do not install these packages into the Ivan AI application environment.

```powershell
py -3.12 -m venv .venv-voice-poc
.\.venv-voice-poc\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install qwen-tts soundfile psutil
python tools/voice_poc/qwen3_tts_cpu.py
```

The first run downloads model weights from the model host and can use several gigabytes of disk, RAM and network traffic. It is deliberately not automatic. Check the current model card, package requirements and licenses before redistribution or bundling.

Optional controls:

```powershell
python tools/voice_poc/qwen3_tts_cpu.py --speaker Ryan --threads 4 --output voice-poc-output
```

## Acceptance and limits

- Both `qwen3_ru.wav` and `qwen3_en.wav` must be created and reopen as valid WAV files.
- Inspect `report.json` for load/generation time, real-time factor, OS-reported peak process memory, clipping and audio duration. On Windows this uses the process peak working set; fallback metrics are labelled explicitly.
- The script checks the model's reported language and speaker lists before generating. The 0.6B CustomVoice model does not support the `instruct` style-control parameter; this test therefore measures its built-in speaker voice only. Do not infer that the 1.7B model has the same limitations.
- Listen to the samples for pronunciation, natural intonation, pauses, metallic artifacts, repeated fragments and cutoffs. The script cannot score subjective voice quality.
- A successful run on GitHub-hosted Windows is not proof it will run acceptably on the ASUS X751SA. That requires a separate, explicitly approved target-device test.
- This experiment does not record from a microphone, run ASR, play audio, connect to the GUI, or provide a cloud fallback.
- If CPU loading or generation fails, preserve the error and benchmark data; do not silently switch to CUDA or a cloud service.

The script uses the Qwen3-TTS Python API documented by the upstream project. The upstream package/API and model card can change; verify them before interpreting a failed run as a model-quality result.
