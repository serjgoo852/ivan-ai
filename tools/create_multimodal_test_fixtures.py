"""Create local synthetic image/video fixtures and a Russian speech fixture for Gemma 4."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/Library/Fonts/Arial.ttf"),
    ]
    for candidate in candidates:
        if candidate.is_file():
            return ImageFont.truetype(str(candidate), size=size)
    return ImageFont.load_default()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def create_image(output: Path) -> None:
    image = Image.new("RGB", (1280, 720), "white")
    draw = ImageDraw.Draw(image)
    title = _font(48)
    body = _font(36)
    draw.text((70, 45), "REPORT 2048", fill="black", font=title)
    draw.text((70, 145), "A = 17", fill="black", font=body)
    draw.text((70, 225), "B = 23", fill="black", font=body)
    draw.text((70, 305), "C = 9", fill="black", font=body)
    draw.rectangle((430, 180, 600, 350), outline="black", width=5)
    draw.rectangle((650, 120, 820, 350), outline="black", width=5)
    draw.rectangle((870, 260, 1040, 350), outline="black", width=5)
    image.save(output, format="PNG")


def create_video(output: Path, frame_dir: Path, ffmpeg: str) -> list[Path]:
    frame_dir.mkdir(parents=True, exist_ok=True)
    font = _font(34)
    frame_specs = [
        ("RED CIRCLE — LEFT", "red", "circle", "left"),
        ("BLUE SQUARE — CENTER", "blue", "square", "center"),
        ("GREEN TRIANGLE — RIGHT", "green", "triangle", "right"),
        ("YELLOW STAR — TOP", "gold", "star", "top"),
    ]
    files = []
    for index, (caption, color, shape, position) in enumerate(frame_specs, start=1):
        image = Image.new("RGB", (960, 540), "white")
        draw = ImageDraw.Draw(image)
        draw.text((45, 35), caption, fill="black", font=font)
        if shape == "circle":
            draw.ellipse((100, 210, 300, 410), fill=color)
        elif shape == "square":
            draw.rectangle((380, 210, 580, 410), fill=color)
        elif shape == "triangle":
            draw.polygon([(760, 410), (860, 210), (940, 410)], fill=color)
        else:
            points = []
            cx, cy = 480, 300
            for point in range(10):
                import math
                radius = 125 if point % 2 == 0 else 55
                angle = -math.pi / 2 + point * math.pi / 5
                points.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
            draw.polygon(points, fill=color)
        frame = frame_dir / f"frame_{index:02d}.png"
        image.save(frame, format="PNG")
        files.append(frame)
    subprocess.run(
        [ffmpeg, "-y", "-framerate", "1", "-i", str(frame_dir / "frame_%02d.png"),
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output)],
        check=True, capture_output=True, text=True,
    )
    return files


def create_audio(output: Path, espeak: str, ffmpeg: str) -> None:
    temporary = output.with_name("speech_raw.wav")
    phrase = (
        "Внимание. Номер заявки сорок два. Ответственная — Ирина Смирнова. "
        "Количество коробок — двадцать семь. Срок передачи — до пятницы, шестнадцать часов."
    )
    subprocess.run(
        [espeak, "-v", "ru", "-s", "140", "-w", str(temporary), phrase],
        check=True, capture_output=True, text=True,
    )
    subprocess.run(
        [ffmpeg, "-y", "-i", str(temporary), "-ar", "16000", "-ac", "1", str(output)],
        check=True, capture_output=True, text=True,
    )
    temporary.unlink(missing_ok=True)


def create_fixtures(output_dir: Path, ffmpeg: str, espeak: str) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    image = output_dir / "image_acceptance.png"
    audio = output_dir / "russian_speech_acceptance.wav"
    video = output_dir / "video_sequence_acceptance.mp4"
    create_image(image)
    create_audio(audio, espeak, ffmpeg)
    frames = create_video(video, output_dir / "video_frames", ffmpeg)
    manifest = {
        "generator": "tools/create_multimodal_test_fixtures.py",
        "audio_expected_transcript": (
            "Номер заявки 42. Ответственная Ирина Смирнова. "
            "Количество коробок 27. Срок передачи до пятницы, 16 часов."
        ),
        "image_expected": {"document_id": "2048", "values": {"A": 17, "B": 23, "C": 9}, "maximum": "B"},
        "video_expected_order": ["red circle left", "blue square center", "green triangle right", "yellow star top"],
        "files": {
            path.name: {"bytes": path.stat().st_size, "sha256": _sha256(path)}
            for path in [image, audio, video, *frames]
        },
    }
    manifest_path = output_dir / "multimodal-fixture-manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--ffmpeg", default=shutil.which("ffmpeg") or "ffmpeg")
    parser.add_argument("--espeak", default=shutil.which("espeak-ng") or "espeak-ng")
    args = parser.parse_args()
    print(json.dumps(create_fixtures(args.output_dir, args.ffmpeg, args.espeak), ensure_ascii=False, indent=2))
